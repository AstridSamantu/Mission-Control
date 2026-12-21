#!/usr/bin/env python3
"""The hand check (M1 point 'results/truth_m1.csv'), made repeatable.

Each input is run with the ENVIRONMENT'S OWN COMMAND (not through the board),
exactly as notes/cum_rulam.md describes; the log goes to logs/hand/<input>.log.
For the true verdict a person also looks beyond the runner (the JUnit file, a
Verilator lint of the RTL, the validator run directly); those looks are added
to the same log, so the evidence is in one file.

The true verdict and the evidence pattern of every input come from
data/hand/truth_hand.csv (decided by reading these logs and the sources; see
DECISIONS.md). This script re-runs everything and checks that each evidence
pattern is still in the fresh log, then writes results/truth_m1.csv.
Exit code 1 if any evidence is no longer found.
"""
import csv
import os
import re
import shutil
import sys
import time

from common import ENVS, LOGS, RESULTS, ROOT, portable, run_capture

PY = sys.executable
HAND = LOGS / "hand"
NODEPS = ROOT / "tests" / "fixtures" / "nodeps"


def slug(s):
    return re.sub(r"[^A-Za-z0-9_.@-]+", "_", s).strip("_")


def command(env, test, seed):
    if env == "gpio":
        return [PY, "sim.py", "--test", test, "--seed", seed or "1", "--out", str(HAND / "out" / slug(f"{test}@{seed}"))], ENVS / "env_ioana_gpio", 15
    if env == "skb":
        return [PY, "regress.py", "-t", test, "-s", seed or "1"], ENVS / "env_radu_skb", 180
    return [PY, "verifica.py", test], ENVS / "env_andrei_checks", 60


def junit_section(test):
    p = ENVS / "env_radu_skb" / "results" / f"junit_{test}.xml"
    if not p.exists():
        return f"---- by hand: results/junit_{test}.xml: NOT FOUND ----\n"
    age = time.time() - p.stat().st_mtime
    return f"---- by hand: results/junit_{test}.xml (modified {age:.0f} s ago) ----\n{p.read_text()}"


def lint_section(test):
    rtl = {"smoke": "skb_stream.sv", "smoke_nightly": "skb_stream_nightly.sv", "smoke_eco17": "skb_stream_eco17.sv"}[test]
    argv = ["verilator", "--lint-only", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style", "--top-module", "tb_skb_smoke",
            f"rtl/{rtl}", "tb/tb_skb_smoke.sv"]
    rc, out, _ = run_capture(argv, ENVS / "env_radu_skb", 120)
    return f"---- by hand: verilator --lint-only rtl/{rtl} (exit {rc}) ----\n{out or '(no messages)'}\n"


def main():
    if HAND.exists():
        shutil.rmtree(HAND)
    HAND.mkdir(parents=True)
    rows = list(csv.DictReader(open(ROOT / "data" / "hand" / "truth_hand.csv")))
    out_rows, missing = [], 0
    base_env = dict(os.environ)
    for r in rows:
        env, test, seed, scen = r["env"], r["test"], r["seed"], r["scenario"]
        argv, cwd, tmo = command(env, test, seed)
        run_env, kill_after, pre = dict(base_env), None, ""
        if scen == "stale_junit":
            src = ENVS / "env_radu_skb" / "results" / "junit_smoke.xml"
            dst = ENVS / "env_radu_skb" / "results" / "junit_smoke_eco17.xml"
            dst.write_text(src.read_text().replace('name="smoke"', 'name="smoke_eco17"'))
            old = time.time() - 3600
            os.utime(dst, (old, old))
            pre = "# scenario: a passing junit_smoke_eco17.xml from an earlier run is left in results/ (1 h old)\n"
        if scen == "no_jsonschema":
            run_env["PYTHONPATH"] = str(NODEPS) + os.pathsep + run_env.get("PYTHONPATH", "")
            pre = "# scenario: jsonschema is not installed (tests/fixtures/nodeps shadows it)\n"
        if scen == "ctrl_c":
            kill_after = 2.0
            pre = "# scenario: stopped with Ctrl+C (SIGINT to the process group) after 2 s, as in notes/cum_rulam.md\n"
        t0 = time.time()
        rc, out, ended = run_capture(argv, cwd, tmo, env=run_env, kill_after=kill_after)
        dur = time.time() - t0
        body = portable(out)
        last = [ln for ln in body.splitlines() if ln.strip()]
        runner_msg = last[-1] if last else "(no output)"
        extra = ""
        if env == "skb":
            extra += junit_section(test) + lint_section(test)
            jf = ENVS / "env_radu_skb" / "results" / f"junit_{test}.xml"
            runner_msg += " | JUnit: " + (re.search(r'failures="\d+"', jf.read_text()).group(0) if jf.exists() else "none")
        if scen == "no_jsonschema":
            vr, vout, _ = run_capture([PY, "common/validate.py", "date/tmr_export.reg.jsonl", "--inputs", "date"],
                                      ENVS / "env_andrei_checks", 60, env=run_env)
            extra += f"---- by hand: python3 common/validate.py run directly (exit {vr}) ----\n{portable(vout)}"
        if scen == "stale_junit":
            (ENVS / "env_radu_skb" / "results" / "junit_smoke_eco17.xml").unlink(missing_ok=True)
        shown = " ".join("python3" if a == PY else portable(a) for a in argv)
        header = (f"# input: {r['input']}\n{pre}# command: {shown}\n# cwd: {portable(str(cwd))}\n"
                  f"# ended: {ended}\n# exit code: {rc}\n# duration: {dur:.2f} s\n---- runner output ----\n")
        log = HAND / f"{slug(r['input'])}.log"
        text = header + body + ("" if body.endswith("\n") or not body else "\n") + extra
        log.write_text(text)
        m = re.search(r["evidence_pattern"], text, re.M)
        if m:
            line_no = text.count("\n", 0, m.start()) + 1
            line = text.splitlines()[line_no - 1].strip()
            evidence = f"{portable(str(log))}:{line_no}: {line[:160]}"
        else:
            evidence = f"EVIDENCE NOT FOUND: /{r['evidence_pattern']}/ in {portable(str(log))}"
            missing += 1
        out_rows.append({"input": r["input"], "command": shown,
                         "runner_exit_code": "" if rc is None else rc, "runner_ended": ended,
                         "runner_message": runner_msg[:200], "true_verdict": r["true_verdict"], "evidence": evidence,
                         "root_cause": r["root_cause"], "why": r["why"]})
        print(f"{r['true_verdict']:9s} {r['input']:40s} exit={rc} runner says: {runner_msg[:70]}", flush=True)
    with open(RESULTS / "truth_m1.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)
    print(f"wrote {portable(str(RESULTS / 'truth_m1.csv'))}: {len(out_rows)} inputs, {missing} evidence not found")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
