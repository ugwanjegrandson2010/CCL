"""Generic webhook -> CCL emitter (stdlib). Receives POST /ingest mapping payloads."""
import json, os, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python_sdk"))
from ccl.client import Ledger

CCL_URL = os.environ.get("CCL_URL", "http://127.0.0.1:8731")
CCL_SCOPE = os.environ.get("CCL_SCOPE", "acme/webhook")
CCL_SUBJECT_SALT = os.environ.get("CCL_SUBJECT_SALT", "dev-salt")

ledger = Ledger(CCL_URL, "dev", CCL_SCOPE, CCL_SUBJECT_SALT)

KIND_MAP = {
    "app_switch": "context.switch",
    "meeting": "meeting.minute",
    "search": "search.friction",
}

def handle(payload: dict):
    kind = KIND_MAP.get(payload.get("type", ""), "context.switch")
    ledger.emit(kind, attrs=payload.get("attrs", {}), subject_raw=payload.get("user", "anon"))
    ledger.flush()
    return {"status": "ok"}

if __name__ == "__main__":
    # demo
    handle({"type": "app_switch", "user": "alice", "attrs": {"from": "slack", "to": "jira"}})
    print("emitted")
