#!/usr/bin/env python3
"""Check the minimum setup before anything in results/ is overwritten.

Writes the tool versions to the given file. Exit 0 = everything present,
2 = something is missing (run_all.sh then stops and leaves results/ alone).
"""
import argparse
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


def version(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        return (p.stdout + p.stderr).strip().splitlines()[0] if (p.stdout + p.stderr).strip() else "?"
    except (OSError, subprocess.TimeoutExpired):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    rows, missing = [], []
    py = sys.version.split()[0]
    rows.append(("python3", py, sys.version_info >= (3, 9)))
    for tool, argv in (("iverilog", ["iverilog", "-V"]), ("vvp", ["vvp", "-V"]), ("verilator", ["verilator", "--version"]),
                       ("make", ["make", "--version"]), ("g++", ["g++", "--version"])):
        v = version(argv) if shutil.which(tool) else None
        ok = v is not None
        if tool == "verilator" and ok:
            m = re.search(r"Verilator (\d+)\.(\d+)", v)
            ok = bool(m) and int(m.group(1)) >= 5  # --binary and --timing need Verilator 5
            if not ok:
                v += "  (too old: regress.py needs Verilator >= 5 for --binary --timing)"
        rows.append((tool, v or "NOT FOUND", ok))
    p = subprocess.run([sys.executable, "-c", "import jsonschema, referencing, pypdf; import importlib.metadata as m; "
                        "print('jsonschema', m.version('jsonschema'), 'pypdf', m.version('pypdf'))"],
                       capture_output=True, text=True)
    rows.append(("python packages", (p.stdout or p.stderr).strip().splitlines()[-1] if (p.stdout or p.stderr) else "?",
                 p.returncode == 0))
    lines = [f"machine: {platform.system()} {platform.release()} {platform.machine()}"]
    try:
        osr = dict(ln.split("=", 1) for ln in Path("/etc/os-release").read_text().splitlines() if "=" in ln)
        lines.append(f"os: {osr.get('PRETTY_NAME', '?').strip(chr(34))}")
    except OSError:
        pass
    for name, v, ok in rows:
        lines.append(f"{'OK  ' if ok else 'MISS'} {name:16s} {v}")
        if not ok:
            missing.append(name)
    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if a.out:
        Path(a.out).write_text(text)
    if missing:
        print("\nMissing: " + ", ".join(missing), file=sys.stderr)
        print("On Debian 12/13: sudo apt install python3 iverilog verilator make g++", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
