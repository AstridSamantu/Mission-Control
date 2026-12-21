"""Progress events for jobs that are not tests (Member C, innovation).

Format "mc1": ONE text line on the job's standard output, flushed at once.

    @mc <stage> <i>/<n> [<item>] [<key>=<number> ...]

    stage   [a-z][a-z0-9_]{0,23}      e.g. read, parse, score
    i/n     0 <= i <= n, n >= 1        items of that stage done / total
    item    optional, no spaces, no '=' (the document, page or record just done)
    metrics optional key=number pairs (a score, a count, a time)

Examples
    @mc parse 3/12 tmr_datasheet.pdf#p3 chars=2311
    @mc score 1/1 - recall=0.83

Why this shape: it is the smallest line that still answers "which stage, how
far, on what, with which number"; it needs no JSON library in the job, it is
readable in a plain log, and a job that does not know the board still runs
(the lines are just text). Every other line of output is ignored by the parser.
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, Optional, Tuple

PREFIX = "@mc"
EVENT_RE = re.compile(
    r"^@mc ([a-z][a-z0-9_]{0,23}) (\d{1,9})/(\d{1,9})"
    r"(?: ([^\s=]{1,120}))?"
    r"((?: [A-Za-z_][A-Za-z0-9_]{0,23}=-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)*)\s*$")


def parse_line(line: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Return (event, None) for a valid event, (None, reason) for a broken one,
    and (None, None) for an ordinary output line."""
    if not line.startswith(PREFIX):
        return None, None
    m = EVENT_RE.match(line.rstrip("\r\n"))
    if not m:
        return None, "malformed event line"
    i, n = int(m.group(2)), int(m.group(3))
    if n < 1:
        return None, "n must be >= 1"
    if i > n:
        return None, f"i={i} is larger than n={n}"
    metrics: Dict[str, float] = {}
    for kv in m.group(5).split():
        k, v = kv.split("=", 1)
        metrics[k] = float(v)
    return {"stage": m.group(1), "i": i, "n": n, "item": m.group(4) or "", "metrics": metrics}, None


class JobProgress:
    """Live progress of one run, built from its event lines."""

    def __init__(self) -> None:
        self.stages: Dict[str, Dict[str, Any]] = {}
        self.order: list = []
        self.events = 0
        self.bad = 0
        self.last_bad = ""
        self.bytes = 0
        self.t_last = 0.0

    def feed(self, line: str) -> Optional[Dict[str, Any]]:
        ev, err = parse_line(line)
        if err:
            self.bad += 1
            self.last_bad = f"{err}: {line.strip()[:120]}"
            return None
        if ev is None:
            return None
        self.events += 1
        self.bytes += len(line.encode("utf-8", "replace"))
        self.t_last = time.time()
        st = ev["stage"]
        if st not in self.stages:
            self.order.append(st)
        self.stages[st] = {"i": ev["i"], "n": ev["n"], "item": ev["item"], "metrics": ev["metrics"]}
        return ev

    def as_dict(self) -> Dict[str, Any]:
        return {"stages": [dict(name=s, **self.stages[s]) for s in self.order], "events": self.events,
                "bad_events": self.bad, "last_bad": self.last_bad, "bytes": self.bytes}


def format_event(stage: str, i: int, n: int, item: str = "", **metrics: float) -> str:
    """Build one mc1 line (used by tests; jobs use the tiny copy in jobs/mc_events.py)."""
    parts = [PREFIX, stage, f"{i}/{n}"]
    if item:
        parts.append(item.replace(" ", "_").replace("=", "-"))
    parts += [f"{k}={v:g}" if isinstance(v, float) else f"{k}={v}" for k, v in metrics.items()]
    return " ".join(parts)
