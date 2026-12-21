#!/usr/bin/env python3
"""results/eval_m2.csv: one row per input and metric (input, metric, tool, value).

tool = true (the hand check), board (Mission Control) or runner_baseline (what a
plain board shows if it trusts each environment's own runner: exit code plus the
runner's summary line or any JUnit file it finds, no timeout).
Every number in docs/M2.md comes from this file (checked by scripts/check_docs.py).
"""
import csv
import statistics
import sys

from common import RESULTS, ROOT


def read(p):
    with open(p, newline="") as fh:
        return list(csv.DictReader(fh))


def main():
    truth = {r["input"]: r for r in read(ROOT / "data" / "hand" / "truth_hand.csv")}
    hand = {r["input"]: r for r in read(RESULTS / "truth_m1.csv")}
    board = {r["input"]: r for r in read(RESULTS / "truth_m2.csv")}
    delays = {r["input"]: float(r["exit_to_client_s"]) for r in read(RESULTS / "update_delay.csv")}
    rows = []

    def add(inp, metric, tool, value):
        rows.append({"input": inp, "metric": metric, "tool": tool,
                     "value": f"{value:.4f}" if isinstance(value, float) else value})

    ok_b = ok_r = 0
    real_b = real_r = sc_b = sc_r = 0
    false_pass_b = false_pass_r = 0
    killed_total = killed_b = killed_r = 0
    for inp, t in truth.items():
        b = board.get(inp)
        tv = t["true_verdict"]
        bv = b["state"] if b else "missing"
        rv = b["baseline_state"] if b else "missing"
        add(inp, "verdict", "true", tv)
        add(inp, "verdict", "board", bv)
        add(inp, "verdict", "runner_baseline", rv)
        add(inp, "correct", "board", int(bv == tv))
        add(inp, "correct", "runner_baseline", int(rv == tv))
        add(inp, "matches_hand_check", "board", int(hand.get(inp, {}).get("true_verdict") == bv))
        if inp in delays:
            add(inp, "update_delay_s", "board", delays[inp])
        ok_b += bv == tv
        ok_r += rv == tv
        if t["scenario"]:
            sc_b += bv == tv; sc_r += rv == tv
        else:
            real_b += bv == tv; real_r += rv == tv
        false_pass_b += bv == "passed" and tv != "passed"
        false_pass_r += rv == "passed" and tv != "passed"
        if tv == "timed_out":
            killed_total += 1
            killed_b += bv == "timed_out"
            killed_r += rv == "timed_out"
    n = len(truth)
    n_sc = sum(1 for t in truth.values() if t["scenario"])
    n_real = n - n_sc
    add("ALL", "inputs", "true", n)
    add("REAL", "inputs", "true", n_real)
    add("SCENARIOS", "inputs", "true", n_sc)
    for tool, ok, real, sc, fp, kl in (("board", ok_b, real_b, sc_b, false_pass_b, killed_b),
                                       ("runner_baseline", ok_r, real_r, sc_r, false_pass_r, killed_r)):
        add("ALL", "verdicts_correct", tool, ok)
        add("ALL", "verdict_accuracy", tool, ok / n)
        add("REAL", "verdicts_correct", tool, real)
        add("REAL", "verdict_accuracy", tool, real / n_real)
        add("SCENARIOS", "verdicts_correct", tool, sc)
        add("ALL", "false_passes", tool, fp)
        add("ALL", "hung_or_killed_shown_timed_out", tool, kl)
    add("ALL", "hung_or_killed_inputs", "true", killed_total)
    add("ALL", "board_matches_hand_check", "board", sum(int(r["value"]) for r in rows if r["metric"] == "matches_hand_check"))
    d = list(delays.values())
    add("ALL", "update_delay_runs", "board", len(d))
    add("ALL", "update_delay_max_s", "board", max(d))
    add("ALL", "update_delay_median_s", "board", statistics.median(d))
    res = {r["metric"]: r["value"] for r in read(RESULTS / "board_resources.csv")}
    add("ALL", "board_rss_peak_mb", "board", float(res["rss_peak_mb"]))
    add("ALL", "regression_wall_s", "board", float(res["wall_s"]))
    ev = {r["metric"]: r["value"] for r in read(RESULTS / "event_overhead.csv")}
    for k in ("event_overhead_pct", "event_overhead_median_paired_pct", "job_cpu_spread_pct",
              "estimated_overhead_pct_from_emit_cost", "emit_us_per_event",
              "mc1_bytes_per_event", "json_bytes_per_event", "board_parse_us_per_event"):
        add("doc_scan", k, "events_on", float(ev[k]))
    add("doc_scan", "job_time_median_s", "events_off", float(ev["job_time_median_s_events_off"]))
    add("doc_scan", "job_time_median_s", "events_on", float(ev["job_time_median_s_events_on"]))
    add("doc_scan", "job_cpu_median_s", "events_off", float(ev["job_cpu_median_s_events_off"]))
    add("doc_scan", "job_cpu_median_s", "events_on", float(ev["job_cpu_median_s_events_on"]))
    for tool in ("off", "on"):
        add("doc_scan", "job_cpu_min_s", f"events_{tool}", min(float(x) for x in ev[f"job_cpu_s_events_{tool}"].split()))
    add("doc_scan", "events_per_run", "events_on", int(ev["events_per_run"]))
    add("doc_scan", "progress_updates_visible", "events_on", int(ev["progress_updates_visible_events_on"]))
    add("doc_scan", "progress_updates_visible", "events_off", int(ev["progress_updates_visible_events_off"]))
    tests = read(RESULTS / "tests_m2.csv")
    add("ALL", "unit_and_fault_tests", "board", len(tests))
    add("ALL", "unit_and_fault_tests_passed", "board", sum(t["result"] == "pass" for t in tests))
    add("ALL", "fault_tests", "board", sum(t["file"].startswith("test_faults") for t in tests))
    add("ALL", "fault_tests_passed", "board", sum(t["file"].startswith("test_faults") and t["result"] == "pass" for t in tests))
    val = (RESULTS / "validator_faults.txt").read_text()
    add("ALL", "broken_manifests", "validator", val.count(": INVALID") + val.count(": VALID"))
    add("ALL", "broken_manifests_rejected", "validator", val.count(": INVALID"))
    real = (RESULTS / "validator_m2.txt").read_text()
    add("ALL", "manifests_valid", "validator", real.count(": VALID"))
    with open(RESULTS / "eval_m2.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["input", "metric", "tool", "value"])
        w.writeheader()
        w.writerows(rows)
    summary = [r for r in rows if r["input"] in ("ALL", "REAL", "SCENARIOS", "doc_scan")]
    text = "\n".join(f"{r['input']:9s} {r['metric']:32s} {r['tool']:16s} {r['value']}" for r in summary) + "\n"
    (RESULTS / "eval_summary.txt").write_text(text)
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
