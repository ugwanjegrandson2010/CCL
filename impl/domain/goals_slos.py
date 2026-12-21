"""Goals and service-level objectives for the Coordination Cost Ledger.

The ledger records coordination cost in MA.  Goals and SLOs are the objective
layer on top of that record:

* a **goal** is a voluntary target for a measurement window (for example
  "cut CC 15% on the async-default pilot by <date>");
* an **SLO** is a standing ceiling with warning/critical thresholds (for
  example "weekly CC for a team stays under 15,000 MA, warn at 12,000,
  breach at 15,000").

Both are evaluated from the append-only event stream.  They inherit the
scope's latest budget contributors/credits when no explicit override is
stored, so a goal or SLO follows the same accounting rules as the budget.
Derived values are computed on read; the event log remains the source of
truth and nothing is overwritten.
"""
import json
import time
from datetime import datetime, timezone

from db.store import scope_id

WINDOW_DAYS = {"day": 1, "week": 7, "sprint": 14}
GOAL_KINDS = {"reduce_cc", "hold_cc", "tool_consolidation", "meeting_cap", "other"}
LIFECYCLES = {"active", "archived"}
SEVERITIES = {"warning", "critical"}
GOAL_FIELDS = {"title", "kind", "target_ma", "target_pct", "baseline_ma", "window",
               "owner", "lifecycle", "start_at", "end_at", "note", "contributors",
               "credits"}
SLO_FIELDS = {"name", "metric", "window", "target_ma", "warning_ma", "critical_ma",
              "owner", "severity", "active", "valid_from", "note", "contributors",
              "credits"}


def _now():
    return time.time()


def _iso(ts):
    return datetime.fromtimestamp(float(ts), timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_ts(value, default=None):
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            raise ValueError("bad timestamp: " + value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    raise ValueError("bad timestamp")


def _json_list(value):
    if value is None:
        return None
    if isinstance(value, str):
        return json.loads(value)
    return list(value)


def _json_text(value):
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value)


def _next_id(conn, prefix, table):
    row = conn.execute(f"SELECT id FROM {table} ORDER BY id DESC LIMIT 1").fetchone()
    n = 1
    if row:
        try:
            n = int(str(row["id"]).rsplit("-", 1)[-1]) + 1
        except ValueError:
            n = 1
    return f"{prefix}-{n:04d}"


def _scope_path(conn, scope_id):
    row = conn.execute("SELECT path FROM scopes WHERE id=?", (scope_id,)).fetchone()
    return row["path"] if row else None


def _latest_budget(conn, scope_id):
    return conn.execute("SELECT * FROM budgets WHERE scope_id=? ORDER BY valid_from DESC LIMIT 1",
                        (scope_id,)).fetchone()


def _links_from_budget(conn, scope_id):
    budget = _latest_budget(conn, scope_id)
    if not budget:
        return None, None
    return _json_list(budget["contributors"]), _json_list(budget["credits"])


def _resolve_links(conn, scope_id, contributors, credits):
    """Resolve effective contributors/credits.

    ``None`` means inherit the latest budget (or all kinds when no budget
    exists).  Explicit empty lists are honoured and produce zero for that
    side.  Supplying one side explicitly fills the other from the budget so
    the cost/credit split stays intact.
    """
    if contributors is None and credits is None:
        return _links_from_budget(conn, scope_id)
    if contributors is None:
        contributors, _ = _links_from_budget(conn, scope_id)
    if credits is None:
        _, credits = _links_from_budget(conn, scope_id)
    return contributors, credits


def _sum_kinds(conn, scope_id, window_days, kinds, start_ts=None, end_ts=None):
    if kinds is None:
        sql = ("SELECT COALESCE(SUM(ma),0) t FROM events e JOIN scopes s ON s.id=e.scope_id "
               "WHERE s.id=?")
        params = [scope_id]
        if start_ts is not None:
            sql += " AND e.timestamp >= ?"; params.append(start_ts)
        if end_ts is not None:
            sql += " AND e.timestamp <= ?"; params.append(end_ts)
        if start_ts is None and end_ts is None:
            sql += " AND e.timestamp >= date('now', ?)"; params.append(f"-{window_days} days")
        return float(conn.execute(sql, params).fetchone()["t"] or 0.0)
    if not kinds:
        return 0.0
    placeholders = ",".join("?" for _ in kinds)
    sql = (f"SELECT COALESCE(SUM(ma),0) t FROM events e JOIN scopes s ON s.id=e.scope_id "
           f"WHERE s.id=? AND e.kind IN ({placeholders})")
    params = [scope_id, *kinds]
    if start_ts is not None:
        sql += " AND e.timestamp >= ?"; params.append(start_ts)
    if end_ts is not None:
        sql += " AND e.timestamp <= ?"; params.append(end_ts)
    if start_ts is None and end_ts is None:
        sql += " AND e.timestamp >= date('now', ?)"; params.append(f"-{window_days} days")
    return float(conn.execute(sql, params).fetchone()["t"] or 0.0)


def current_ma(conn, scope_id, window_days, contributors=None, credits=None):
    """CC in the trailing window.  Contributors add cost; credits subtract it."""
    contrib, credits = _resolve_links(conn, scope_id, contributors, credits)
    return _sum_kinds(conn, scope_id, window_days, contrib) + _sum_kinds(conn, scope_id, window_days, credits)


def current_ma_between(conn, scope_id, start_ts, end_ts, contributors=None, credits=None):
    """CC between two ISO timestamps (used for baselines and history)."""
    contrib, credits = _resolve_links(conn, scope_id, contributors, credits)
    return (_sum_kinds(conn, scope_id, 0, contrib, start_ts, end_ts)
            + _sum_kinds(conn, scope_id, 0, credits, start_ts, end_ts))


def _goal_row(conn, row):
    return {
        "id": row["id"],
        "scope": _scope_path(conn, row["scope_id"]),
        "title": row["title"],
        "kind": row["kind"],
        "target_ma": row["target_ma"],
        "target_pct": row["target_pct"],
        "baseline_ma": row["baseline_ma"],
        "window": row["window"],
        "owner": row["owner"],
        "lifecycle": row["lifecycle"],
        "start_at": _iso(row["start_at"]),
        "end_at": _iso(row["end_at"]),
        "note": row["note"],
        "created_at": _iso(row["created_at"]),
        "contributors": _json_list(row["contributors"]),
        "credits": _json_list(row["credits"]),
    }


def _evaluate_goal(conn, row):
    days = WINDOW_DAYS.get(row["window"], 7)
    current = current_ma(conn, row["scope_id"], days,
                         _json_list(row["contributors"]), _json_list(row["credits"]))
    target = row["target_ma"]
    if target is None and row["target_pct"] is not None and row["baseline_ma"] is not None:
        target = row["baseline_ma"] * (1.0 - row["target_pct"] / 100.0)
    target = float(target or 0.0)
    now = time.time()
    if now < row["start_at"]:
        status = "upcoming"
    elif now > row["end_at"]:
        status = "achieved" if current <= target else "missed"
    elif current <= target:
        status = "achieved"
    elif current > target * 1.5:
        status = "breached"
    else:
        status = "at_risk"
    remaining = target - current
    utilization = (current / target) if target else None
    if row["baseline_ma"]:
        progress = (row["baseline_ma"] - current) / row["baseline_ma"] * 100.0
    elif target:
        progress = 100.0 if current <= target else max(0.0, 100.0 - (current - target) / target * 100.0)
    else:
        progress = 0.0
    return {
        "status": status,
        "window_days": days,
        "current_ma": round(current, 4),
        "target_ma": round(target, 4),
        "remaining_ma": round(remaining, 4),
        "utilization": round(utilization, 4) if utilization is not None else None,
        "progress_pct": round(progress, 2),
        "evaluated_at": _iso(now),
    }


def _goal_view(conn, row):
    view = _goal_row(conn, row)
    evaluation = _evaluate_goal(conn, row)
    view["status"] = evaluation["status"]
    view["evaluation"] = evaluation
    return view


def _slo_row(conn, row):
    return {
        "id": row["id"],
        "scope": _scope_path(conn, row["scope_id"]),
        "name": row["name"],
        "metric": row["metric"],
        "window": row["window"],
        "target_ma": row["target_ma"],
        "warning_ma": row["warning_ma"],
        "critical_ma": row["critical_ma"],
        "owner": row["owner"],
        "severity": row["severity"],
        "active": bool(row["active"]),
        "valid_from": _iso(row["valid_from"]),
        "note": row["note"],
        "created_at": _iso(row["created_at"]),
        "contributors": _json_list(row["contributors"]),
        "credits": _json_list(row["credits"]),
    }


def _evaluate_slo(conn, row):
    days = WINDOW_DAYS.get(row["window"], 7)
    current = current_ma(conn, row["scope_id"], days,
                         _json_list(row["contributors"]), _json_list(row["credits"]))
    target = float(row["target_ma"])
    warning = float(row["warning_ma"]) if row["warning_ma"] is not None else target * 0.9
    critical = float(row["critical_ma"]) if row["critical_ma"] is not None else target * 1.25
    if not row["active"]:
        status = "inactive"
    elif current > critical:
        status = "breached"
    elif current > warning:
        status = "warning"
    else:
        status = "ok"
    remaining = target - current
    utilization = (current / target) if target else None
    return {
        "status": status,
        "window_days": days,
        "current_ma": round(current, 4),
        "target_ma": round(target, 4),
        "warning_ma": round(warning, 4),
        "critical_ma": round(critical, 4),
        "remaining_ma": round(remaining, 4),
        "utilization": round(utilization, 4) if utilization is not None else None,
        "burn_rate": round(utilization, 4) if utilization is not None else None,
        "evaluated_at": _iso(time.time()),
    }


def _slo_view(conn, row):
    view = _slo_row(conn, row)
    evaluation = _evaluate_slo(conn, row)
    view["status"] = evaluation["status"]
    view["evaluation"] = evaluation
    return view


def _build_goal(values, keep_existing_target=False):
    scope = values.get("scope")
    title = values.get("title")
    kind = values.get("kind", "reduce_cc")
    window = values.get("window", "week")
    if not scope:
        raise ValueError("scope required")
    if not title or not str(title).strip():
        raise ValueError("title required")
    if kind not in GOAL_KINDS:
        raise ValueError("bad kind")
    if window not in WINDOW_DAYS:
        raise ValueError("bad window")
    lifecycle = values.get("lifecycle") or "active"
    if lifecycle not in LIFECYCLES:
        raise ValueError("bad lifecycle")

    target_ma = values.get("target_ma")
    target_pct = values.get("target_pct")
    baseline = values.get("baseline_ma")

    if keep_existing_target:
        # Updates that do not mention a target keep the stored mode.  A pct
        # goal stores a computed target_ma plus its baseline/pct for display.
        if target_ma is None and target_pct is not None and baseline is not None:
            target_ma = baseline * (1.0 - target_pct / 100.0)
        if target_ma is None:
            raise ValueError("target required")
        try:
            target_ma = float(target_ma)
        except (TypeError, ValueError):
            raise ValueError("bad target_ma")
        if target_ma <= 0:
            raise ValueError("target_ma must be positive")
        if target_pct is not None:
            try:
                target_pct = float(target_pct)
            except (TypeError, ValueError):
                raise ValueError("bad target_pct")
            if not (0 < target_pct < 100):
                raise ValueError("target_pct must be between 0 and 100")
        if baseline is not None:
            try:
                baseline = float(baseline)
            except (TypeError, ValueError):
                raise ValueError("bad baseline_ma")
            if baseline <= 0:
                raise ValueError("baseline_ma must be positive")
    else:
        if target_ma is None and target_pct is None:
            raise ValueError("provide target_ma or target_pct+baseline_ma")
        if target_ma is not None and target_pct is not None:
            raise ValueError("provide either target_ma or target_pct+baseline_ma, not both")
        if target_ma is not None:
            try:
                target_ma = float(target_ma)
            except (TypeError, ValueError):
                raise ValueError("bad target_ma")
            if target_ma <= 0:
                raise ValueError("target_ma must be positive")
        if target_pct is not None:
            try:
                target_pct = float(target_pct)
            except (TypeError, ValueError):
                raise ValueError("bad target_pct")
            if not (0 < target_pct < 100):
                raise ValueError("target_pct must be between 0 and 100")
            if baseline is None:
                raise ValueError("baseline_ma required with target_pct")
            try:
                baseline = float(baseline)
            except (TypeError, ValueError):
                raise ValueError("bad baseline_ma")
            if baseline <= 0:
                raise ValueError("baseline_ma must be positive")
            target_ma = baseline * (1.0 - target_pct / 100.0)

    start = _parse_ts(values.get("start_at"), _now())
    end = _parse_ts(values.get("end_at"), start + WINDOW_DAYS[window] * 86400)
    if end <= start:
        raise ValueError("end_at must be after start_at")

    contributors = values.get("contributors")
    credits = values.get("credits")
    if contributors is not None:
        contributors = _json_list(contributors)
        if not isinstance(contributors, list):
            raise ValueError("bad contributors")
    if credits is not None:
        credits = _json_list(credits)
        if not isinstance(credits, list):
            raise ValueError("bad credits")

    return {
        "scope": scope,
        "title": str(title).strip(),
        "kind": kind,
        "target_ma": target_ma,
        "target_pct": target_pct,
        "baseline_ma": baseline,
        "window": window,
        "owner": values.get("owner"),
        "lifecycle": lifecycle,
        "start_at": start,
        "end_at": end,
        "note": values.get("note"),
        "contributors": contributors,
        "credits": credits,
    }


def _insert_goal(conn, values):
    sid = scope_id(conn, values["scope"])
    gid = _next_id(conn, "GLD", "goals")
    conn.execute(
        "INSERT INTO goals (id, scope_id, title, kind, target_ma, target_pct, baseline_ma, "
        "window, owner, lifecycle, start_at, end_at, note, contributors, credits, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (gid, sid, values["title"], values["kind"], values["target_ma"], values["target_pct"],
         values["baseline_ma"], values["window"], values["owner"], values["lifecycle"],
         values["start_at"], values["end_at"], values["note"],
         _json_text(values["contributors"]), _json_text(values["credits"]), _now()))
    row = conn.execute("SELECT * FROM goals WHERE id=?", (gid,)).fetchone()
    return _goal_view(conn, row)


def create_goal(conn, data):
    if not isinstance(data, dict):
        raise ValueError("body must be an object")
    values = _build_goal(data)
    return _insert_goal(conn, values)


def update_goal(conn, goal_id, data):
    row = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    if not row:
        return None
    scope = _scope_path(conn, row["scope_id"])
    merged = {
        "scope": scope,
        "title": row["title"],
        "kind": row["kind"],
        "target_ma": row["target_ma"],
        "target_pct": row["target_pct"],
        "baseline_ma": row["baseline_ma"],
        "window": row["window"],
        "owner": row["owner"],
        "lifecycle": row["lifecycle"],
        "start_at": row["start_at"],
        "end_at": row["end_at"],
        "note": row["note"],
        "contributors": _json_list(row["contributors"]),
        "credits": _json_list(row["credits"]),
    }
    for key in GOAL_FIELDS:
        if key in data:
            merged[key] = data[key]
    keep_target = not any(k in data for k in ("target_ma", "target_pct", "baseline_ma"))
    if not keep_target:
        if data.get("target_ma") is not None:
            merged["target_pct"] = None
            merged["baseline_ma"] = None
        if data.get("target_pct") is not None:
            merged["target_ma"] = None
            if "baseline_ma" not in data:
                raise ValueError("baseline_ma required with target_pct")
    values = _build_goal(merged, keep_existing_target=keep_target)
    conn.execute(
        "UPDATE goals SET title=?, kind=?, target_ma=?, target_pct=?, baseline_ma=?, window=?, "
        "owner=?, lifecycle=?, start_at=?, end_at=?, note=?, contributors=?, credits=? WHERE id=?",
        (values["title"], values["kind"], values["target_ma"], values["target_pct"],
         values["baseline_ma"], values["window"], values["owner"], values["lifecycle"],
         values["start_at"], values["end_at"], values["note"],
         _json_text(values["contributors"]), _json_text(values["credits"]), goal_id))
    row = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    return _goal_view(conn, row)


def get_goal(conn, goal_id):
    row = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    return _goal_view(conn, row) if row else None


def list_goals(conn, scope=None, status=None, lifecycle=None):
    sql = "SELECT g.* FROM goals g JOIN scopes s ON s.id=g.scope_id"
    where = []
    params = []
    if scope:
        where.append("s.path=?"); params.append(scope)
    if lifecycle:
        where.append("g.lifecycle=?"); params.append(lifecycle)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = conn.execute(sql, params).fetchall()
    out = [_goal_view(conn, row) for row in rows]
    if status:
        if status in LIFECYCLES:
            out = [g for g in out if g["lifecycle"] == status]
        else:
            out = [g for g in out if g["evaluation"]["status"] == status]
    return out


def _build_slo(values):
    scope = values.get("scope")
    name = values.get("name")
    window = values.get("window", "week")
    metric = values.get("metric") or "coordination_cost"
    if not scope:
        raise ValueError("scope required")
    if not name or not str(name).strip():
        raise ValueError("name required")
    if window not in WINDOW_DAYS:
        raise ValueError("bad window")
    try:
        target = float(values.get("target_ma"))
    except (TypeError, ValueError):
        raise ValueError("bad target_ma")
    if target <= 0:
        raise ValueError("target_ma must be positive")
    warning = values.get("warning_ma")
    critical = values.get("critical_ma")
    if warning is not None:
        try:
            warning = float(warning)
        except (TypeError, ValueError):
            raise ValueError("bad warning_ma")
    if critical is not None:
        try:
            critical = float(critical)
        except (TypeError, ValueError):
            raise ValueError("bad critical_ma")
    if warning is not None and critical is not None and warning >= critical:
        raise ValueError("warning_ma must be below critical_ma")
    severity = values.get("severity") or "warning"
    if severity not in SEVERITIES:
        raise ValueError("bad severity")
    active = values.get("active")
    if active is not None:
        if not isinstance(active, bool):
            raise ValueError("active must be a boolean")
    else:
        active = True
    valid_from = _parse_ts(values.get("valid_from"), _now())
    contributors = values.get("contributors")
    credits = values.get("credits")
    if contributors is not None:
        contributors = _json_list(contributors)
        if not isinstance(contributors, list):
            raise ValueError("bad contributors")
    if credits is not None:
        credits = _json_list(credits)
        if not isinstance(credits, list):
            raise ValueError("bad credits")
    return {
        "scope": scope,
        "name": str(name).strip(),
        "metric": metric,
        "window": window,
        "target_ma": target,
        "warning_ma": warning,
        "critical_ma": critical,
        "owner": values.get("owner"),
        "severity": severity,
        "active": active,
        "valid_from": valid_from,
        "note": values.get("note"),
        "contributors": contributors,
        "credits": credits,
    }


def _insert_slo(conn, values):
    sid = scope_id(conn, values["scope"])
    sid_id = _next_id(conn, "SLO", "slos")
    conn.execute(
        "INSERT INTO slos (id, scope_id, name, metric, window, target_ma, warning_ma, "
        "critical_ma, contributors, credits, owner, severity, active, valid_from, note, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (sid_id, sid, values["name"], values["metric"], values["window"], values["target_ma"],
         values["warning_ma"], values["critical_ma"], _json_text(values["contributors"]),
         _json_text(values["credits"]), values["owner"], values["severity"],
         1 if values["active"] else 0, values["valid_from"], values["note"], _now()))
    row = conn.execute("SELECT * FROM slos WHERE id=?", (sid_id,)).fetchone()
    return _slo_view(conn, row)


def create_slo(conn, data):
    if not isinstance(data, dict):
        raise ValueError("body must be an object")
    values = _build_slo(data)
    return _insert_slo(conn, values)


def update_slo(conn, slo_id, data):
    row = conn.execute("SELECT * FROM slos WHERE id=?", (slo_id,)).fetchone()
    if not row:
        return None
    scope = _scope_path(conn, row["scope_id"])
    merged = {
        "scope": scope,
        "name": row["name"],
        "metric": row["metric"],
        "window": row["window"],
        "target_ma": row["target_ma"],
        "warning_ma": row["warning_ma"],
        "critical_ma": row["critical_ma"],
        "owner": row["owner"],
        "severity": row["severity"],
        "active": bool(row["active"]),
        "valid_from": row["valid_from"],
        "note": row["note"],
        "contributors": _json_list(row["contributors"]),
        "credits": _json_list(row["credits"]),
    }
    for key in SLO_FIELDS:
        if key in data:
            merged[key] = data[key]
    values = _build_slo(merged)
    conn.execute(
        "UPDATE slos SET name=?, metric=?, window=?, target_ma=?, warning_ma=?, critical_ma=?, "
        "contributors=?, credits=?, owner=?, severity=?, active=?, valid_from=?, note=? WHERE id=?",
        (values["name"], values["metric"], values["window"], values["target_ma"],
         values["warning_ma"], values["critical_ma"], _json_text(values["contributors"]),
         _json_text(values["credits"]), values["owner"], values["severity"],
         1 if values["active"] else 0, values["valid_from"], values["note"], slo_id))
    row = conn.execute("SELECT * FROM slos WHERE id=?", (slo_id,)).fetchone()
    return _slo_view(conn, row)


def get_slo(conn, slo_id):
    row = conn.execute("SELECT * FROM slos WHERE id=?", (slo_id,)).fetchone()
    return _slo_view(conn, row) if row else None


def list_slos(conn, scope=None, status=None, active=None):
    sql = "SELECT s.* FROM slos s JOIN scopes sc ON sc.id=s.scope_id"
    where = []
    params = []
    if scope:
        where.append("sc.path=?"); params.append(scope)
    if active is not None:
        where.append("s.active=?"); params.append(1 if active else 0)
    if where:
        sql += " WHERE " + " AND ".join(where)
    rows = conn.execute(sql, params).fetchall()
    out = [_slo_view(conn, row) for row in rows]
    if status:
        if status == "active":
            out = [s for s in out if s["active"]]
        elif status == "inactive":
            out = [s for s in out if not s["active"]]
        else:
            out = [s for s in out if s["evaluation"]["status"] == status]
    return out