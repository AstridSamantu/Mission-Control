#!/usr/bin/env python3
"""Innovation measurement: what do mc1 progress events cost? -> results/event_overhead.csv

The same deterministic job (jobs/doc_scan.py, every document of the pack x REPEAT)
runs 11 times with events off (MC_EVENTS=0, the plain baseline: the board sees only
start and end) and 11 times with events on, alternating, each time through the
board's own runner (pipe + line reader + mc1 parser), exactly as on the board.
Reported: the job's own CPU time (its own clock, so Python start-up is
excluded); the overhead from the fastest run of each kind (the run least
disturbed by the machine; the usual estimate when timings are noisy), the
median of the 11 paired on/off ratios, and the spread of identical runs; the direct cost of
emitting one event and the overhead it predicts, events per run, bytes per event against the same events
written as JSON, the board's parse cost per event, and how many progress updates
the page can show (0 without events).
"""
import csv
import json
import os
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

from common import LOGS, RESULTS, ROOT
from missionctl.events import JobProgress, parse_line
from missionctl.manifest import load_file
from missionctl.runner import execute

REPEAT = 30
ROUNDS = 11
EMIT_N = 20000


def job_time(log):
    m = re.search(r"^doc_scan: (\d+) items, mean score ([\d.]+), ([\d.]+) s wall, ([\d.]+) s cpu$", Path(log).read_text(), re.M)
    return int(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))


def main():
    m, _ = load_file(ROOT / "manifests" / "doc_scan.json")
    cmd = f"{{python}} doc_scan.py --pack ../data/pack --repeat {REPEAT}"
    work = LOGS / "events"
    off, on, results = [], [], {}
    cpu_off, cpu_on = [], []
    for k in range(ROUNDS):
        for mode in ("off", "on"):
            r = execute(m, {"test": "doc_scan", "seed": None}, work / f"{mode}_{k}", command=cmd,
                        extra_env={"MC_EVENTS": "0" if mode == "off" else "1"})
            assert r["state"] == "passed", r["reason"]
            items, score, t, cpu = job_time(r["log"])
            (off if mode == "off" else on).append(t)
            (cpu_off if mode == "off" else cpu_on).append(cpu)
            results[mode] = (r, items, score)
    r_on, items, score_on = results["on"]
    r_off, _, score_off = results["off"]
    assert score_on == score_off, "events changed the job's result"
    prog = r_on["progress"]
    lines = [ln for ln in Path(r_on["log"]).read_text().splitlines() if ln.startswith("@mc")]
    mc1_bytes = sum(len(ln) + 1 for ln in lines) / len(lines)
    as_json = []
    for ln in lines:
        ev, _ = parse_line(ln)
        as_json.append(len(json.dumps({"stage": ev["stage"], "i": ev["i"], "n": ev["n"], "item": ev["item"],
                                       "metrics": ev["metrics"]})) + 1)
    t0 = time.perf_counter()
    for _ in range(20):
        p = JobProgress()
        for ln in lines:
            p.feed(ln)
    parse_us = (time.perf_counter() - t0) / (20 * len(lines)) * 1e6
    med_off, med_on = statistics.median(off), statistics.median(on)
    ratio = statistics.median(b / a for a, b in zip(off, on))  # paired rounds: less sensitive to drift
    cpu_ratio = statistics.median(b / a for a, b in zip(cpu_off, cpu_on))
    # direct cost of emitting one event into a pipe that the reader drains (as on the board)
    code = ("import sys, time; sys.path.insert(0, 'jobs'); from mc_events import event; t = time.perf_counter()\n"
            f"for i in range({EMIT_N}): event('parse', i + 1, {EMIT_N}, 'tmr_datasheet.pdf#p3', chars=2311)\n"
            "sys.stderr.write('%.6f' % (time.perf_counter() - t))")
    p = subprocess.run([sys.executable, "-c", code], cwd=str(ROOT), capture_output=True, text=True)
    emit_us = float(p.stderr.strip().splitlines()[-1]) / EMIT_N * 1e6
    rows = [
        ("job", f"doc_scan --repeat {REPEAT} ({items} items x 3 stages)"),
        ("rounds_each", ROUNDS),
        ("job_time_median_s_events_off", f"{med_off:.4f}"),
        ("job_time_median_s_events_on", f"{med_on:.4f}"),
        ("event_overhead_pct", f"{100 * (min(cpu_on) / min(cpu_off) - 1):.1f}"),
        ("event_overhead_median_paired_pct", f"{100 * (cpu_ratio - 1):.1f}"),
        ("job_cpu_spread_pct", f"{100 * (max(cpu_off) / min(cpu_off) - 1):.0f}"),
        ("job_cpu_median_s_events_off", f"{statistics.median(cpu_off):.4f}"),
        ("job_cpu_median_s_events_on", f"{statistics.median(cpu_on):.4f}"),
        ("emit_us_per_event", f"{emit_us:.2f}"),
        ("estimated_overhead_pct_from_emit_cost", f"{100 * emit_us * 1e-6 * prog['events'] / med_off:.1f}"),
        ("events_per_run", prog["events"]),
        ("bad_events", prog["bad_events"]),
        ("mc1_bytes_per_event", f"{mc1_bytes:.1f}"),
        ("json_bytes_per_event", f"{statistics.mean(as_json):.1f}"),
        ("board_parse_us_per_event", f"{parse_us:.2f}"),
        ("progress_updates_visible_events_off", 0),
        ("progress_updates_visible_events_on", prog["events"]),
        ("same_result_with_and_without_events", "yes"),
    ]
    with open(RESULTS / "event_overhead.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "value"])
        w.writerows(rows)
        w.writerow(["job_times_s_events_off", " ".join(f"{x:.4f}" for x in off)])
        w.writerow(["job_times_s_events_on", " ".join(f"{x:.4f}" for x in on)])
        w.writerow(["job_cpu_s_events_off", " ".join(f"{x:.4f}" for x in cpu_off)])
        w.writerow(["job_cpu_s_events_on", " ".join(f"{x:.4f}" for x in cpu_on)])
    for k, v in rows:
        print(f"{k:40s} {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
