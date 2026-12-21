import os, subprocess, sys, time, unittest, urllib.request, json, tempfile, shutil

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "db"))
sys.path.insert(0, BASE)
from db.store import validate_event, default_ma, connect, init


def free_port():
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_server(port, timeout_s=90):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=0.5)
            return True
        except Exception:
            time.sleep(0.1)
    return False


class TestValidation(unittest.TestCase):
    def valid(self, **kw):
        e = {"schema_version": "0.1", "id": "01HVTEST", "timestamp": "2026-10-10T10:00:00Z",
             "scope": "acme/team", "subject": "a"*32, "emitter": {"id": "t", "version": "1"}, "kind": "context.switch"}
        e.update(kw)
        return e

    def test_valid_ok(self):
        self.assertIsNone(validate_event(self.valid()))

    def test_bad_schema(self):
        self.assertIsNotNone(validate_event(self.valid(schema_version="9.9")))

    def test_content_top_level(self):
        self.assertIsNotNone(validate_event(self.valid(content="x")))

    def test_denylist_attr(self):
        self.assertIsNotNone(validate_event(self.valid(attrs={"message": "hi"})))

    def test_negative_ma_blocked(self):
        e = self.valid(kind="context.switch", ma=-1)
        self.assertIsNotNone(validate_event(e))

    def test_negative_credit_allowed(self):
        e = self.valid(kind="decision.recorded", ma=-1)
        self.assertIsNone(validate_event(e))

    def test_subject_bad(self):
        self.assertIsNotNone(validate_event(self.valid(subject="ZZZ")))

    def test_ma_range(self):
        self.assertIsNotNone(validate_event(self.valid(ma=5000)))


class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.db = os.path.join(cls.tmp, "ccl.db")
        cls.port = free_port()
        os.environ["CCL_DB"] = cls.db
        os.environ["CCL_PORT"] = str(cls.port)
        cls.log_path = os.path.join(cls.tmp, "server.log")
        cls.log = open(cls.log_path, "wb")
        cls.proc = subprocess.Popen([sys.executable, "-m", "server.main"],
                                    cwd=BASE,
                                    env=dict(os.environ),
                                    stdout=cls.log, stderr=subprocess.STDOUT)
        # wait
        if not wait_for_server(cls.port):
            cls.proc.terminate()
            cls.proc.wait(timeout=5)
            cls.log.close()
            try:
                with open(cls.log_path, encoding="utf-8", errors="replace") as handle:
                    tail = handle.read()[-2000:]
            except OSError:
                tail = ""
            raise RuntimeError(f"server not up; server log: {tail}")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        cls.log.close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def api(self, method, path, data=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method=method)
        if data is not None:
            req.add_header("Content-Type", "application/json")
            req.data = json.dumps(data).encode()
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())

    def test_ingest_and_stream(self):
        ev = {"schema_version": "0.1", "id": "E1", "timestamp": "2026-10-10T10:00:00Z",
              "scope": "acme/t", "subject": "a"*32, "emitter": {"id": "t", "version": "1"},
              "kind": "context.switch", "attrs": {"from": "a", "to": "b"}}
        st, body = self.api("POST", "/v1/events", {"events": [ev]})
        self.assertEqual(st, 200)
        self.assertEqual(body["accepted"], 1)
        st, body = self.api("GET", "/v1/streams/acme/t")
        self.assertEqual(len(body["events"]), 1)

    def test_budget_and_gate(self):
        self.api("POST", "/v1/budgets", {"scope": "acme/t2", "ceiling_ma": 100.0})
        # ingest some cost
        ev = {"schema_version": "0.1", "id": "E2", "timestamp": "2026-10-10T10:00:00Z",
              "scope": "acme/t2", "subject": "b"*32, "emitter": {"id": "t", "version": "1"},
              "kind": "meeting.minute", "ma": 10}
        self.api("POST", "/v1/events", {"events": [ev]})
        st, body = self.api("POST", "/v1/gate", {"scope": "acme/t2", "change_id": "C1",
                                                   "predicted_delta_ma": 5, "rationale": "test"})
        self.assertIn("pass", body)
        self.assertTrue(body["pass"])
        # exceed
        st, body = self.api("POST", "/v1/gate", {"scope": "acme/t2", "change_id": "C2",
                                                   "predicted_delta_ma": 1000})
        self.assertFalse(body["pass"])

    def test_budget_child_exceeds_parent(self):
        self.api("POST", "/v1/budgets", {"scope": "acme/parent", "ceiling_ma": 50.0})
        st = None
        try:
            self.api("POST", "/v1/budgets", {"scope": "acme/parent/child", "ceiling_ma": 60.0})
        except urllib.error.HTTPError as e:
            st = e.code
            e.read()
            e.close()
        self.assertEqual(st, 422)

    def test_gate_requires_delta(self):
        self.api("POST", "/v1/budgets", {"scope": "acme/t3", "ceiling_ma": 50.0})
        try:
            self.api("POST", "/v1/gate", {"scope": "acme/t3", "change_id": "C3"})
        except urllib.error.HTTPError as e:
            self.assertEqual(e.code, 422)
            e.read()
            e.close()

    def test_denied_content_event(self):
        ev = {"schema_version": "0.1", "id": "E3", "timestamp": "2026-10-10T10:00:00Z",
              "scope": "acme/t", "subject": "a"*32, "emitter": {"id": "t", "version": "1"},
              "kind": "context.switch", "content": "leak"}
        st, body = self.api("POST", "/v1/events", {"events": [ev]})
        self.assertEqual(body["accepted"], 0)
        self.assertEqual(body["rejected"][0]["reason"], "prohibited top-level content")


if __name__ == "__main__":
    unittest.main()
