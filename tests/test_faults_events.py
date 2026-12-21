"""Member C: progress events (mc1). Broken event lines must be caught, never crash a run."""
import unittest

from helpers import FakeEnv
from missionctl.events import JobProgress, format_event, parse_line
from missionctl.runner import execute


class EventParser(unittest.TestCase):
    def test_valid_line(self):
        ev, err = parse_line("@mc parse 3/12 tmr_datasheet.pdf#p3 chars=2311 score=0.5")
        self.assertIsNone(err)
        self.assertEqual((ev["stage"], ev["i"], ev["n"], ev["item"]), ("parse", 3, 12, "tmr_datasheet.pdf#p3"))
        self.assertEqual(ev["metrics"], {"chars": 2311.0, "score": 0.5})

    def test_ordinary_output_is_ignored(self):
        self.assertEqual(parse_line("TEST PASSED"), (None, None))

    def test_broken_lines_are_reported(self):
        for line, why in [("@mc parse 7/5 doc.pdf", "larger"), ("@mc parse 1/0", "n must be"),
                          ("@mc parse x/5", "malformed"), ("@mcparse 1/5", "malformed"),
                          ("@mc Parse 1/5", "malformed"), ("@mc parse 1/5 two words", "malformed"),
                          ("@mc parse 1/5 doc k=notanumber", "malformed")]:
            with self.subTest(line=line):
                ev, err = parse_line(line)
                self.assertIsNone(ev)
                self.assertIn(why, err)

    def test_format_round_trip(self):
        line = format_event("score", 1, 1, "a b=c", recall=0.83, count=4)
        ev, err = parse_line(line)
        self.assertIsNone(err, line)
        self.assertEqual(ev["item"], "a_b-c")

    def test_progress_keeps_last_state_per_stage(self):
        p = JobProgress()
        for ln in ["@mc read 1/2 a", "@mc parse 1/2 a", "@mc read 2/2 b", "garbage", "@mc read 3/2 c"]:
            p.feed(ln)
        d = p.as_dict()
        self.assertEqual([s["name"] for s in d["stages"]], ["read", "parse"])
        self.assertEqual(d["stages"][0]["i"], 2)
        self.assertEqual((d["events"], d["bad_events"]), (3, 1))


class EventsThroughTheRunner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = FakeEnv()
        cls.m = cls.env.manifest()

    @classmethod
    def tearDownClass(cls):
        cls.env.cleanup()

    def test_events_arrive_while_the_job_runs(self):
        seen = []
        r = execute(self.m, {"test": "events_ok", "seed": 1}, self.env.tmp / "r1", on_event=seen.append)
        self.assertEqual(r["state"], "passed")
        self.assertEqual(r["progress"]["events"], 5)
        self.assertEqual(len(seen), 5, "every event line must reach the board as it is printed")
        self.assertEqual(seen[0]["stages"][0]["i"], 1)

    def test_broken_events_are_counted_and_the_run_still_gets_its_verdict(self):
        r = execute(self.m, {"test": "events_bad", "seed": 1}, self.env.tmp / "r2")
        self.assertEqual(r["state"], "passed")
        self.assertEqual(r["progress"]["bad_events"], 3)
        self.assertEqual(r["progress"]["events"], 1)


if __name__ == "__main__":
    unittest.main()
