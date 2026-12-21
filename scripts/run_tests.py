#!/usr/bin/env python3
"""Run the unit and fault-injection tests (unittest, standard library).

Writes results/tests_m2.txt (verbose output) and results/tests_m2.csv
(one row per test: file, test, result). Exit 1 if any test fails.
"""
import csv
import io
import sys
import unittest

from common import RESULTS, ROOT

sys.path.insert(0, str(ROOT / "tests"))


class Recorder(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows = []

    def _row(self, test, res):
        mod = type(test).__module__
        self.rows.append((mod, f"{type(test).__name__}.{test._testMethodName}", res))

    def addSuccess(self, test):
        super().addSuccess(test); self._row(test, "pass")

    def addFailure(self, test, err):
        super().addFailure(test, err); self._row(test, "FAIL")

    def addError(self, test, err):
        super().addError(test, err); self._row(test, "ERROR")


def main():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(ROOT / "tests"))
    buf = io.StringIO()
    res = unittest.TextTestRunner(stream=buf, verbosity=2, resultclass=Recorder).run(suite)
    text = buf.getvalue()
    (RESULTS / "tests_m2.txt").write_text(text)
    with open(RESULTS / "tests_m2.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "test", "result"])
        w.writerows(sorted(res.rows))
    sys.stdout.write(text.splitlines()[-1] + "\n" if text else "")
    print(f"{res.testsRun} tests, {len(res.failures)} failures, {len(res.errors)} errors")
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
