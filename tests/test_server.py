"""Member C: status page and live updates over HTTP."""
import json
import threading
import time
import unittest
import urllib.error
import urllib.request

from helpers import FakeEnv
from missionctl.board import Board
from missionctl.server import Server, local_opener, wait_ready

STATES = ["queued", "running", "passed", "failed", "timed out", "error"]


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = FakeEnv()
        cls.board = Board([str(cls.env.path)], cls.env.tmp / "work", workers=2)
        cls.srv = Server(cls.board, port=0).start()
        cls.url = cls.srv.url
        cls.op = local_opener()
        assert wait_ready(cls.url)

    @classmethod
    def tearDownClass(cls):
        cls.srv.close()
        cls.env.cleanup()

    def get(self, path):
        with self.op.open(self.url + path.lstrip("/"), timeout=5) as r:
            return r.read()

    def post(self, path, body):
        req = urllib.request.Request(self.url + path.lstrip("/"), data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with self.op.open(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_page_shows_the_six_states(self):
        html = self.get("/").decode()
        js = self.get("/static/app.js").decode()
        self.assertIn("Mission Control", html)
        for s in STATES:
            self.assertIn(s, html)
        for s in ["queued", "running", "passed", "failed", "timed_out", "error"]:
            self.assertIn(f'"{s}"', js)
        self.assertIn("EventSource", js)

    def test_state_api(self):
        st = json.loads(self.get("/api/state"))
        self.assertEqual(st["envs"][0]["name"], "fake")
        self.assertIn("hang", st["envs"][0]["tests"])

    def test_finished_test_reaches_a_live_client_within_2_s(self):
        got = {}

        def listen():
            r = self.op.open(self.url + "api/events", timeout=20)
            while True:
                line = r.readline()
                if not line:
                    return
                if line.startswith(b"data: "):
                    ev = json.loads(line[6:])
                    if ev["type"] == "run" and ev["run"]["state"] == "passed":
                        got["delay"] = time.time() - ev["run"]["t_exit"]
                        return
        th = threading.Thread(target=listen, daemon=True)
        th.start()
        time.sleep(0.3)
        code, res = self.post("/api/run", {"items": [{"env": "fake", "test": "pass"}]})
        self.assertEqual(code, 200)
        th.join(10)
        self.assertIn("delay", got, "no live update arrived")
        self.assertLess(got["delay"], 2.0)

    def test_log_streaming(self):
        code, res = self.post("/api/run", {"items": [{"env": "fake", "test": "events_ok"}]})
        rid = res["runs"][0]
        text, off, end = "", 0, time.time() + 10
        while time.time() < end:
            d = json.loads(self.get(f"/api/log?run={rid}&offset={off}"))
            text += d["text"]
            off = d["offset"]
            if d["done"] and not d["text"]:
                break
            time.sleep(0.1)
        self.assertIn("@mc parse 5/5", text)
        self.assertIn("TEST PASSED", text)

    def test_bad_requests_are_refused_with_a_reason(self):
        self.assertEqual(self.post("/api/run", {"items": [{"env": "nope", "test": "x"}]})[0], 400)
        code, res = self.post("/api/tests", {"env": "fake", "name": "x y", "base": "pass"})
        self.assertEqual(code, 400)
        self.assertIn("letters", res["error"])
        self.assertEqual(self.post("/api/run", {})[0], 400)


if __name__ == "__main__":
    unittest.main()
