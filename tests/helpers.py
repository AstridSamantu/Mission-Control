"""Shared helpers for the unit and fault-injection tests (standard library unittest)."""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
FAKE = ROOT / "tests" / "fixtures" / "envs" / "fake"

from missionctl.manifest import load_file  # noqa: E402


def fake_manifest_data(**over):
    d = {
        "manifest_version": 1, "name": "fake", "description": "fault injection env", "kind": "tests",
        "root": "env", "requires": [],
        "list": {"command": "{python} fake.py --list"},
        "run": {"command": "{python} fake.py {test} --seed {seed}", "timeout_s": 3, "max_parallel": 4},
        "seeds": {"supported": True, "default": [1]},
        "verdict": {"ok_exit_codes": [0],
                    "error_patterns": ["^Traceback \\(most recent call last\\)"],
                    "fail_patterns": ["^ERROR ", "^CHECK \\S+ FAIL", "^TEST FAILED"],
                    "pass_pattern": "^TEST PASSED\\s*$"},
        "runner_verdict": {"pass_pattern": "^TEST PASSED", "fail_pattern": "^TEST FAILED"},
    }
    for k, v in over.items():
        if v is None:
            d.pop(k, None)
        elif isinstance(v, dict) and isinstance(d.get(k), dict) and not k.startswith("="):
            d[k] = dict(d[k], **v)
        else:
            d[k] = v
    return d


class FakeEnv:
    """A private copy of the fake environment plus a manifest, in a temp folder."""

    def __init__(self, name="fake", **over):
        self.tmp = Path(tempfile.mkdtemp(prefix="mc_test_"))
        shutil.copytree(FAKE, self.tmp / "env")
        self.data = fake_manifest_data(name=name, **over)
        self.path = self.tmp / f"{name}.json"
        self.path.write_text(json.dumps(self.data, indent=1))

    def manifest(self):
        m, issues = load_file(self.path)
        assert m is not None, [str(i) for i in issues]
        return m

    def cleanup(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def pid_alive(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False
