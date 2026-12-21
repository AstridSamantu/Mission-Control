"""Member A: manifest validator. Every planted defect must make the validator fire."""
import json
import shutil
import unittest
from pathlib import Path

from helpers import ROOT, FakeEnv
from missionctl.manifest import discover, validate_paths

BROKEN = ROOT / "tests" / "fixtures" / "broken_manifests"
EXPECTED = json.loads((ROOT / "tests" / "fixtures" / "broken_expected.json").read_text())


class BrokenManifests(unittest.TestCase):
    def test_every_broken_manifest_is_rejected_with_its_reason(self):
        paths = discover([str(BROKEN)])
        self.assertEqual(sorted(p.name for p in paths), sorted(EXPECTED))
        good, report = validate_paths(paths)
        self.assertEqual(good, [], "a broken manifest was accepted")
        for p, issues, _ in report:
            with self.subTest(manifest=p.name):
                errors = [str(i) for i in issues if i.level == "ERROR"]
                self.assertTrue(errors, f"{p.name}: no error reported")
                self.assertTrue(any(EXPECTED[p.name] in e for e in errors),
                                f"{p.name}: expected '{EXPECTED[p.name]}' in {errors}")

    def test_the_three_real_manifests_and_the_job_are_valid(self):
        good, report = validate_paths(discover([str(ROOT / "manifests")]), check_tools=False)
        names = {m.name: m for m in good}
        self.assertEqual(sorted(names), ["checks", "doc_scan", "gpio", "skb"])
        tests = {p.stem: t for p, _, t in report}
        self.assertEqual(tests["gpio"], ["regs_main", "regs_rc2", "quick_rc2", "irq_wait"])
        self.assertEqual(tests["skb"], ["smoke", "smoke_nightly", "smoke_eco17"])
        self.assertEqual(tests["checks"], ["tmr_export", "tmr_export_v2", "gpio_export"])

    def test_duplicate_environment_names_are_rejected(self):
        a, b = FakeEnv(name="twin"), FakeEnv(name="twin")
        try:
            shutil.copytree(a.tmp / "env", b.tmp / "env2")
            good, report = validate_paths([a.path, b.path])
            self.assertEqual(len(good), 1)
            self.assertIn("already used", " ".join(str(i) for i in report[1][1]))
        finally:
            a.cleanup(); b.cleanup()

    def test_missing_tool_is_a_warning_not_an_error(self):
        env = FakeEnv(requires=["no_such_simulator_xyz"])
        try:
            good, report = validate_paths([env.path])
            self.assertEqual(len(good), 1)
            self.assertTrue(any(i.level == "WARN" and "no_such_simulator_xyz" in i.msg for i in report[0][1]))
        finally:
            env.cleanup()

    def test_stale_junit_allowed_only_with_a_warning(self):
        env = FakeEnv(verdict={"junit": {"path": "results/junit_{test}.xml", "must_be_fresh": False}})
        try:
            good, report = validate_paths([env.path])
            self.assertTrue(any("must_be_fresh" in i.where and i.level == "WARN" for i in report[0][1]))
        finally:
            env.cleanup()


if __name__ == "__main__":
    unittest.main()
