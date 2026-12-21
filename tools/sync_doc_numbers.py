#!/usr/bin/env python3
"""Maintainer tool (not part of run_all): after the final run_all, copy each
marked number in the docs from its results file, at the doc's precision, so the
shipped docs and the shipped results/ agree exactly. Then check_docs.py is run."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from check_docs import MARK, lookup  # noqa: E402


def main():
    for d in sys.argv[1:]:
        p = ROOT / d
        text = p.read_text()

        def rep(m):
            num, spec = m.group(1), m.group(2).split("|")
            rest = spec[1:]
            keys = rest[:-1] if rest and re.match(r"^(lt|gt):", rest[-1]) else rest
            val = lookup(spec[0], keys)
            if val is None:
                raise SystemExit(f"{d}: no value for {m.group(2)}")
            dec = len(num.split(".")[1]) if "." in num else 0
            try:
                new = f"{float(val):.{dec}f}"
            except ValueError:
                new = val
            return m.group(0).replace(num, new, 1)
        new_text = MARK.sub(rep, text)
        if new_text != text:
            p.write_text(new_text)
            print(f"updated {d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
