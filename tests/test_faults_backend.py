"""Member B: back end. Every verdict rule gets a deliberately broken input and must fire.

The fake environment (fixtures/envs/fake/fake.py) reproduces each lie or failure
found in the hand-over pack, plus a few more (crash, external kill, orphan).
"""
import os
import threading
import time
import unittest

from helpers import FakeEnv, pid_alive
from missionctl.runner import execute, group_members

JUNIT = {"verdict": {"junit": {"path": "results/junit_{test}.xml", "must_be_fresh": True},
                     "pass_pattern": "^TEST PASSED\\s*$"},
         "runner_verdict": {"junit": "results/junit_{test}.xml"}}
CHECKS = {"verdict": {"require_patterns": ["^\\d+ records, \\d+ invalid$"],
                      "fail_patterns": ["^FAIL ", "^\\d+ records, [1-9]\\d* invalid$"],
                      "pass_pattern": "^[1-9]\\d* records, 0 invalid$"},
          "runner_verdict": {"pass_pattern": "^rezultat: REUSIT$", "fail_pattern": "^rezultat: ESUAT$"}}


class Base(unittest.TestCase):
    over = {}

    @classmethod
    def setUpClass(cls):
        cls.env = FakeEnv(**cls.over)
        cls.m = cls.env.manifest()
        cls.n = 0

    @classmethod
    def tearDownClass(cls):
        cls.env.cleanup()

    def run_mode(self, mode, **kw):
        type(self).n += 1
        pids = []
        r = execute(self.m, {"test": mode, "seed": 1, "plusargs": []},
                    self.env.tmp / "runs" / f"{self.n}_{mode}", on_start=pids.append, **kw)
        r["pgid"] = pids[0] if pids else None
        return r


class TimeoutsAndKills(Base):
    def test_hung_test_ends_timed_out_never_passed(self):
        t = time.time()
        r = self.run_mode("hang", timeout_s=1)
        self.assertEqual(r["state"], "timed_out")
        self.assertLess(time.time() - t, 4.0)
        self.assertEqual(r["baseline"]["state"], "hang")

    def test_pass_line_then_hang_is_timed_out_not_passed(self):
        r = self.run_mode("pass_then_hang", timeout_s=1)
        self.assertEqual(r["state"], "timed_out")

    def test_hung_child_is_killed_with_its_parent(self):
        r = self.run_mode("child_hang", timeout_s=1)
        self.assertEqual(r["state"], "timed_out")
        self.assertEqual(group_members(r["pgid"]), [], "a child of the hung test is still alive")

    def test_process_left_behind_after_exit_is_killed(self):
        r = self.run_mode("orphan_after_pass")
        self.assertEqual(r["state"], "passed")
        self.assertTrue(r["leftover_killed"])
        pid = int((self.env.tmp / "env" / "orphan.pid").read_text())
        time.sleep(0.2)
        self.assertFalse(pid_alive(pid), "the background process survived the test")

    def test_stop_from_the_board_is_timed_out(self):
        stop = threading.Event()
        threading.Timer(0.3, stop.set).start()
        r = self.run_mode("hang", stop=stop, timeout_s=30)
        self.assertEqual(r["state"], "timed_out")
        self.assertIn("stopped", r["reason"])

    def test_killed_from_outside_is_timed_out_never_passed(self):
        r = self.run_mode("selfkill")
        self.assertEqual(r["state"], "timed_out")
        self.assertIn("SIGKILL", r["reason"])

    def test_crash_by_signal_is_error(self):
        r = self.run_mode("segv")
        self.assertEqual(r["state"], "error")
        self.assertIn("SIGSEGV", r["reason"])


class TextVerdicts(Base):
    def test_pass_and_fail_counted_from_the_lines(self):
        self.assertEqual(self.run_mode("pass")["state"], "passed")
        self.assertEqual(self.run_mode("fail")["state"], "failed")

    def test_fail_line_beats_a_pass_summary(self):  # quick_rc2
        r = self.run_mode("error_line_then_pass")
        self.assertEqual(r["state"], "failed")
        self.assertEqual(r["evidence"]["line"], 1)
        self.assertEqual(r["evidence"]["text"], "ERROR reset value wrong")
        self.assertEqual(r["baseline"]["state"], "passed", "the plain baseline should be fooled here")

    def test_no_verdict_line_is_error(self):  # regress.py prints only 'done'
        self.assertEqual(self.run_mode("no_verdict")["state"], "error")

    def test_pass_text_inside_another_line_is_not_a_pass(self):
        self.assertEqual(self.run_mode("not_anchored")["state"], "error")

    def test_traceback_is_error_not_failed(self):  # gpio_export
        r = self.run_mode("crash")
        self.assertEqual(r["state"], "error")
        self.assertIn("Traceback", r["evidence"]["text"])

    def test_unexpected_exit_code_is_error(self):
        r = self.run_mode("exit3")
        self.assertEqual(r["state"], "error")
        self.assertIn("exit code 3", r["reason"])


class LaunchFailure(Base):
    over = {"run": {"command": "no_such_program_xyz {test} --seed {seed}"}}

    def test_program_that_cannot_start_is_error(self):
        r = self.run_mode("pass")
        self.assertEqual(r["state"], "error")
        self.assertIn("could not start", r["reason"])


class JUnitVerdicts(Base):
    over = JUNIT

    def junit_file(self, name):
        return self.env.tmp / "env" / "results" / f"junit_{name}.xml"

    def test_junit_pass_fail_error_skip_malformed(self):
        self.assertEqual(self.run_mode("junit_pass")["state"], "passed")
        self.assertEqual(self.run_mode("junit_fail")["state"], "failed")
        self.assertEqual(self.run_mode("junit_error")["state"], "error")
        self.assertEqual(self.run_mode("junit_skip")["state"], "error")
        self.assertEqual(self.run_mode("junit_malformed")["state"], "error")

    def test_missing_junit_is_error(self):  # smoke_eco17 on a clean checkout
        r = self.run_mode("junit_none")
        self.assertEqual(r["state"], "error")
        self.assertIn("no JUnit file", r["reason"])

    def test_old_junit_from_an_earlier_run_is_not_read_as_pass(self):  # smoke_eco17 after any earlier run
        f = self.junit_file("junit_none")
        f.parent.mkdir(exist_ok=True)
        f.write_text('<?xml version="1.0"?><testsuite tests="1"><testcase name="junit_none">'
                     '<system-out>TEST PASSED</system-out></testcase></testsuite>')
        old = time.time() - 3600
        os.utime(f, (old, old))
        r = self.run_mode("junit_none")
        self.assertEqual(r["state"], "error")
        self.assertIn("not written by this run", r["reason"])
        self.assertEqual(r["baseline"]["state"], "passed", "the plain baseline should be fooled here")

    def test_recent_but_unchanged_junit_is_also_stale(self):
        f = self.junit_file("junit_none")
        f.parent.mkdir(exist_ok=True)
        f.write_text('<?xml version="1.0"?><testsuite tests="1"><testcase name="x"/></testsuite>')
        r = self.run_mode("junit_none")
        self.assertEqual(r["state"], "error")


class SummaryLines(Base):
    over = CHECKS

    def test_runner_says_failed_but_the_check_never_ran(self):  # verifica.py without jsonschema
        r = self.run_mode("summary_missing")
        self.assertEqual(r["state"], "error")
        self.assertIn("expected line", r["reason"])
        self.assertEqual(r["baseline"]["state"], "failed", "the plain baseline should be fooled here")

    def test_zero_records_checked_is_not_a_pass(self):
        self.assertEqual(self.run_mode("summary_zero")["state"], "error")

    def test_real_summary_passes(self):
        self.assertEqual(self.run_mode("summary_ok")["state"], "passed")


if __name__ == "__main__":
    unittest.main()
