# Coordination Cost Ledger — Reference Implementation

## Run the server
```bash
cd coordination-cost-ledger/impl
python3 -m server.main   # http://127.0.0.1:8731
```

## Seed demo data
```bash
CCL_DB=./db/ccl.db python3 seed.py
```

## Tests
```bash
python3 -m unittest discover -s tests -v
```

## Dashboard
Open http://127.0.0.1:8731/dashboard after seeding.  The Goals & SLOs card
shows the design-partner goal and the weekly SLOs, with create forms, live
status/progress/burn, and updates.

## Goals & SLOs
```bash
cd impl
python3 seed.py            # 1 goal + 4 SLOs for 3 teams (re-runnable)
python3 -m server.main     # http://127.0.0.1:8731
curl -X POST localhost:8731/v1/goals -H 'Content-Type: application/json' \
  -d '{"scope":"acme/payments","title":"Cut CC 15%","kind":"reduce_cc",
       "target_pct":15,"baseline_ma":390.25,"window":"week"}'
curl 'localhost:8731/v1/goals?scope=acme/payments'
```
See ../GOALS_SLOS.md for the API, semantics, data model, and limits.

## SDK (Python)
```python
from python_sdk.ccl.client import Ledger
L = Ledger("http://127.0.0.1:8731", "key", "acme/team", "salt")
L.emit("context.switch", {"from":"slack","to":"jira"}, subject_raw="user@x")
L.flush()
goal = L.create_goal(scope="acme/payments", title="Cut CC 15%",
                     kind="reduce_cc", target_pct=15, baseline_ma=390.25,
                     window="week")
print(goal["evaluation"]["status"])
print(L.goals(scope="acme/payments"))
```
