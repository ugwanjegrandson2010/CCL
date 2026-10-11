import os, sys, unittest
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

if __name__ == "__main__":
    unittest.main()
