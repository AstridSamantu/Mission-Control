#!/usr/bin/env python3
"""Evaluation run of the board (Member B + C), written to results/truth_m2.csv.

1. Starts the real board server (python3 -m missionctl serve) as a separate
   process, connects to its live event stream like the page does, and asks it
   to run every test of every environment ("Run all", seed 1) plus the SKB tests
   with seed 5 at the same time. For every finished test the delay from the
   test's exit to the event reaching the client is recorded, and the server's
   memory is sampled (it runs beside the regression it drives).
2. Runs the three fault scenarios of data/hand/truth_hand.csv through the same
   back end (missionctl.runner.execute): stale JUnit, missing jsonschema, Ctrl+C.
"""
import csv
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

from common import ENVS, LOGS, RESULTS, ROOT, portable
from missionctl.manifest import load_file
from missionctl.runner import execute
from missionctl.server import local_opener, wait_ready

PY = sys.executable
FIELDS = ["input", "env", "test", "seed", "scenario", "state", "reason", "evidence_file", "evidence_line",
          "evidence_text", "baseline_state", "baseline_says", "returncode", "duration_s", "update_delay_s", "log"]


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def rss_mb(pid):
    try:
        for ln in open(f"/proc/{pid}/status"):
            if ln.startswith("VmRSS:"):
                return int(ln.split()[1]) / 1024.0
    except OSError:
        pass
    return 0.0


def row_from(input_id, rec, scenario="", delay=""):
    ev = rec.get("evidence") or {}
    b = rec.get("baseline") or {}
    dur = rec["t_exit"] - rec["t_start"] if rec.get("t_exit") and rec.get("t_start") else 0
    return {"input": input_id, "env": rec.get("env", ""), "test": rec.get("label", rec.get("test", "")),
            "seed": "" if rec.get("seed") is None else rec["seed"], "scenario": scenario, "state": rec["state"],
            "reason": portable(rec.get("reason", "")), "evidence_file": portable(ev.get("file", ev.get("source", "")) or ""),
            "evidence_line": ev.get("line") or "", "evidence_text": portable(ev.get("text", "") or ""),
            "baseline_state": b.get("state", ""), "baseline_says": portable(b.get("says", "")),
            "returncode": "" if rec.get("returncode") is None else rec["returncode"], "duration_s": f"{dur:.2f}",
            "update_delay_s": delay if delay == "" else f"{delay:.4f}", "log": portable(rec.get("log") or "")}


def board_runs(workdir):
    port = free_port()
    env = dict(os.environ)
    srv = subprocess.Popen([PY, "-m", "missionctl", "serve", "--port", str(port), "--workdir", str(workdir), "--jobs", "2"],
                           cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}/"
    if not wait_ready(url, 20):
        srv.kill()
        raise SystemExit("board server did not start")
    op = local_opener()
    events, finished = [], {}
    started = threading.Event()

    def listen():
        r = op.open(url + "api/events", timeout=600)
        started.set()
        while True:
            line = r.readline()
            if not line:
                return
            if line.startswith(b"data: "):
                ev = json.loads(line[6:])
                t = time.time()
                if ev["type"] == "run" and ev["run"]["state"] in ("passed", "failed", "timed_out", "error"):
                    finished.setdefault(ev["run"]["id"], (t, ev["run"]))
                events.append(ev["type"])
    threading.Thread(target=listen, daemon=True).start()
    started.wait(10)
    rss = []
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            rss.append(rss_mb(srv.pid))
            time.sleep(0.2)
    threading.Thread(target=sample, daemon=True).start()

    def post(path, body):
        req = urllib.request.Request(url + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with op.open(req, timeout=30) as r:
            return json.loads(r.read())
    t0 = time.time()
    a = post("api/run", {"all": True})
    b = post("api/run", {"items": [{"env": "skb", "test": t, "seeds": [5]} for t in ("smoke", "smoke_nightly", "smoke_eco17")],
                         "label": "seed5"})
    ids = a["runs"] + b["runs"]
    while len([i for i in ids if i in finished]) < len(ids) and time.time() - t0 < 900:
        time.sleep(0.2)
    wall = time.time() - t0
    stop.set()
    state = json.loads(op.open(url + "api/state", timeout=10).read())
    srv.send_signal(signal.SIGINT)
    try:
        srv.wait(10)
    except subprocess.TimeoutExpired:
        srv.kill()
    runs = {r["id"]: r for r in state["runs"]}
    rows, delays = [], []
    for rid in ids:
        rec = runs[rid]
        t_recv, ev_rec = finished[rid]
        delay = t_recv - ev_rec["t_exit"] if ev_rec.get("t_exit") else ""
        inp = f"{rec['env']}/{rec['label']}" + (f"@{rec['seed']}" if rec["seed"] is not None else "")
        rows.append(row_from(inp, rec, delay=delay))
        if delay != "":
            delays.append((inp, delay, rec["state"]))
    res = {"wall_s": wall, "rss_peak_mb": max(rss) if rss else 0.0, "rss_samples": len(rss), "runs": len(ids),
           "events_received": len(events)}
    return rows, delays, res


def scenarios(workdir):
    gpio, _ = load_file(ROOT / "manifests" / "gpio.json")
    skb, _ = load_file(ROOT / "manifests" / "skb.json")
    checks, _ = load_file(ROOT / "manifests" / "checks.json")
    rows = []
    # S1: a passing JUnit file from an earlier run is left where eco17's would be
    res_dir = ENVS / "env_radu_skb" / "results"
    stale = res_dir / "junit_smoke_eco17.xml"
    stale.write_text((res_dir / "junit_smoke.xml").read_text().replace('name="smoke"', 'name="smoke_eco17"'))
    old = time.time() - 3600
    os.utime(stale, (old, old))
    r = execute(skb, {"test": "smoke_eco17", "seed": 1, "plusargs": []}, workdir / "S1_stale_junit")
    stale.unlink()
    rows.append(row_from("S1 stale JUnit: skb/smoke_eco17@1", dict(r, env="skb", label="smoke_eco17", seed=1), "stale_junit"))
    # S2: jsonschema missing on this machine
    pp = str(ROOT / "tests" / "fixtures" / "nodeps") + os.pathsep + os.environ.get("PYTHONPATH", "")
    r = execute(checks, {"test": "tmr_export", "seed": None, "plusargs": []}, workdir / "S2_no_jsonschema",
                extra_env={"PYTHONPATH": pp})
    rows.append(row_from("S2 no jsonschema: checks/tmr_export", dict(r, env="checks", label="tmr_export", seed=None), "no_jsonschema"))
    # S3: Ctrl+C (SIGINT to the whole process group) after 2 s, from outside the board
    def ctrl_c(pid):
        threading.Timer(2.0, lambda: os.killpg(pid, signal.SIGINT)).start()
    r = execute(gpio, {"test": "irq_wait", "seed": 1, "plusargs": []}, workdir / "S3_ctrl_c", on_start=ctrl_c)
    rows.append(row_from("S3 Ctrl+C: gpio/irq_wait@1", dict(r, env="gpio", label="irq_wait", seed=1), "ctrl_c"))
    return rows


def main():
    workdir = LOGS / "board"
    if workdir.exists():
        import shutil
        shutil.rmtree(workdir)
    rows, delays, res = board_runs(workdir)
    rows += scenarios(workdir / "scenarios")
    with open(RESULTS / "truth_m2.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    with open(RESULTS / "update_delay.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["input", "final_state", "exit_to_client_s"])
        for inp, d, st in delays:
            w.writerow([inp, st, f"{d:.4f}"])
    with open(RESULTS / "board_resources.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["metric", "value"])
        for k, v in res.items():
            w.writerow([k, f"{v:.1f}" if isinstance(v, float) else v])
    for r in rows:
        print(f"{r['state']:9s} (runner alone: {r['baseline_state']:7s}) {r['input']}")
    print(f"max update delay {max(d for _, d, _ in delays):.4f} s over {len(delays)} runs; board RSS peak {res['rss_peak_mb']:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
