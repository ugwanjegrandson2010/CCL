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
Open http://127.0.0.1:8731/dashboard after seeding.

## SDK (Python)
```python
from python_sdk.ccl.client import Ledger
L = Ledger("http://127.0.0.1:8731", "key", "acme/team", "salt")
L.emit("context.switch", {"from":"slack","to":"jira"}, subject_raw="user@x")
L.flush()
```
