import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "twin.py"


class Replies(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.append(self.path)
        if self.path in ("/php/guest", "/rust/guest"):
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            if self.path in self.server.challenge_paths:
                self.send_header("WWW-Authenticate", "Bearer")
            self.end_headers()
            self.wfile.write(b'{"message":"Unauthenticated."}')
            return
        if self.path == "/disconnect/api/orders":
            self.close_connection = True
            return
        body = b'{"orders":{}}' if self.path == "/wrong/api/orders" else b'{"orders":[]}'
        self.send_response(409 if self.path == "/busy/api/orders" else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class TestTwin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), Replies)
        cls.http.paths = []
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = "http://127.0.0.1:%d" % cls.http.server_port

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.thread.join()
        cls.http.server_close()

    def setUp(self):
        self.http.paths.clear()
        self.http.challenge_paths = set()
        self.plan = {
            "php": {"url": self.base + "/php"},
            "rust": {"url": self.base + "/rust"},
            "timeout": 2,
            "requests": [{"name": "list", "path": "/api/orders"}],
        }

    def invoke(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                              text=True, timeout=10)

    def compare(self, *args):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(self.plan), encoding="utf-8")
            return self.invoke(path, *args)

    def test_offline_demo(self):
        result = self.invoke("--demo")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(".orders type list/dict  PHP=[]  Rust={}", result.stdout)
        self.assertIn("PASS list", result.stdout)

    def test_examples(self):
        sample = json.loads(self.invoke("--example").stdout)
        self.assertEqual(sample["requests"], [{"name": "list", "method": "GET", "path": "/api/orders"}])
        for side in ("php", "rust"):
            self.assertEqual(set(sample[side]), {"url"})
            self.assertTrue(sample[side]["url"].startswith("http://127.0.0.1:"))
        db = json.loads(self.invoke("--example-db").stdout)
        self.assertTrue(db["rows"] and db["never"])
        self.assertTrue(any(r.get("times", 1) > 1 for r in db["requests"]))

    def test_guest_challenge_matches_php_presence_and_absence(self):
        self.plan["requests"].append({"name": "guest", "path": "/guest"})
        self.plan["compare_headers"] = ["content-type", "location", "allow", "www-authenticate"]
        for paths, status in [(set(), 0), ({"/php/guest"}, 1), ({"/rust/guest"}, 1),
                              ({"/php/guest", "/rust/guest"}, 0)]:
            with self.subTest(paths=paths):
                self.http.challenge_paths = paths
                result = self.compare()
                self.assertEqual(result.returncode, status, result.stdout + result.stderr)
                if status:
                    self.assertIn("header www-authenticate", result.stdout)

    def test_local_match_and_mismatch(self):
        self.plan["requests"].append({"name": "ignored", "path": "/unused"})
        result = self.compare("--only", "^list$")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertCountEqual(self.http.paths, ["/php/api/orders", "/rust/api/orders"])
        self.plan["rust"]["url"] = self.base + "/wrong"
        result = self.compare("--only", "^list$")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("DIFF list", result.stdout)
        self.assertIn(".orders type list/dict", result.stdout)

    def test_empty_selection(self):
        result = self.compare("--only", "does-not-exist")
        self.assertEqual(result.returncode, 2)
        self.assertIn("no requests selected", result.stderr)
        self.plan["requests"] = []
        self.assertEqual(self.compare().returncode, 2)
        self.assertEqual(self.http.paths, [])

    def test_connection_errors_never_match(self):
        self.plan["rust"]["url"] = self.base + "/disconnect"
        self.assertEqual(self.compare().returncode, 2)
        self.plan["php"]["url"] = self.base + "/disconnect"
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("connection error", result.stderr)
        self.assertNotIn("ok  ", result.stdout)
        self.plan["requests"][0]["times"] = 2
        result = self.compare()
        self.assertEqual(result.returncode, 2)
        self.assertIn("connection error", result.stderr)

    def test_concurrent_status_counts_without_database(self):
        self.plan["requests"][0]["times"] = 2
        result = self.compare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("status counts only", result.stdout)
        self.plan["rust"]["url"] = self.base + "/busy"
        result = self.compare()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("DIFF list", result.stdout)

    def test_concurrent_invariant(self):
        self.plan["requests"][0]["times"] = 2
        self.plan["never"] = {"duplicate": "select id from duplicates"}
        for side in ("php", "rust"):
            self.plan[side]["db"] = [sys.executable, "-c", "print('id')"]
        result = self.compare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.http.paths), 4)
        self.plan["rust"]["db"][-1] = "print('id\\n5')"
        result = self.compare()
        self.assertEqual(result.returncode, 1)
        self.assertIn("rust: duplicate", result.stdout)


if __name__ == "__main__":
    unittest.main()
