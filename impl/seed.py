"""Seed demo data for Coordination Cost Ledger (3 teams, ~4 weeks)."""
import os, sys, time, random
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "db"))
from store import connect, init, scope_id
import datetime

DB = os.environ.get("CCL_DB", os.path.join(os.path.dirname(__file__), "db", "ccl.db"))
os.environ["CCL_DB"] = DB
init()
conn = connect()

teams = ["acme/payments", "acme/platform", "acme/growth"]
for t in teams:
    scope_id(conn, t)

kinds = ["context.switch", "meeting.minute", "notification.interrupted", "search.friction",
         "task.handoff", "app.toggle", "decision.recorded"]
weights = {"context.switch": 2.0, "meeting.minute": 1.0, "notification.interrupted": 1.5,
           "search.friction": 1.0, "task.handoff": 3.0, "app.toggle": 0.25, "decision.recorded": -1.0}

# budgets
for t in teams:
    sid = scope_id(conn, t)
    conn.execute("""INSERT OR REPLACE INTO budgets (scope_id,ceiling_ma,window,thresholds,contributors,credits,gate,valid_from)
                    VALUES (?,?,?,?,?,?,?,?)""",
                 (sid, 15000.0, "week", "[0.6,0.85,1.0]",
                  '["context.switch","meeting.minute","notification.interrupted","search.friction","task.handoff","app.toggle"]',
                  '["decision.recorded","saving.attributed"]',
                  '{"on_override_require":"manager","audit":true}', time.time()))
conn.commit()

start = datetime.date(2026, 9, 14)
subjects = [hex(i)[2:].rjust(32, "0") for i in range(1, 21)]
for day in range(28):
    d = (start + datetime.timedelta(days=day)).isoformat()
    for t in teams:
        sid = scope_id(conn, t)
        # ~30-60 events per team/day
        n = random.randint(30, 60)
        for _ in range(n):
            k = random.choice(kinds)
            ma = weights[k]
            subj = random.choice(subjects)
            # skew meeting load higher mid-week
            if k == "meeting.minute" and random.random() < 0.4:
                ma = 1.0
            eid = f"E-{t.replace('/','-')}-{day}-{_}"
            try:
                conn.execute("""INSERT OR IGNORE INTO events
                  (id,scope_id,subject,timestamp,seq,kind,ma,emitter,version,attrs,trace,created_at)
                  VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (eid, sid, subj, f"{d}T{random.randint(8,18):02d}:{random.randint(0,59):02d}:00Z",
                   None, k, ma, "seed", "0.1", "{}", None, time.time()))
            except Exception:
                pass
conn.commit()
# aggregates
conn.close()
print("Seeded 3 teams x 28 days into", DB)
