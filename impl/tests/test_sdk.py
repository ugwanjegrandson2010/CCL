import os, sys, unittest, json
from unittest import mock
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python_sdk"))
from ccl.client import Ledger

class TestSDK(unittest.TestCase):
    def test_hash_subject(self):
        L = Ledger.__new__(Ledger)
        L.salt = "salt"
        h = L.hash_subject("alice@example.com")
        import hashlib
        expected = hashlib.sha256(b"salt:alice@example.com").hexdigest()[:32]
        self.assertEqual(h, expected)
    def test_emit_buffers(self):
        L = Ledger.__new__(Ledger)
        L.salt = "salt"
        L.scope = "acme/t"
        L.buf = []
        L.buffer_size = 100
        L.flush_interval = 5
        L.base = "http://x"
        L.key = "k"
        L._stop = False
        L._lock = __import__("threading").Lock()
        L._thread = None
        # avoid starting thread
        eid = L.emit("context.switch", {"from": "a", "to": "b"}, subject_raw="alice")
        self.assertTrue(eid)
        self.assertEqual(len(L.buf), 1)
        self.assertEqual(L.buf[0]["kind"], "context.switch")


class TestSDKGoals(unittest.TestCase):
    def test_create_goal_posts_fields(self):
        L = Ledger.__new__(Ledger)
        L.base = "http://x"
        L.key = "k"
        captured = {}
        class Resp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({"id": "GLD-0001", "evaluation": {"status": "achieved"}}).encode()
        def fake(url, data=None, timeout=None):
            captured["url"] = url.full_url if hasattr(url, "full_url") else url
            captured["body"] = url.data if hasattr(url, "data") else data
            return Resp()
        with mock.patch("urllib.request.urlopen", fake):
            out = L.create_goal(scope="acme/t", title="t", target_ma=100)
        self.assertEqual(out["id"], "GLD-0001")
        self.assertEqual(captured["url"], "http://x/v1/goals")
        self.assertEqual(json.loads(captured["body"])["target_ma"], 100)

    def test_list_goals_query(self):
        L = Ledger.__new__(Ledger)
        L.base = "http://x"
        L.key = "k"
        captured = {}
        class Resp:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps({"goals": []}).encode()
        def fake(url, data=None, timeout=None):
            captured["url"] = url.full_url if hasattr(url, "full_url") else url
            return Resp()
        with mock.patch("urllib.request.urlopen", fake):
            out = L.goals(scope="acme/t", status="achieved")
        self.assertEqual(out, {"goals": []})
        self.assertEqual(captured["url"], "http://x/v1/goals?scope=acme%2Ft&status=achieved")

if __name__ == "__main__":
    unittest.main()
