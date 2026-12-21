import os, sys, time, json, uuid, shutil, subprocess, tempfile, unittest
import urllib.request, urllib.error
from datetime import datetime, timedelta, timezone

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.path.insert(0, os.path.join(BASE, "db"))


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


class TestGoalsSLOS(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.db = os.path.join(cls.tmp, "ccl.db")
        cls.port = free_port()
        os.environ["CCL_DB"] = cls.db
        os.environ["CCL_PORT"] = str(cls.port)
        cls.log_path = os.path.join(cls.tmp, "server.log")
        cls.log = open(cls.log_path, "wb")
        cls.proc = subprocess.Popen([sys.executable, "-m", "server.main"], cwd=BASE,
                                    env=dict(os.environ),
                                    stdout=cls.log, stderr=subprocess.STDOUT)
        if not wait_for_server(cls.port):
            cls.proc.terminate()
            cls.proc.wait(timeout=5)
            cls.log.close()
            try:
                with open(cls.log_path, encoding="utf-8", errors="replace") as handle:
                    tail = handle.read()[-2000:]
            except OSError:
                tail = ""
            raise RuntimeError(f"goals/SLO server not up; server log: {tail}")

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
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read())
            finally:
                e.close()

    def text(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return r.status, r.read().decode()

    def budget(self, scope, ceiling=1000000.0):
        st, body = self.api("POST", "/v1/budgets", {"scope": scope, "ceiling_ma": ceiling})
        self.assertEqual(st, 201, body)

    def ingest(self, scope, ma, n=1, kind="context.switch"):
        events = []
        for i in range(n):
            ts = (datetime.now(timezone.utc) - timedelta(minutes=i + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            events.append({
                "schema_version": "0.1",
                "id": f"E-{uuid.uuid4().hex}",
                "timestamp": ts,
                "scope": scope,
                "subject": "a" * 32,
                "emitter": {"id": "test", "version": "1"},
                "kind": kind,
                "ma": ma,
            })
        st, body = self.api("POST", "/v1/events", {"events": events})
        self.assertEqual(st, 200, body)
        self.assertEqual(body["accepted"], n, body)

    def test_goal_absolute_progress_and_status(self):
        scope = "acme/gl-absolute"
        self.budget(scope)
        self.ingest(scope, 2, n=10)  # 20 MA
        st, goal = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Hold the line", "kind": "hold_cc",
            "target_ma": 500, "window": "week", "owner": "test",
        })
        self.assertEqual(st, 201, goal)
        self.assertEqual(goal["evaluation"]["status"], "achieved")
        self.assertAlmostEqual(goal["evaluation"]["current_ma"], 20.0, places=3)
        self.assertAlmostEqual(goal["evaluation"]["target_ma"], 500.0, places=3)
        self.assertAlmostEqual(goal["evaluation"]["remaining_ma"], 480.0, places=3)
        self.assertEqual(goal["evaluation"]["progress_pct"], 100.0)
        # over target but not 1.5x -> at risk
        self.ingest(scope, 20, n=30)  # +600 -> 620
        st, goal = self.api("GET", "/v1/goals/" + goal["id"])
        self.assertEqual(st, 200)
        self.assertEqual(goal["evaluation"]["status"], "at_risk")
        self.assertAlmostEqual(goal["evaluation"]["current_ma"], 620.0, places=3)
        self.assertLess(goal["evaluation"]["remaining_ma"], 0)
        # 1.5x breach threshold
        self.ingest(scope, 20, n=10)  # +200 -> 820
        st, goal = self.api("GET", "/v1/goals/" + goal["id"])
        self.assertEqual(goal["evaluation"]["status"], "breached")
        self.assertAlmostEqual(goal["evaluation"]["current_ma"], 820.0, places=3)

    def test_goal_percentage_target(self):
        scope = "acme/gl-pct"
        self.budget(scope)
        self.ingest(scope, 20, n=50)  # 1000 MA baseline
        st, goal = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Cut 50%", "kind": "reduce_cc",
            "target_pct": 50, "baseline_ma": 1000, "window": "week",
        })
        self.assertEqual(st, 201, goal)
        self.assertAlmostEqual(goal["target_ma"], 500.0, places=6)
        self.assertAlmostEqual(goal["baseline_ma"], 1000.0, places=6)
        self.assertEqual(goal["evaluation"]["status"], "breached")
        self.assertAlmostEqual(goal["evaluation"]["current_ma"], 1000.0, places=3)
        self.assertAlmostEqual(goal["evaluation"]["progress_pct"], 0.0, places=3)

    def test_goal_validation(self):
        scope = "acme/gl-validate"
        self.budget(scope)
        bad = [
            {},
            {"scope": scope, "title": "x", "window": "week"},
            {"scope": scope, "title": "x", "target_ma": 100, "window": "month"},
            {"scope": scope, "title": "x", "target_ma": 100, "window": "week", "kind": "bogus"},
            {"scope": scope, "title": "x", "target_ma": 0, "window": "week"},
            {"scope": scope, "title": "x", "target_ma": 100, "target_pct": 10,
             "baseline_ma": 1000, "window": "week"},
            {"scope": scope, "title": "x", "target_pct": 10, "window": "week"},
            {"scope": scope, "title": "x", "target_ma": 100, "window": "week",
             "start_at": "2026-01-01T00:00:00Z", "end_at": "2026-01-01T00:00:00Z"},
        ]
        for body in bad:
            st, resp = self.api("POST", "/v1/goals", body)
            self.assertEqual(st, 422, (body, resp))
            self.assertIn("error", resp)

    def test_slo_thresholds(self):
        scope = "acme/slo-thresholds"
        self.budget(scope)
        self.ingest(scope, 20, n=25)  # 500 MA
        st, slo = self.api("POST", "/v1/slos", {
            "scope": scope, "name": "Weekly ceiling", "window": "week",
            "target_ma": 1000, "warning_ma": 800, "critical_ma": 1200,
        })
        self.assertEqual(st, 201, slo)
        self.assertEqual(slo["evaluation"]["status"], "ok")
        self.assertAlmostEqual(slo["evaluation"]["current_ma"], 500.0, places=3)
        self.assertAlmostEqual(slo["evaluation"]["warning_ma"], 800.0, places=3)
        self.assertAlmostEqual(slo["evaluation"]["critical_ma"], 1200.0, places=3)
        self.assertAlmostEqual(slo["evaluation"]["burn_rate"], 0.5, places=6)
        self.ingest(scope, 20, n=20)  # +400 -> 900
        st, slo = self.api("GET", "/v1/slos/" + slo["id"])
        self.assertEqual(slo["evaluation"]["status"], "warning")
        self.assertAlmostEqual(slo["evaluation"]["current_ma"], 900.0, places=3)
        self.ingest(scope, 20, n=20)  # +400 -> 1300
        st, slo = self.api("GET", "/v1/slos/" + slo["id"])
        self.assertEqual(slo["evaluation"]["status"], "breached")
        self.assertAlmostEqual(slo["evaluation"]["current_ma"], 1300.0, places=3)

    def test_slo_update_and_inactive(self):
        scope = "acme/slo-update"
        self.budget(scope)
        self.ingest(scope, 20, n=5)  # 100 MA
        st, slo = self.api("POST", "/v1/slos", {
            "scope": scope, "name": "Tight SLO", "window": "week",
            "target_ma": 1000, "warning_ma": 800, "critical_ma": 1200,
        })
        self.assertEqual(st, 201, slo)
        st, updated = self.api("POST", "/v1/slos/" + slo["id"], {"active": False})
        self.assertEqual(st, 200, updated)
        self.assertFalse(updated["active"])
        self.assertEqual(updated["evaluation"]["status"], "inactive")
        st, listed = self.api("GET", "/v1/slos?scope=" + scope + "&active=false")
        self.assertEqual(st, 200)
        self.assertEqual(len(listed["slos"]), 1)
        self.assertEqual(listed["slos"][0]["evaluation"]["status"], "inactive")
        st, listed = self.api("GET", "/v1/slos?scope=" + scope + "&status=inactive")
        self.assertEqual(len(listed["slos"]), 1)
        # re-activate with a tighter ceiling
        st, updated = self.api("POST", "/v1/slos/" + slo["id"], {
            "active": True, "target_ma": 50, "warning_ma": 40, "critical_ma": 60,
        })
        self.assertEqual(st, 200, updated)
        self.assertTrue(updated["active"])
        self.assertEqual(updated["evaluation"]["status"], "breached")
        self.assertAlmostEqual(updated["evaluation"]["target_ma"], 50.0, places=6)

    def test_lists_filters_and_updates(self):
        scope = "acme/gl-lists"
        self.budget(scope)
        self.ingest(scope, 20, n=5)  # 100 MA
        st, achieved = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Achieved goal", "kind": "hold_cc",
            "target_ma": 1000, "window": "week",
        })
        self.assertEqual(st, 201, achieved)
        st, breached = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Breached goal", "kind": "reduce_cc",
            "target_pct": 50, "baseline_ma": 100, "window": "week",
        })
        self.assertEqual(st, 201, breached)
        st, slo = self.api("POST", "/v1/slos", {
            "scope": scope, "name": "List SLO", "window": "week",
            "target_ma": 1000, "warning_ma": 800, "critical_ma": 1200,
        })
        self.assertEqual(st, 201, slo)
        st, body = self.api("GET", "/v1/goals?scope=" + scope)
        self.assertEqual(st, 200)
        self.assertEqual(len(body["goals"]), 2)
        st, body = self.api("GET", "/v1/goals?scope=" + scope + "&status=achieved")
        self.assertEqual([g["title"] for g in body["goals"]], ["Achieved goal"])
        st, body = self.api("GET", "/v1/goals?scope=" + scope + "&status=breached")
        self.assertEqual([g["title"] for g in body["goals"]], ["Breached goal"])
        st, body = self.api("GET", "/v1/goals?scope=" + scope + "&lifecycle=archived")
        self.assertEqual(body["goals"], [])
        st, archived = self.api("POST", "/v1/goals/" + achieved["id"], {"lifecycle": "archived"})
        self.assertEqual(st, 200, archived)
        self.assertEqual(archived["lifecycle"], "archived")
        st, body = self.api("GET", "/v1/goals?scope=" + scope + "&lifecycle=archived")
        self.assertEqual([g["id"] for g in body["goals"]], [achieved["id"]])
        st, body = self.api("GET", "/v1/slos?scope=" + scope)
        self.assertEqual(len(body["slos"]), 1)
        st, body = self.api("GET", "/v1/goals/GLD-9999")
        self.assertEqual(st, 404)
        st, body = self.api("GET", "/v1/slos/SLO-9999")
        self.assertEqual(st, 404)
        st, body = self.api("POST", "/v1/goals/GLD-9999", {"title": "nope"})
        self.assertEqual(st, 404)

    def test_goal_dates_and_upcoming(self):
        scope = "acme/gl-dates"
        self.budget(scope)
        self.ingest(scope, 20, n=5)  # 100 MA
        past_end = (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        past_start = (datetime.now(timezone.utc) - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        future_start = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        future_end = (datetime.now(timezone.utc) + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        st, achieved = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Past and met", "target_ma": 1000, "window": "week",
            "start_at": past_start, "end_at": past_end,
        })
        self.assertEqual(st, 201, achieved)
        self.assertEqual(achieved["evaluation"]["status"], "achieved")
        st, missed = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Past and missed", "target_ma": 50, "window": "week",
            "start_at": past_start, "end_at": past_end,
        })
        self.assertEqual(st, 201, missed)
        self.assertEqual(missed["evaluation"]["status"], "missed")
        st, upcoming = self.api("POST", "/v1/goals", {
            "scope": scope, "title": "Future", "target_ma": 1000, "window": "week",
            "start_at": future_start, "end_at": future_end,
        })
        self.assertEqual(st, 201, upcoming)
        self.assertEqual(upcoming["evaluation"]["status"], "upcoming")

    def test_dashboard_has_goals_and_slos(self):
        st, html = self.text("/dashboard")
        self.assertEqual(st, 200)
        for needle in ["Goals &amp; SLOs", "createGoal", "createSlo", "renderGoals",
                       "renderSLOS", "/v1/goals?scope=", "/v1/slos?scope="]:
            self.assertIn(needle, html)


if __name__ == "__main__":
    unittest.main()