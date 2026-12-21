"""Member B: queue, builds, added tests, parallel limits, history (fault cases)."""
import json
import shutil
import time
import unittest

from helpers import FakeEnv
from missionctl.board import Board, BoardError


def wait(board, bid, limit=30):
    end = time.time() + limit
    while time.time() < end:
        if board.batches[bid]["done"]:
            return [board.runs[r] for r in board.batches[bid]["runs"]]
        time.sleep(0.05)
    raise AssertionError("batch did not finish")


class BoardFaults(unittest.TestCase):
    def setUp(self):
        self.envs = []

    def tearDown(self):
        for e in self.envs:
            e.cleanup()

    def board(self, workers=3, **over):
        e = FakeEnv(**over)
        self.envs.append(e)
        return Board([str(e.path)], e.tmp / "work", workers=workers), e

    def test_failed_build_means_tests_did_not_run(self):
        b, _ = self.board(build={"command": "{python} fake.py crash", "timeout_s": 10})
        recs = wait(b, b.submit([{"env": "fake", "test": "pass"}, {"env": "fake", "test": "fail"}])["batch"])
        build = [r for r in recs if r["kind"] == "build"][0]
        self.assertEqual(build["state"], "error")
        for r in recs:
            if r["kind"] != "build":
                self.assertEqual(r["state"], "error")
                self.assertIn("did not run", r["reason"])

    def test_cancelled_queued_test_is_error_not_passed(self):
        b, _ = self.board(workers=1)
        res = b.submit([{"env": "fake", "test": "hang"}, {"env": "fake", "test": "pass"}])
        time.sleep(0.5)
        b.stop(everything=True)
        recs = wait(b, res["batch"])
        self.assertEqual([r["state"] for r in recs], ["timed_out", "error"])
        self.assertIn("did not run", recs[1]["reason"])

    def test_added_test_input_is_checked(self):
        b, _ = self.board(seeds={"supported": False, "default": []}, run={"command": "{python} fake.py {test}"})
        with self.assertRaisesRegex(BoardError, "does not take a seed"):
            b.add_custom("fake", "t1", "pass", [3], [])
        with self.assertRaisesRegex(BoardError, "cannot pass plusargs"):
            b.add_custom("fake", "t2", "pass", [], ["+V=1"])
        with self.assertRaisesRegex(BoardError, "already exists"):
            b.add_custom("fake", "pass", "pass", [], [])
        with self.assertRaisesRegex(BoardError, "not listed"):
            b.add_custom("fake", "t3", "no_such_test", [], [])
        with self.assertRaisesRegex(BoardError, "letters, digits"):
            b.add_custom("fake", "bad name;rm", "pass", [], [])
        with self.assertRaisesRegex(BoardError, "not a test of"):
            b.submit([{"env": "fake", "test": "nope"}])

    def test_added_test_runs_with_its_seeds_and_plusargs(self):
        b, _ = self.board(plusargs=True, run={"command": "{python} fake.py {test} --seed {seed} {plusargs}"})
        with self.assertRaisesRegex(BoardError, "not of the form"):
            b.add_custom("fake", "bad", "echo_args", [1], ["+X=1;rm"])
        b.add_custom("fake", "echo_v", "echo_args", [7, 8], ["+VERBOSE=1"])
        recs = wait(b, b.submit([{"env": "fake", "test": "echo_v"}])["batch"])
        self.assertEqual([r["seed"] for r in recs], [7, 8])
        for r in recs:
            self.assertEqual(r["state"], "passed")
            log = open(r["log"]).read()
            self.assertIn(f"ARGS --seed {r['seed']} +VERBOSE=1", log)

    def test_max_parallel_of_an_environment_is_respected(self):
        b, _ = self.board(workers=3, run={"max_parallel": 1})
        recs = wait(b, b.submit([{"env": "fake", "test": "slow_pass"}] * 3)["batch"])
        spans = sorted((r["t_start"], r["t_exit"]) for r in recs)
        for (s1, e1), (s2, e2) in zip(spans, spans[1:]):
            self.assertGreaterEqual(s2, e1 - 0.01, "two runs of a max_parallel=1 environment overlapped")

    def test_baseline_is_the_previous_full_run(self):
        b, _ = self.board()
        b1 = b.submit([{"env": "fake", "test": "pass"}], label="all")["batch"]
        wait(b, b1)
        b2 = b.submit([{"env": "fake", "test": "pass"}], label="all")["batch"]
        wait(b, b2)
        self.assertEqual(b.baseline_for(exclude_batch=b2)["batch"], b1)
        self.assertEqual(len(b.history), 2)
        self.assertEqual(json.loads((b.workdir / "history.jsonl").read_text().splitlines()[0])["batch"], b1)

    def test_invalid_manifest_does_not_stop_the_others_and_reload_adds_new_ones(self):
        good = FakeEnv(name="good")
        self.envs.append(good)
        bad = good.tmp / "bad.json"
        bad.write_text('{"manifest_version": 1, "name": "bad"}')
        b = Board([str(good.tmp)], good.tmp / "work", workers=1)
        self.assertEqual(list(b.envs), ["good"])
        self.assertEqual(len(b.invalid), 1)
        data = json.loads(good.path.read_text())
        data["name"] = "late"
        (good.tmp / "late.json").write_text(json.dumps(data))
        b.reload()
        self.assertEqual(sorted(b.envs), ["good", "late"])


if __name__ == "__main__":
    unittest.main()
