#!/usr/bin/env python3
"""Offline install of the Python packages Andrei's validator needs (jsonschema, pypdf).

No network and no pip needed: the pinned wheels from wheels/ (the versions in
requirements.txt) are unpacked into .deps/, which run_all.sh and ./mc put first
on PYTHONPATH. The same versions are used on every machine, whatever the system
has installed, so the results do not depend on Debian's package versions.
Wheels are for CPython 3.9-3.14 on x86_64 and aarch64 Linux.
"""
import platform
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHEELS = ROOT / "wheels"
DEPS = ROOT / ".deps"
CHECK = ("import jsonschema, referencing, pypdf, rpds; "
         "from referencing import Registry; print(jsonschema.__name__, pypdf.__version__)")


def importable(extra_path=None):
    env = dict(__import__("os").environ)
    if extra_path:
        env["PYTHONPATH"] = str(extra_path) + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    p = subprocess.run([sys.executable, "-c", CHECK], capture_output=True, text=True, env=env)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def compatible(name):
    if name.endswith("-py3-none-any.whl"):
        return True
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    m = re.search(r"-(cp\d+)-(cp\d+|abi3)-([^-]+)\.whl$", name)
    if not m:
        return False
    arch = platform.machine().lower()
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(arch, arch)
    return m.group(1) == tag and arch in m.group(3) and "manylinux" in m.group(3)


def main():
    mark = DEPS / f".installed-cp{sys.version_info.major}{sys.version_info.minor}-{platform.machine()}"
    if mark.exists():
        ok, msg = importable(DEPS)
        if ok:
            print(f"python packages OK from .deps/ ({msg})")
            return 0
    DEPS.mkdir(exist_ok=True)
    picked = [w for w in sorted(WHEELS.glob("*.whl")) if compatible(w.name)]
    if not any(w.name.startswith("rpds_py") for w in picked):
        print(f"no rpds_py wheel for Python {sys.version.split()[0]} on {platform.machine()} in wheels/; "
              f"install python3-jsonschema (>= 4.18) and python3-pypdf from Debian instead", file=sys.stderr)
        return 1
    for w in picked:
        with zipfile.ZipFile(w) as z:
            z.extractall(DEPS)
    ok, msg = importable(DEPS)
    if ok:
        mark.write_text("\n".join(w.name for w in picked) + "\n")
    print(("installed offline into .deps/: " if ok else "FAILED: ") + ", ".join(w.name for w in picked))
    if not ok:
        print(msg, file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
