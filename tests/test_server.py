import contextlib
import http.client
import io
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class Site:
    KEY, NAME, LINK, COUNTRIES, NOTES = "een", "Een", "https://example.test/", ["NL"], ""


class ServerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.static, self.data = root / "static", root / "data"
        (self.static / "sub").mkdir(parents=True)
        (self.static / "index.html").write_text("<h1>hoi</h1>")
        (self.static / "app.js").write_text("1")
        (root / "secret.txt").write_text("geheim")
        self.runs, self.release, self.started = [], threading.Event(), threading.Event()

        def run(data, **kw):
            self.runs.append(kw["now_please"])
            self.started.set()
            self.release.wait(5)
        self.tracker = server.Tracker(self.data, {"een": Site}, object(), run)
        self.tracker.prepare()
        self.srv = server.make_server(self.tracker, 0, self.static)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, kwargs={"poll_interval": .02}, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.addCleanup(self.release.set)

    def ask(self, method, path, body=None, **headers):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            if body is not None:
                headers.setdefault("Content_Type", "application/json")
                body = body if isinstance(body, str) else json.dumps(body)
            con.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
            r = con.getresponse()
            return r.status, r.read().decode(), r.headers
        finally:
            con.close()

    def test_static_files_only(self):
        self.assertEqual(self.ask("GET", "/")[:2], (200, "<h1>hoi</h1>"))
        status, body, headers = self.ask("HEAD", "/")
        self.assertEqual((status, body, bool(headers["Last-Modified"])), (200, "", True))
        self.assertEqual(self.ask("GET", "/app.js?v=1")[2].get_content_type(), "text/javascript")
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/..%5csecret.txt", "/sub/", "/sub", "/data/config.json", "/data/tracker.db",
                     "/data/../secret.txt", "//secret.txt", "/C:/Windows/win.ini", "/x%00", "/api/config"):
            with self.subTest(path):
                status, body, _ = self.ask("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn("geheim", body)

    def test_state_before_the_first_scan(self):
        status, body, headers = self.ask("GET", "/data/state.json?t=1")
        state = json.loads(body)
        self.assertEqual((status, headers["Cache-Control"]), (200, "no-store"))
        self.assertEqual((state["sources"][0]["state"], state["listings"], state["last_refresh"]), ("waiting", [], None))
        (self.data / "state.json").unlink()
        self.assertEqual(self.ask("PUT", "/api/config", {"interval": "day"})[0], 200)
        self.assertEqual(json.loads(self.ask("GET", "/data/state.json")[1])["config"]["interval"], "day")

    def test_config(self):
        status, body, _ = self.ask("PUT", "/api/config", {"favorites": ["een:1"], "defaults": {"km_to": 50000}})
        self.assertEqual(status, 200)
        status, _, _ = self.ask("PUT", "/api/config", {"interval": "day"}, Origin=f"http://localhost:{self.port}")
        self.assertEqual(status, 200)
        cfg = json.loads(self.ask("GET", "/data/state.json")[1])["config"]
        self.assertEqual((cfg["favorites"], cfg["interval"], cfg["defaults"]["km_to"], cfg["defaults"]["length_from"]),
                         (["een:1"], "day", 50000, 530))
        before = (self.data / "config.json").read_text()
        for wrong in ({"interval": "x"}, {"limits": {"price_to": "veel"}}, [], "{", '{"limits": {"price_to": NaN}}', "[" * 100000):
            with self.subTest(str(wrong)[:40]):
                status, body, _ = self.ask("PUT", "/api/config", wrong)
                self.assertEqual(status, 400)
                self.assertTrue(json.loads(body)["error"])
        self.assertEqual(self.ask("PUT", "/api/config", "{}", Content_Type="text/plain")[0], 415)
        self.assertEqual((self.data / "config.json").read_text(), before)

    def test_other_websites_are_refused(self):
        for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Host": "evil.example"}, {"Sec_Fetch_Site": "cross-site"},
                        {"Origin": "http://localhost:1"}):
            with self.subTest(headers):
                self.assertEqual(self.ask("POST", "/api/refresh", {}, **headers)[0], 403)
                self.assertEqual(self.ask("PUT", "/api/config", {}, **headers)[0], 403)
        self.assertEqual(self.ask("GET", "/data/state.json", Host="evil.example")[0], 403)
        self.assertEqual(self.runs, [])

    def test_refresh_runs_once_at_a_time(self):
        self.assertEqual(json.loads(self.ask("GET", "/api/status")[1]), {"refreshing": False})
        self.assertTrue(json.loads(self.ask("POST", "/api/refresh")[1])["started"])
        self.assertTrue(self.started.wait(5))
        self.assertEqual(json.loads(self.ask("GET", "/api/status")[1]), {"refreshing": True})
        self.assertFalse(json.loads(self.ask("POST", "/api/refresh")[1])["started"])
        self.assertEqual(self.runs, [True])

    def test_scheduler_starts_a_due_check(self):
        stop = threading.Event()
        with contextlib.redirect_stdout(io.StringIO()):
            t = threading.Thread(target=self.tracker.schedule, args=(stop, .02), daemon=True)
            t.start()
            self.assertTrue(self.started.wait(5))
            stop.set()
            t.join(5)
        self.assertEqual(self.runs, [False])


if __name__ == "__main__":
    unittest.main()
