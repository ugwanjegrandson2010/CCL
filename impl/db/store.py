"""Storage layer for Coordination Cost Ledger (stdlib sqlite3)."""
import sqlite3, json, os, time

DB_PATH = os.environ.get("CCL_DB", os.environ.get("DB",
                                     os.path.join(os.path.dirname(__file__), "ccl.db")))


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS scopes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  path TEXT UNIQUE NOT NULL,
  parent_id INTEGER REFERENCES scopes(id)
);
CREATE TABLE IF NOT EXISTS events (
  id TEXT PRIMARY KEY,
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  subject TEXT NOT NULL,
  timestamp TEXT NOT NULL,
  seq INTEGER,
  kind TEXT NOT NULL,
  ma REAL NOT NULL,
  emitter TEXT NOT NULL,
  version TEXT,
  attrs TEXT,
  trace TEXT,
  created_at REAL NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_emitter_seq ON events(scope_id, emitter, seq) WHERE seq IS NOT NULL;
CREATE TABLE IF NOT EXISTS budgets (
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  ceiling_ma REAL NOT NULL,
  window TEXT NOT NULL,
  thresholds TEXT NOT NULL,
  contributors TEXT NOT NULL,
  credits TEXT NOT NULL,
  gate TEXT NOT NULL,
  valid_from REAL NOT NULL,
  PRIMARY KEY (scope_id, valid_from)
);
CREATE TABLE IF NOT EXISTS changes (
  change_id TEXT PRIMARY KEY,
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  predicted_delta_ma REAL NOT NULL,
  rationale TEXT,
  proposer TEXT,
  status TEXT NOT NULL,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS overrides (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  change_id TEXT NOT NULL REFERENCES changes(change_id),
  approver_role TEXT NOT NULL,
  reason TEXT,
  at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS savings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  change_id TEXT NOT NULL REFERENCES changes(change_id),
  attributed_ma REAL NOT NULL,
  evidence_ref TEXT,
  verified_by TEXT,
  at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS aggregates (
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  window_bucket TEXT NOT NULL,
  kind TEXT NOT NULL,
  ma_sum REAL NOT NULL,
  cnt INTEGER NOT NULL,
  distinct_subjects INTEGER NOT NULL,
  PRIMARY KEY (scope_id, window_bucket, kind)
);
CREATE TABLE IF NOT EXISTS goals (
  id TEXT PRIMARY KEY,
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  title TEXT NOT NULL,
  kind TEXT NOT NULL,
  target_ma REAL,
  target_pct REAL,
  baseline_ma REAL,
  window TEXT NOT NULL,
  owner TEXT,
  lifecycle TEXT NOT NULL DEFAULT 'active',
  start_at REAL NOT NULL,
  end_at REAL NOT NULL,
  note TEXT,
  contributors TEXT,
  credits TEXT,
  created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS slos (
  id TEXT PRIMARY KEY,
  scope_id INTEGER NOT NULL REFERENCES scopes(id),
  name TEXT NOT NULL,
  metric TEXT NOT NULL DEFAULT 'coordination_cost',
  window TEXT NOT NULL,
  target_ma REAL NOT NULL,
  warning_ma REAL,
  critical_ma REAL,
  contributors TEXT,
  credits TEXT,
  owner TEXT,
  severity TEXT NOT NULL DEFAULT 'warning',
  active INTEGER NOT NULL DEFAULT 1,
  valid_from REAL NOT NULL,
  note TEXT,
  created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_goals_scope ON goals(scope_id);
CREATE INDEX IF NOT EXISTS idx_slos_scope ON slos(scope_id);
"""


def init():
    conn = connect()
    conn.executescript(SCHEMA)
    conn.commit()
    conn.close()


def scope_id(conn, path):
    cur = conn.execute("SELECT id FROM scopes WHERE path=?", (path,))
    row = cur.fetchone()
    if row:
        return row["id"]
    cur = conn.execute("INSERT INTO scopes(path) VALUES(?)", (path,))
    conn.commit()
    return cur.lastrowid


DENYLIST = {"text", "body", "content", "message", "subject", "body_text", "url_query", "raw"}


def validate_event(e):
    if not isinstance(e, dict):
        return "not object"
    if e.get("schema_version") != "0.1":
        return "bad schema_version"
    for top in ("content", "message", "text"):
        if top in e:
            return "prohibited top-level " + top
    env_keys = {"schema_version", "id", "timestamp", "seq", "scope", "subject", "emitter",
                "kind", "ma", "attrs", "trace", "version"}
    # allow only known+attrs+trace
    for k in e:
        if k not in env_keys:
            return "unknown envelope key " + k
    if not isinstance(e.get("id"), str) or not e["id"]:
        return "bad id"
    if not isinstance(e.get("timestamp"), str):
        return "bad timestamp"
    if not isinstance(e.get("scope"), str) or not e["scope"]:
        return "bad scope"
    if not isinstance(e.get("subject"), str) or not e["subject"]:
        return "bad subject"
    subj = e["subject"]
    if not (16 <= len(subj) <= 64) or any(c not in "0123456789abcdef" for c in subj):
        return "subject must be hex 16..64"
    em = e.get("emitter")
    if not isinstance(em, dict) or not em.get("id"):
        return "bad emitter"
    if not isinstance(e.get("kind"), str):
        return "bad kind"
    ma = e.get("ma", None)
    if ma is None:
        ma = default_ma(e["kind"])
    try:
        ma = float(ma)
    except (TypeError, ValueError):
        return "bad ma"
    if not (-1000.0 <= ma <= 1000.0):
        return "ma range"
    neg_ok_kinds = {"decision.recorded", "saving.attributed"}
    if ma < 0 and e["kind"] not in neg_ok_kinds and not e["kind"].startswith("x."):
        return "negative ma not allowed"
    attrs = e.get("attrs") or {}
    if not isinstance(attrs, dict):
        return "bad attrs"
    for k in attrs:
        if k in DENYLIST:
            return "prohibited attr " + k
    # seq
    seq = e.get("seq")
    if seq is not None:
        try:
            seq = int(seq)
        except (TypeError, ValueError):
            return "bad seq"
        if seq < 0:
            return "bad seq"
    return None


DEFAULT_MA = {
    "context.switch": 2.0,
    "app.toggle": 0.25,
    "notification.received": 0.5,
    "notification.interrupted": 1.5,
    "meeting.minute": 1.0,
    "meeting.unnecessary": 1.5,
    "task.handoff": 3.0,
    "search.friction": 1.0,
    "tool.login": 0.5,
    "policy.change": 0.0,
    "decision.recorded": -1.0,
    "saving.attributed": 0.0,
    "burnout.signal": 0.0,
}


def default_ma(kind):
    if kind.startswith("x."):
        return 0.0
    return DEFAULT_MA.get(kind, 1.0)
