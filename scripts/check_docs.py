#!/usr/bin/env python3
"""Check that every number quoted in the docs matches its results file.

In the docs each quoted number is followed by an invisible marker:
    1.00<!--src:eval_m2.csv|ALL|verdict_accuracy|board-->
    0.008<!--src:eval_m2.csv|ALL|update_delay_max_s|board|lt:2-->
    2.6<!--src:event_overhead.csv|event_overhead_pct|lt:10-->
eval_m2.csv is keyed by input|metric|tool; other CSV files by their first
column. Without a check the number must equal the file's value at the doc's
precision; 'lt:X' marks a timing that changes from run to run: the file's value
must stay below X (the doc shows the value of the shipped run).
Writes results/doc_check.txt; exit 1 on any mismatch.
"""
import csv
import re
import sys

from common import RESULTS, ROOT

MARK = re.compile(r"(-?\d+(?:\.\d+)?)\s*%?\s*<!--src:([^>]+?)-->")


def lookup(fname, keys):
    with open(RESULTS / fname, newline="") as fh:
        rows = list(csv.reader(fh))
    head, body = rows[0], rows[1:]
    if fname == "eval_m2.csv":
        for r in body:
            if r[:3] == keys[:3]:
                return r[3]
    else:
        for r in body:
            if r[0] == keys[0]:
                return r[1]
    return None


def main():
    docs = sys.argv[1:] or ["docs/M2.md"]
    out, bad, n = [], 0, 0
    for d in docs:
        text = (ROOT / d).read_text()
        for m in MARK.finditer(text):
            n += 1
            num, spec = m.group(1), m.group(2).split("|")
            fname, rest = spec[0], spec[1:]
            check = rest[-1] if rest and re.match(r"^(lt|gt):", rest[-1]) else None
            keys = rest[:-1] if check else rest
            line = text.count("\n", 0, m.start()) + 1
            val = lookup(fname, keys)
            if val is None:
                ok, why = False, "no such value in the results file"
            elif check:
                op, lim = check.split(":")
                v = float(val)
                ok = v < float(lim) if op == "lt" else v > float(lim)
                why = f"file value {val} {'<' if op == 'lt' else '>'} {lim}"
            else:
                dec = len(num.split(".")[1]) if "." in num else 0
                try:
                    ok = abs(float(val) - float(num)) <= 0.5 * 10 ** -dec + 1e-12
                except ValueError:
                    ok = val == num
                why = f"file value {val}"
            bad += not ok
            out.append(f"{'OK  ' if ok else 'BAD '} {d}:{line} {num} <- {'|'.join(spec)} ({why})")
    out.append(f"{n} numbers checked, {bad} mismatched")
    (RESULTS / "doc_check.txt").write_text("\n".join(out) + "\n")
    print(out[-1])
    for ln in out:
        if ln.startswith("BAD"):
            print(ln)
    return 1 if bad or n == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
