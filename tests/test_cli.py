"""Command line: headless run, rerun list (Topic 9) and artifacts (Topics 6/8 kill matrix)."""
import csv
import io
import unittest
from contextlib import redirect_stdout

from helpers import FakeEnv
from missionctl.__main__ import main, parse_rerun_list
from missionctl.board import Board, BoardError


class Cli(unittest.TestCase):
    def setUp(self):
        self.env = FakeEnv(artifacts=[{"label": "kill matrix", "path": "kill_matrix.csv"}])

    def tearDown(self):
        self.env.cleanup()

    def test_rerun_list_runs_exactly_the_listed_tests(self):
        rl = self.env.tmp / "rerun.txt"
        rl.write_text("# from Topic 9\nfake/pass@3\nfake/fail\n\nfake/hang@1   # still hangs\n")
        out_csv = self.env.tmp / "out.csv"
        with redirect_stdout(io.StringIO()):
            rc = main(["run", "--manifests", str(self.env.tmp), "--workdir", str(self.env.tmp / "w"),
                       "--rerun-list", str(rl), "--csv", str(out_csv)])
        self.assertEqual(rc, 0)
        rows = list(csv.DictReader(open(out_csv)))
        self.assertEqual([(r["test"], r["seed"], r["state"]) for r in rows],
                         [("pass", "3", "passed"), ("fail", "1", "failed"), ("hang", "1", "timed_out")])

    def test_bad_rerun_list_line_is_refused(self):
        rl = self.env.tmp / "bad.txt"
        rl.write_text("just_a_name\n")
        with self.assertRaisesRegex(BoardError, "not env/test"):
            parse_rerun_list(str(rl))

    def test_kill_matrix_artifact_is_shown_as_rows(self):
        b = Board([str(self.env.path)], self.env.tmp / "w2", workers=1)
        a = b.artifact("fake", 0)
        self.assertEqual(a["rows"][0], ["mutant", "check_reset", "check_rw"])
        self.assertEqual(len(a["rows"]), 3)
        with self.assertRaises(BoardError):
            b.artifact("fake", 5)


if __name__ == "__main__":
    unittest.main()
