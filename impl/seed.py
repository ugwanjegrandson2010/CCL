"""Seed demo data for Coordination Cost Ledger (3 teams, ~4 weeks)."""
import os, sys, time, random, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "db"))
from store import connect, init, scope_id
from domain.goals_slos import create_goal, create_slo, current_ma_between

DB = os.environ.get("CCL_DB", os.environ.get("DB",
      os.path.join(os.path.dirname(__file__), "db", "ccl.db")))
os.environ["CCL_DB"] = DB
init()
conn = connect()

teams = ["acme/payments", "acme/platform", "acme/growth"]
team_ids = [scope_id(conn, t) for t in teams]
placeholders = ",".join("?" for _ in team_ids)
# Re-runnable demo seed: reset the demo scopes, keep unrelated data.
conn.execute(f"DELETE FROM events WHERE scope_id IN ({placeholders})", team_ids)
conn.execute(f"DELETE FROM budgets WHERE scope_id IN ({placeholders})", team_ids)
conn.execute(f"DELETE FROM goals WHERE scope_id IN ({placeholders})", team_ids)
conn.execute(f"DELETE FROM slos WHERE scope_id IN ({placeholders})", team_ids)
conn.execute(f"DELETE FROM aggregates WHERE scope_id IN ({placeholders})", team_ids)
conn.commit()

kinds = ["context.switch", "meeting.minute", "notification.interrupted", "search.friction",
         "task.handoff", "app.toggle", "decision.recorded"]
weights = {"context.switch": 2.0, "meeting.minute": 1.0, "notification.interrupted": 1.5,
          "search.friction": 1.0, "task.handoff": 3.0, "app.toggle": 0.25, "decision.recorded": -1.0}

# budgets
for t in teams:
    sid = scope_id(conn, t)
    conn.execute("""INSERT INTO budgets (scope_id,ceiling_ma,window,thresholds,contributors,credits,gate,valid_from)
                    VALUES (?,?,?,?,?,?,?,?)""",
                 (sid, 15000.0, "week", "[0.6,0.85,1.0]",
                  '["context.switch","meeting.minute","notification.interrupted","search.friction","task.handoff","app.toggle"]',
                  '["decision.recorded","saving.attributed"]',
                  '{"on_override_require":"manager","audit":true}', time.time()))
conn.commit()

start = datetime.date.today() - datetime.timedelta(days=27)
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

# Design-partner goal: 15% CC reduction versus the first week of the pilot.
payments_sid = scope_id(conn, "acme/payments")
first_week_start = start.isoformat() + "T00:00:00Z"
first_week_end = (start + datetime.timedelta(days=7)).isoformat() + "T23:59:59Z"
baseline = current_ma_between(conn, payments_sid, first_week_start, first_week_end)
today = datetime.date.today()
create_goal(conn, {
    "scope": "acme/payments",
    "title": "Async-default pilot: cut CC 15%",
    "kind": "reduce_cc",
    "target_pct": 15,
    "baseline_ma": baseline,
    "window": "week",
    "owner": "payments platform",
    "start_at": (today - datetime.timedelta(days=7)).isoformat() + "T00:00:00Z",
    "end_at": (today + datetime.timedelta(days=30)).isoformat() + "T00:00:00Z",
    "note": "Design-partner goal: 15% CC reduction on the async-default pilot.",
})
conn.commit()

# Standing weekly SLOs, plus a deliberately tight growth alert for the demo.
for t in teams:
    create_slo(conn, {
        "scope": t,
        "name": "Weekly CC ceiling",
        "metric": "coordination_cost",
        "window": "week",
        "target_ma": 15000.0,
        "warning_ma": 12000.0,
        "critical_ma": 15000.0,
        "owner": "team",
        "severity": "warning",
        "active": True,
        "note": "Budget ceiling from the seeded weekly budget.",
    })
    conn.commit()
create_slo(conn, {
    "scope": "acme/growth",
    "name": "Growth CC alert",
    "metric": "coordination_cost",
    "window": "week",
    "target_ma": 300.0,
    "warning_ma": 300.0,
    "critical_ma": 450.0,
    "owner": "growth lead",
    "severity": "critical",
    "active": True,
    "note": "Tight demo alert: growth teams often carry more interruption load.",
})
conn.commit()

goal_count = conn.execute("SELECT COUNT(*) c FROM goals WHERE scope_id IN (%s)" % placeholders,
                         team_ids).fetchone()["c"]
slo_count = conn.execute("SELECT COUNT(*) c FROM slos WHERE scope_id IN (%s)" % placeholders,
                        team_ids).fetchone()["c"]
conn.close()
print(f"Seeded 3 teams x 28 days into {DB} ({goal_count} goal, {slo_count} SLOs)")