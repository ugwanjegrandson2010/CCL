"""Coordination Cost Ledger reference HTTP server (stdlib only)."""
import json, os, sys, time, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from db.store import (connect, init, scope_id, validate_event, default_ma,
                     DEFAULT_MA, DENYLIST)

PORT = int(os.environ.get("CCL_PORT", "8731"))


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
<style>body{font-family:system-ui,sans-serif;margin:2rem;background:#F6F2E8;color:#111318}h1{font-family:serif}input,button{padding:.4rem}.card{border:1px solid #111318;padding:1rem;margin:.5rem 0;background:#fff}</style></head><body>
<h1>Coordination Cost Ledger</h1>
<div class="card"><label>Scope <input id="scope" value="acme/payments"></label>
<label>Budget MA <input id="ceil" type="number" value="15000"></label>
<button onclick="load()">Load</button></div>
<pre id="out" class="card"></pre>
<script>
async function load(){const s=scope.value;
const b=await (await fetch("/v1/budgets/"+s)).json();
const st=await (await fetch("/v1/streams/"+s)).json();
out.textContent=JSON.stringify({budget:b,current_ma:b.current_ma_7d,events:st.events.length,top:st.events.slice(0,5)},null,2);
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
