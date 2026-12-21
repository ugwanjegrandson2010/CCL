"""Coordination Cost Ledger reference HTTP server (stdlib only)."""
import json, os, sqlite3, sys, time, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from db.store import (connect, init, scope_id, validate_event, default_ma,
                     DEFAULT_MA, DENYLIST)
from domain.goals_slos import (create_goal, create_slo, get_goal, list_goals,
                              update_goal, get_slo, list_slos, update_slo)

PORT = int(os.environ.get("CCL_PORT", os.environ.get("PORT", "8731")))


def jdump(obj):
    return json.dumps(obj).encode()


def read_json(handler):
    n = int(handler.headers.get("Content-Length", 0))
    raw = handler.rfile.read(n) if n else b"{}"
    return json.loads(raw or b"{}")


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj=None, headers=None):
        data = jdump(obj) if obj is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            if parts == ["v1", "streams"] and len(parts) == 2:
                pass
            # /v1/streams/{scope...}
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "streams":
                scope_path = urllib.parse.unquote("/".join(parts[2:]))
                self.streams_get(scope_path, qs)
                return
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "reports":
                scope_path = urllib.parse.unquote("/".join(parts[2:]))
                self.reports_get(scope_path, qs)
                return
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "budgets":
                scope_path = urllib.parse.unquote("/".join(parts[2:]))
                self.budget_get(scope_path)
                return
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "attribution":
                change_id = urllib.parse.unquote(parts[2])
                self.attribution_get(change_id)
                return
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "goals":
                conn = connect()
                try:
                    goal = get_goal(conn, urllib.parse.unquote(parts[2]))
                finally:
                    conn.close()
                if not goal:
                    self._send(404, {"error": "goal not found"}); return
                self._send(200, goal); return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "goals":
                conn = connect()
                try:
                    goals = list_goals(
                        conn,
                        scope=qs.get("scope", [None])[0],
                        status=qs.get("status", [None])[0],
                        lifecycle=qs.get("lifecycle", [None])[0],
                    )
                finally:
                    conn.close()
                self._send(200, {"goals": goals}); return
            if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "slos":
                conn = connect()
                try:
                    slo = get_slo(conn, urllib.parse.unquote(parts[2]))
                finally:
                    conn.close()
                if not slo:
                    self._send(404, {"error": "SLO not found"}); return
                self._send(200, slo); return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "slos":
                active_param = qs.get("active", [None])[0]
                active_filter = None if active_param is None else active_param not in ("0", "false", "")
                conn = connect()
                try:
                    slos = list_slos(
                        conn,
                        scope=qs.get("scope", [None])[0],
                        status=qs.get("status", [None])[0],
                        active=active_filter,
                    )
                finally:
                    conn.close()
                self._send(200, {"slos": slos}); return
            if parsed.path == "/dashboard":
                html = DASHBOARD_HTML.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html)))
                self.end_headers()
                self.wfile.write(html)
                return
            if parsed.path == "/":
                self._send(200, {"service": "coordination-cost-ledger", "version": "0.1"})
                return
            self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": str(e)})

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        parts = [p for p in parsed.path.strip("/").split("/") if p]
        try:
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "events":
                self.events_post()
                return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "budgets":
                self.budget_post()
                return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "gate":
                self.gate_post()
                return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "goals":
                self.goal_create()
                return
            if len(parts) == 3 and parts[0] == "v1" and parts[1] == "goals":
                self.goal_update(urllib.parse.unquote(parts[2]))
                return
            if len(parts) == 2 and parts[0] == "v1" and parts[1] == "slos":
                self.slo_create()
                return
            if len(parts) == 3 and parts[0] == "v1" and parts[1] == "slos":
                self.slo_update(urllib.parse.unquote(parts[2]))
                return
            self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": str(e)})

    def events_post(self):
        body = read_json(self)
        events = body.get("events")
        if not isinstance(events, list):
            events = [body]
        conn = connect()
        accepted = 0
        rejected = []
        for e in events:
            err = validate_event(e)
            if err:
                rejected.append({"id": e.get("id"), "reason": err})
                continue
            # dedup
            cur = conn.execute("SELECT 1 FROM events WHERE id=?", (e["id"],))
            if cur.fetchone():
                rejected.append({"id": e["id"], "reason": "duplicate id"})
                continue
            sid = scope_id(conn, e["scope"])
            em = e["emitter"]
            attrs = e.get("attrs") or {}
            trace = e.get("trace")
            ma = e.get("ma")
            if ma is None:
                ma = default_ma(e["kind"])
            ma = float(ma)
            seq = e.get("seq")
            if seq is not None:
                seq = int(seq)
                # secondary dedup
                cur = conn.execute("SELECT 1 FROM events WHERE scope_id=? AND emitter=? AND seq=?",
                                   (sid, em["id"], seq))
                if cur.fetchone():
                    rejected.append({"id": e["id"], "reason": "duplicate emitter/seq"})
                    continue
            try:
                conn.execute(
                    "INSERT INTO events (id, scope_id, subject, timestamp, seq, kind, ma, emitter, version, attrs, trace, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (e["id"], sid, e["subject"], e["timestamp"], seq, e["kind"], ma,
                     em["id"], em.get("version"), json.dumps(attrs), json.dumps(trace) if trace else None, time.time()))
                accepted += 1
            except sqlite3.IntegrityError as ie:
                rejected.append({"id": e["id"], "reason": "integrity " + str(ie)})
                continue
            # update aggregate
            bucket = e["timestamp"][:10]
            row = conn.execute("SELECT 1 FROM aggregates WHERE scope_id=? AND window_bucket=? AND kind=?",
                               (sid, bucket, e["kind"])).fetchone()
            if row:
                conn.execute("UPDATE aggregates SET ma_sum=ma_sum+?, cnt=cnt+1 WHERE scope_id=? AND window_bucket=? AND kind=?",
                             (ma, sid, bucket, e["kind"]))
            else:
                conn.execute("INSERT INTO aggregates (scope_id,window_bucket,kind,ma_sum,cnt,distinct_subjects) VALUES (?,?,?,?,?,1)",
                             (sid, bucket, e["kind"], ma, 1))
            conn.execute("UPDATE aggregates SET distinct_subjects=(SELECT COUNT(DISTINCT subject) FROM events WHERE scope_id=? AND substr(timestamp,1,10)=?) WHERE scope_id=? AND window_bucket=?",
                         (sid, bucket, sid, bucket))
        conn.commit()
        # threshold check placeholder: return aggregate for scope if budget exists
        conn.close()
        self._send(200, {"accepted": accepted, "rejected": rejected})

    def streams_get(self, scope_path, qs):
        conn = connect()
        cur = conn.execute("SELECT id FROM scopes WHERE path=?", (scope_path,))
        r = cur.fetchone()
        if not r:
            conn.close(); self._send(404, {"error": "scope not found"}); return
        sid = r["id"]
        sql = "SELECT * FROM events WHERE scope_id=?"
        params = [sid]
        if "from" in qs:
            sql += " AND timestamp>=?"; params.append(qs["from"][0])
        if "to" in qs:
            sql += " AND timestamp<=?"; params.append(qs["to"][0])
        sql += " ORDER BY timestamp"
        rows = [dict(x) for x in conn.execute(sql, params).fetchall()]
        conn.close()
        for r in rows:
            r["attrs"] = json.loads(r["attrs"]) if r["attrs"] else {}
            r["trace"] = json.loads(r["trace"]) if r["trace"] else None
        self._send(200, {"scope": scope_path, "events": rows})

    def reports_get(self, scope_path, qs):
        conn = connect()
        cur = conn.execute("SELECT id FROM scopes WHERE path=?", (scope_path,))
        r = cur.fetchone()
        if not r:
            conn.close(); self._send(404, {"error": "scope not found"}); return
        sid = r["id"]
        frm = qs.get("from", [None])[0]
        to = qs.get("to", [None])[0]
        sql = "SELECT kind, SUM(ma) ma_sum, COUNT(*) c FROM events WHERE scope_id=?"
        params = [sid]
        if frm:
            sql += " AND timestamp>=?"; params.append(frm)
        if to:
            sql += " AND timestamp<=?"; params.append(to)
        sql += " GROUP BY kind ORDER BY ma_sum DESC"
        rows = [dict(x) for x in conn.execute(sql, params).fetchall()]
        # decision latency distribution placeholder
        cur2 = conn.execute("SELECT COUNT(*) n FROM events WHERE scope_id=? AND kind='decision.recorded'", (sid,))
        decisions = cur2.fetchone()["n"]
        conn.close()
        total = sum(r["ma_sum"] for r in rows)
        self._send(200, {"scope": scope_path, "total_ma": total, "by_kind": rows,
                          "decision_records": decisions})

    def budget_post(self):
        body = read_json(self)
        scope = body.get("scope")
        if not scope:
            self._send(422, {"error": "scope required"}); return
        conn = connect()
        sid = scope_id(conn, scope)
        # parent ceiling check
        parts = scope.split("/")
        if len(parts) > 1:
            parent = "/".join(parts[:-1])
            prow = conn.execute("SELECT b.ceiling_ma FROM budgets b JOIN scopes s ON s.id=b.scope_id WHERE s.path=? ORDER BY valid_from DESC LIMIT 1", (parent,)).fetchone()
            if prow and body.get("ceiling_ma", 0) > prow["ceiling_ma"]:
                conn.close(); self._send(422, {"error": "child ceiling exceeds parent"}); return
        conn.execute("""INSERT INTO budgets (scope_id,ceiling_ma,window,thresholds,contributors,credits,gate,valid_from)
                        VALUES (?,?,?,?,?,?,?,?)""",
                     (sid, float(body["ceiling_ma"]), body.get("window", "week"),
                      json.dumps(body.get("thresholds", [0.6, 0.85, 1.0])),
                      json.dumps(body.get("contributors", list(DEFAULT_MA.keys()))),
                      json.dumps(body.get("credits", ["decision.recorded", "saving.attributed"])),
                      json.dumps(body.get("gate", {"on_override_require": "manager", "audit": True})),
                      time.time()))
        conn.commit()
        conn.close()
        self._send(201, {"status": "created", "scope": scope})

    def budget_get(self, scope_path):
        conn = connect()
        cur = conn.execute("""SELECT b.* FROM budgets b JOIN scopes s ON s.id=b.scope_id
                               WHERE s.path=? ORDER BY valid_from DESC LIMIT 1""", (scope_path,))
        r = cur.fetchone()
        if not r:
            conn.close(); self._send(404, {"error": "no budget"}); return
        out = dict(r)
        for k in ("thresholds", "contributors", "credits", "gate"):
            out[k] = json.loads(out[k])
        # compute current CC for window (all kinds sum for contributors)
        # For simplicity: last 7 days
        cur2 = conn.execute("""SELECT kind, SUM(ma) ms FROM events e JOIN scopes s ON s.id=e.scope_id
                              WHERE s.path=? AND e.timestamp >= date('now','-7 days')
                              GROUP BY kind""", (scope_path,))
        sums = {row["kind"]: row["ms"] for row in cur2.fetchall()}
        conn.close()
        contrib_list = out["contributors"]
        total = sum(sums.get(k, 0) for k in contrib_list)
        # credits
        for c in out["credits"]:
            total += sums.get(c, 0)
        out["current_ma_7d"] = total
        out["contributors_actual"] = sums
        self._send(200, out)

    def gate_post(self):
        body = read_json(self)
        scope = body.get("scope")
        change_id = body.get("change_id")
        if not scope or not change_id:
            self._send(422, {"error": "scope and change_id required"}); return
        if "predicted_delta_ma" not in body:
            self._send(422, {"error": "predicted_delta_ma required"}); return
        try:
            delta = float(body["predicted_delta_ma"])
        except (TypeError, ValueError):
            self._send(422, {"error": "bad predicted_delta_ma"}); return
        conn = connect()
        sid = scope_id(conn, scope)
        # current state
        bcur = conn.execute("""SELECT * FROM budgets WHERE scope_id=? ORDER BY valid_from DESC LIMIT 1""", (sid,)).fetchone()
        if not bcur:
            conn.close(); self._send(404, {"error": "no budget for scope"}); return
        ceiling = bcur["ceiling_ma"]
        # current 7d total
        cur2 = conn.execute("""SELECT COALESCE(SUM(ma),0) t FROM events e
                              WHERE e.scope_id=? AND e.timestamp >= date('now','-7 days')""", (sid,)).fetchone()
        current = cur2["t"] or 0.0
        projected = current + delta
        pass_gate = projected <= ceiling
        # store change
        conn.execute("""INSERT OR REPLACE INTO changes (change_id,scope_id,predicted_delta_ma,rationale,proposer,status,created_at)
                        VALUES (?,?,?,?,?,?,?)""",
                     (change_id, sid, delta, body.get("rationale"), body.get("proposer", "unknown"),
                      "proposed", time.time()))
        if not pass_gate:
            pass  # advisory; explicit enforce flag could block
        # check enforce
        gate_cfg = json.loads(bcur["gate"])
        enforce = gate_cfg.get("enforce", False)
        approved = pass_gate or not enforce
        reason = "within budget" if pass_gate else "would exceed ceiling by %.1f" % (projected - ceiling)
        conn.commit()
        conn.close()
        self._send(200, {"pass": pass_gate, "approved": approved, "reason": reason, "projected_ma": projected,
                          "ceiling_ma": ceiling, "enforce": enforce})

    def goal_create(self):
        body = read_json(self)
        conn = connect()
        try:
            view = create_goal(conn, body)
            conn.commit()
        except ValueError as e:
            conn.close(); self._send(422, {"error": str(e)}); return
        except Exception as e:
            conn.close(); self._send(500, {"error": str(e)}); return
        conn.close()
        self._send(201, view)

    def goal_update(self, goal_id):
        body = read_json(self)
        conn = connect()
        try:
            view = update_goal(conn, goal_id, body)
            if view is None:
                conn.close(); self._send(404, {"error": "goal not found"}); return
            conn.commit()
        except ValueError as e:
            conn.close(); self._send(422, {"error": str(e)}); return
        except Exception as e:
            conn.close(); self._send(500, {"error": str(e)}); return
        conn.close()
        self._send(200, view)

    def slo_create(self):
        body = read_json(self)
        conn = connect()
        try:
            view = create_slo(conn, body)
            conn.commit()
        except ValueError as e:
            conn.close(); self._send(422, {"error": str(e)}); return
        except Exception as e:
            conn.close(); self._send(500, {"error": str(e)}); return
        conn.close()
        self._send(201, view)

    def slo_update(self, slo_id):
        body = read_json(self)
        conn = connect()
        try:
            view = update_slo(conn, slo_id, body)
            if view is None:
                conn.close(); self._send(404, {"error": "SLO not found"}); return
            conn.commit()
        except ValueError as e:
            conn.close(); self._send(422, {"error": str(e)}); return
        except Exception as e:
            conn.close(); self._send(500, {"error": str(e)}); return
        conn.close()
        self._send(200, view)

    def attribution_get(self, change_id):
        conn = connect()
        crow = conn.execute("SELECT * FROM changes WHERE change_id=?", (change_id,)).fetchone()
        if not crow:
            conn.close(); self._send(404, {"error": "change not found"}); return
        sid = crow["scope_id"]
        # compare 7 days before vs 7 days after created_at using created_at timestamp (not event date). Use event timestamp date approx.
        created = crow["created_at"]
        # events in window [-14d,-7d] pre, [0,+7d] post (by timestamp date proxy using created_at as cutoff day)
        pre = conn.execute("""SELECT COALESCE(SUM(ma),0) t FROM events WHERE scope_id=? AND created_at < ? AND created_at >= ?""",
                           (sid, created, created - 7 * 86400)).fetchone()["t"] or 0.0
        post = conn.execute("""SELECT COALESCE(SUM(ma),0) t FROM events WHERE scope_id=? AND created_at >= ? AND created_at < ?""",
                            (sid, created, created + 7 * 86400)).fetchone()["t"] or 0.0
        conn.close()
        self._send(200, {"change_id": change_id, "pre_ma": pre, "post_ma": post, "delta_ma": post - pre,
                          "note": "requires 7+ days each side; CI not computed in reference impl"})


DASHBOARD_HTML = '''<!doctype html><html><head><meta charset="utf-8"><title>CCL Dashboard</title>
<style>
:root{--paper:#F6F2E8;--ink:#111318;--red:#C93A2B;--sage:#6B7A60}
body{margin:0;font-family:system-ui,sans-serif;background:var(--paper);color:var(--ink)}
header{padding:1rem 2rem;border-bottom:1px solid var(--ink)}
h1{font-family:Georgia,serif;margin:0}
.container{max-width:1100px;margin:2rem auto;padding:0 1.5rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:1rem}
.card{background:#fff;border:1px solid var(--ink);padding:1rem}
.card h2{margin:0 0 .5rem;font-size:1rem;font-family:Georgia,serif}
.big{font-size:2rem;font-weight:700}
table{width:100%;border-collapse:collapse;font-size:.9rem}
th,td{border-bottom:1px solid #ddd;padding:.4rem;text-align:left}
input,button,select{padding:.4rem;font:inherit}
button{background:var(--ink);color:#fff;border:0;cursor:pointer}
button.secondary{background:#fff;color:var(--ink);border:1px solid var(--ink)}
label{display:block;margin:.5rem 0 .25rem;font-size:.85rem}
.status{padding:.5rem;margin:.5rem 0;border-left:4px solid var(--ink);background:#fff}
.status.err{border-color:var(--red)}
.status.ok{border-color:var(--sage)}
.status.warn{border-color:#B07A2A}
.item{border-top:1px solid #ddd;padding:.6rem 0}
.item:first-child{border-top:0}
.muted{color:#555;font-size:.85rem;margin-top:.15rem}
.bar{height:8px;background:#e5e0d5;margin:.35rem 0}
.barfill{height:100%;background:var(--ink)}
.row{display:flex;gap:.5rem;align-items:center;flex-wrap:wrap}
</style></head><body>
<header><h1>Coordination Cost Ledger</h1><div>Measure coordination friction. Budget the noise.</div></header>
<div class="container">
  <div class="card">
    <h2>Scope</h2>
    <div class="row">
      <input id="scope" value="acme/payments" size="28"/>
      <button onclick="load()">Load</button>
      <button class="secondary" onclick="load()">Refresh</button>
    </div>
    <div id="err" class="status err" style="display:none"></div>
  </div>
  <div class="grid" id="kpis"></div>
  <div class="card">
    <h2>Top contributors</h2>
    <table><thead><tr><th>Kind</th><th>MA</th><th>Events</th></tr></thead><tbody id="contributors"></tbody></table>
  </div>
  <div class="card">
    <h2>Budget gate</h2>
    <label>Change ID <input id="chg" value="CHG-demo"/></label>
    <label>Predicted delta (MA) <input id="delta" type="number" value="100"/></label>
    <label>Rationale <input id="rat" value="consolidation"/></label>
    <button onclick="gate()">Evaluate</button>
    <div id="gateout" class="status"></div>
  </div>
  <div class="card">
    <h2>Goals &amp; SLOs</h2>
    <h3>Goals</h3>
    <div class="row">
      <input id="g_title" placeholder="Goal title" size="30"/>
      <select id="g_kind">
        <option value="reduce_cc">reduce_cc</option>
        <option value="hold_cc">hold_cc</option>
        <option value="tool_consolidation">tool_consolidation</option>
        <option value="meeting_cap">meeting_cap</option>
        <option value="other">other</option>
      </select>
      <select id="g_mode">
        <option value="ma">target MA</option>
        <option value="pct">percent reduction</option>
      </select>
      <input id="g_target" type="number" value="12000" placeholder="target MA"/>
      <input id="g_baseline" type="number" placeholder="baseline MA (pct mode)"/>
      <select id="g_window">
        <option value="day">day</option>
        <option value="week" selected>week</option>
        <option value="sprint">sprint</option>
      </select>
      <input id="g_owner" placeholder="owner"/>
      <button onclick="createGoal()">Create goal</button>
    </div>
    <div id="goalsList"></div>
    <h3>SLOs</h3>
    <div class="row">
      <input id="s_name" placeholder="SLO name" size="24" value="Weekly CC ceiling"/>
      <input id="s_target" type="number" value="15000" placeholder="target MA"/>
      <input id="s_warning" type="number" value="12000" placeholder="warning MA"/>
      <input id="s_critical" type="number" value="15000" placeholder="critical MA"/>
      <select id="s_window">
        <option value="day">day</option>
        <option value="week" selected>week</option>
        <option value="sprint">sprint</option>
      </select>
      <input id="s_owner" placeholder="owner"/>
      <button onclick="createSlo()">Create SLO</button>
    </div>
    <div id="slosList"></div>
  </div>
  <div class="card">
    <h2>Recent events (first 10)</h2>
    <table><thead><tr><th>Time</th><th>Kind</th><th>MA</th><th>Subject</th></tr></thead><tbody id="events"></tbody></table>
  </div>
</div>
<script>
const $=id=>document.getElementById(id);
function showErr(m){const e=$('err'); e.textContent=m; e.style.display='block';}
function clearErr(){ $('err').style.display='none';}
function esc(v){ return String(v==null?'':v).replace(/[&<>"']/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
function statusClass(s){
  if (s==='ok'||s==='achieved'||s==='on_track'||s==='upcoming') return 'ok';
  if (s==='warning'||s==='at_risk') return 'warn';
  return 'err';
}
function bar(p){
  var v=Math.max(0,Math.min(100,Number(p)||0));
  return '<div class="bar"><div class="barfill" style="width:'+v+'%"></div></div>';
}
function renderGoals(goals){
  $('goalsList').innerHTML=(goals||[]).map(function(g){
    var e=g.evaluation||{};
    return '<div class="item"><div class="row"><strong>'+esc(g.title)+'</strong>'+
      '<span class="status '+statusClass(e.status)+'">'+(e.status||g.lifecycle)+'</span></div>'+
      '<div class="muted">'+esc(g.kind)+' · '+esc(g.window)+' · target '+((e.target_ma||0).toFixed(0))+' MA · current '+((e.current_ma||0).toFixed(1))+' MA · remaining '+((e.remaining_ma||0).toFixed(1))+' MA</div>'+
      bar(e.progress_pct)+
      '<div class="muted">owner '+esc(g.owner||'—')+' · '+esc(g.start_at)+' → '+esc(g.end_at)+'</div></div>';
  }).join('')||'<div class="muted">No goals for this scope.</div>';
}
function renderSLOS(slos){
  $('slosList').innerHTML=(slos||[]).map(function(s){
    var e=s.evaluation||{};
    return '<div class="item"><div class="row"><strong>'+esc(s.name)+'</strong>'+
      '<span class="status '+statusClass(e.status)+'">'+(e.status||(s.active?'active':'inactive'))+'</span></div>'+
      '<div class="muted">'+esc(s.metric)+' · '+esc(s.window)+' · target '+((e.target_ma||0).toFixed(0))+' MA · current '+((e.current_ma||0).toFixed(1))+' MA · remaining '+((e.remaining_ma||0).toFixed(1))+' MA · burn '+((e.burn_rate||0)*100).toFixed(0)+'%</div>'+
      bar(e.utilization!==undefined?e.utilization*100:0)+
      '<div class="muted">owner '+esc(s.owner||'—')+' · warning '+((e.warning_ma||0).toFixed(0))+' / critical '+((e.critical_ma||0).toFixed(0))+' MA</div></div>';
  }).join('')||'<div class="muted">No SLOs for this scope.</div>';
}
async function createGoal(){
  clearErr();
  var scope=$('scope').value;
  var mode=$('g_mode').value;
  var body={scope:scope, title:$('g_title').value, kind:$('g_kind').value, window:$('g_window').value, owner:$('g_owner').value||null};
  if (mode==='pct') {
    body.target_pct=parseFloat($('g_target').value);
    body.baseline_ma=parseFloat($('g_baseline').value);
  } else {
    body.target_ma=parseFloat($('g_target').value);
  }
  try{
    var r=await (await fetch('/v1/goals',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    if (r.error){ showErr(r.error); return; }
    $('g_title').value='';
    await load();
  }catch(e){ showErr('Goal error: '+e.message); }
}
async function createSlo(){
  clearErr();
  var body={scope:$('scope').value, name:$('s_name').value, window:$('s_window').value,
            target_ma:parseFloat($('s_target').value), warning_ma:parseFloat($('s_warning').value),
            critical_ma:parseFloat($('s_critical').value), owner:$('s_owner').value||null};
  try{
    var r=await (await fetch('/v1/slos',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    if (r.error){ showErr(r.error); return; }
    $('s_name').value='Weekly CC ceiling';
    await load();
  }catch(e){ showErr('SLO error: '+e.message); }
}
async function load(){
  clearErr();
  const scope=$('scope').value;
  try{
    const b=await (await fetch('/v1/budgets/'+scope)).json();
    const total=b.current_ma_7d||0;
    const ceil=b.ceiling_ma||1;
    const pct=Math.round(total/ceil*100);
    $('kpis').innerHTML=`
      <div class="card"><h2>Current CC (7d)</h2><div class="big">${total.toFixed(1)}</div><div>MA</div></div>
      <div class="card"><h2>Ceiling</h2><div class="big">${ceil.toFixed(0)}</div><div>MA / week</div></div>
      <div class="card"><h2>Utilization</h2><div class="big" style="color:${pct>100?'var(--red)':'var(--ink)'}">${pct}%</div><div>${pct>85?'Over threshold':''}</div></div>
      <div class="card"><h2>Window</h2><div class="big">${b.window}</div><div>budget scope</div></div>`;
    const rep=await (await fetch('/v1/reports/'+scope)).json();
    $('contributors').innerHTML=(rep.by_kind||[]).map(r=>`<tr><td>${r.kind}</td><td>${r.ma_sum.toFixed(1)}</td><td>${r.c}</td></tr>`).join('')||'<tr><td colspan="3">no data</td></tr>';
    const st=await (await fetch('/v1/streams/'+scope)).json();
    $('events').innerHTML=(st.events||[]).slice(0,10).map(e=>`<tr><td>${e.timestamp}</td><td>${e.kind}</td><td>${e.ma}</td><td>${e.subject.slice(0,10)}…</td></tr>`).join('')||'<tr><td colspan="4">no events</td></tr>';
    const goals=await (await fetch('/v1/goals?scope='+encodeURIComponent(scope))).json();
    renderGoals(goals.goals||[]);
    const slos=await (await fetch('/v1/slos?scope='+encodeURIComponent(scope))).json();
    renderSLOS(slos.slos||[]);
  }catch(e){showErr('Error: '+e.message+' (scope not found?)');}
}
async function gate(){
  clearErr();
  const scope=$('scope').value;
  const body={scope, change_id:$('chg').value, predicted_delta_ma:parseFloat($('delta').value), rationale:$('rat').value};
  try{
    const r=await (await fetch('/v1/gate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})).json();
    const el=$('gateout');
    el.textContent=`${r.pass?'PASS':'FAIL'} — ${r.reason} (projected ${r.projected_ma} / ceiling ${r.ceiling_ma})`;
    el.className='status '+(r.pass?'':'err');
  }catch(e){showErr('Gate error: '+e.message);}
}
load();
</script></body></html>'''

def main():
    init()
    httpd = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"CCL server listening on http://0.0.0.0:{PORT}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
