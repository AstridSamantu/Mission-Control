#!/usr/bin/env python3
"""doc_scan: a non-test job the board can follow (innovation demo).

Scans the hand-over documents like an extraction run would: every PDF page,
RTL file and register file goes through three stages (read, parse, score) and
the job reports its progress with mc1 events (one line per item and stage).

    python3 doc_scan.py --pack ../data/pack [--repeat N] [--sleep S]
    MC_EVENTS=0 python3 doc_scan.py ...     # same work, no events (overhead baseline)

The work is deterministic; the summary line at the end is the job's result.
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mc_events import event  # noqa: E402

REG_NAME = re.compile(r"\b([A-Z][A-Z0-9_]{1,15})\s+0x[0-9A-Fa-f]{2}\b")
PORT = re.compile(r"^\s*(input|output|inout)\b", re.M)


def documents(pack: Path):
    docs = []
    for p in sorted(pack.rglob("*")):
        if not p.is_file():
            continue
        if p.suffix == ".pdf":
            try:
                from pypdf import PdfReader
                reader = PdfReader(str(p))
                for k, page in enumerate(reader.pages, 1):
                    docs.append((f"{p.name}#p{k}", lambda page=page: page.extract_text() or ""))
            except Exception as e:  # pypdf missing or unreadable PDF: one item that reports it
                docs.append((p.name, lambda e=e: ""))
        elif p.suffix in (".sv", ".jsonl", ".md", ".py"):
            docs.append((p.name, lambda p=p: p.read_text(errors="replace")))
    return docs


def parse(name, text):
    if name.endswith(".jsonl"):
        recs = [json.loads(ln) for ln in text.splitlines() if ln.strip()]
        return {"records": len(recs), "fields": sum(len(r.get("fields", [])) for r in recs)}
    if name.endswith(".sv"):
        return {"ports": len(PORT.findall(text)), "lines": text.count("\n")}
    return {"regs": len(REG_NAME.findall(text)), "words": len(text.split())}


def score(name, facts):
    # a stand-in metric: share of non-empty facts
    vals = list(facts.values())
    return sum(1 for v in vals if v) / max(1, len(vals))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--repeat", type=int, default=1, help="scan the documents N times (more work)")
    ap.add_argument("--sleep", type=float, default=0.0, help="extra seconds per item (to watch the page)")
    a = ap.parse_args()
    docs = documents(Path(a.pack))
    n = len(docs) * a.repeat
    t0 = time.time()
    c0 = time.process_time()
    total = 0.0
    k = 0
    for r in range(a.repeat):
        for name, read in docs:
            k += 1
            text = read()
            event("read", k, n, name, chars=len(text))
            facts = parse(name, text)
            event("parse", k, n, name, facts=len(facts))
            s = score(name, facts)
            total += s
            event("score", k, n, name, score=s)
            if a.sleep:
                time.sleep(a.sleep)
    print(f"doc_scan: {n} items, mean score {total / max(1, n):.3f}, {time.time() - t0:.3f} s wall, "
          f"{time.process_time() - c0:.3f} s cpu")


if __name__ == "__main__":
    main()
