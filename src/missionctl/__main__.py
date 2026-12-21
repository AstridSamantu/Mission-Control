"""Command line: python3 -m missionctl {validate,list,run,serve} ...

  validate [MANIFEST|DIR ...] [--out FILE] [--no-list]
  list     [MANIFEST|DIR ...]
  run      [--manifests DIR] [--all | --env E [--test T ...]] [--seeds 1,5] [--rerun-list FILE]
           [--workdir DIR] [--csv FILE] [--jobs N]
  serve    [--manifests DIR] [--host 127.0.0.1] [--port 8765] [--workdir DIR] [--jobs N]
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

from .board import Board, BoardError
from .manifest import discover, format_report, validate_paths

DEFAULT_MANIFESTS = "manifests"


def cmd_validate(a: argparse.Namespace) -> int:
    paths = discover(a.paths or [DEFAULT_MANIFESTS])
    if not paths:
        print("no manifest files found", file=sys.stderr)
        return 2
    good, report = validate_paths(paths, try_list=not a.no_list)
    text = format_report(report, base=Path.cwd())
    sys.stdout.write(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
    return 0 if len(good) == len(paths) else 1


def cmd_list(a: argparse.Namespace) -> int:
    good, report = validate_paths(discover(a.paths or [DEFAULT_MANIFESTS]))
    for p, issues, tests in report:
        print(f"{p}: {' '.join(tests) if tests else '(invalid)'}")
    return 0 if len(good) == len(report) else 1


def parse_rerun_list(path: str):
    """Topic 9 rerun list: one 'env/test' or 'env/test@seed' per line, # comments."""
    items = []
    for ln in Path(path).read_text().splitlines():
        ln = ln.split("#", 1)[0].strip()
        if not ln:
            continue
        name, _, seed = ln.partition("@")
        env, _, test = name.partition("/")
        if not env or not test:
            raise BoardError(f"rerun list line '{ln}' is not env/test[@seed]")
        it = {"env": env, "test": test}
        if seed:
            it["seeds"] = [int(seed)]
        items.append(it)
    return items


CSV_FIELDS = ["env", "test", "seed", "state", "reason", "evidence_file", "evidence_line", "evidence_text",
              "baseline_state", "baseline_says", "returncode", "duration_s", "log", "run_id"]


def _portable(text: str) -> str:
    """Drop this machine's project path from text so result files are the same everywhere."""
    root = str(Path.cwd().resolve()) + "/"
    return (text or "").replace(root, "")


def write_csv(path: str, recs) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_FIELDS)
        w.writeheader()
        for r in recs:
            ev = r.get("evidence") or {}
            b = r.get("baseline") or {}
            dur = (r["t_exit"] - r["t_start"]) if r.get("t_exit") and r.get("t_start") else ""
            w.writerow({"env": r["env"], "test": r["label"], "seed": "" if r["seed"] is None else r["seed"],
                        "state": r["state"], "reason": _portable(r["reason"]),
                        "evidence_file": _portable(ev.get("file", ev.get("source", ""))),
                        "evidence_line": ev.get("line") or "", "evidence_text": _portable(ev.get("text", "")),
                        "baseline_state": b.get("state", ""), "baseline_says": _portable(b.get("says", "")),
                        "returncode": "" if r.get("returncode") is None else r["returncode"],
                        "duration_s": f"{dur:.2f}" if dur != "" else "", "log": r.get("log") or "", "run_id": r["id"]})


def cmd_run(a: argparse.Namespace) -> int:
    board = Board([a.manifests], Path(a.workdir), workers=a.jobs)
    if board.invalid:
        for inv in board.invalid:
            print(f"invalid manifest {inv['path']}: {inv['issues']}", file=sys.stderr)
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else None
    if a.rerun_list:
        items, label = parse_rerun_list(a.rerun_list), "rerun"
    elif a.all:
        items, label = board.all_items(), "all"
    elif a.env:
        tests = a.test or board.tests.get(a.env, [a.env])
        items, label = [{"env": a.env, "test": t} for t in tests], "selection"
    else:
        print("give --all, --env or --rerun-list", file=sys.stderr)
        return 2
    if seeds:
        for it in items:
            m = board.envs.get(it["env"])
            if m and m.seeds_supported:
                it["seeds"] = seeds
    q = board.broker.subscribe()
    b = board.submit(items, label=label)
    t0 = time.time()
    left = set(b["runs"])
    while left:
        ev = q.get()
        if ev["type"] == "run" and ev["run"]["id"] in left and ev["run"]["state"] in ("passed", "failed", "timed_out", "error"):
            r = ev["run"]
            left.discard(r["id"])
            seed = "" if r["seed"] is None else f"@{r['seed']}"
            print(f"[{time.time() - t0:6.1f}s] {r['state'].upper():9s} {r['env']}/{r['label']}{seed}  {r['reason']}", flush=True)
    recs = [board.public(board.runs[r]) for r in b["runs"]]
    if a.csv:
        write_csv(a.csv, recs)
    counts = {}
    for r in recs:
        counts[r["state"]] = counts.get(r["state"], 0) + 1
    print("summary:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    from .server import Server
    board = Board([a.manifests], Path(a.workdir), workers=a.jobs)
    srv = Server(board, host=a.host, port=a.port)
    print(f"Mission Control on {srv.url}  (manifests: {a.manifests}, workdir: {a.workdir}); Ctrl+C to stop", flush=True)
    if board.invalid:
        print(f"  {len(board.invalid)} manifest(s) invalid; see the Validator panel", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        board.stop(everything=True)
        time.sleep(0.5)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="missionctl", description="Mission Control: one board for many verification environments")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate", help="validate manifests")
    v.add_argument("paths", nargs="*")
    v.add_argument("--out")
    v.add_argument("--no-list", action="store_true", help="do not run the list commands")
    v.set_defaults(fn=cmd_validate)
    li = sub.add_parser("list", help="list tests of each environment")
    li.add_argument("paths", nargs="*")
    li.set_defaults(fn=cmd_list)
    for name, fn in (("run", cmd_run), ("serve", cmd_serve)):
        p = sub.add_parser(name)
        p.add_argument("--manifests", default=DEFAULT_MANIFESTS)
        p.add_argument("--workdir", default="var/board")
        p.add_argument("--jobs", type=int, default=2, help="tests running at the same time (default 2)")
        p.set_defaults(fn=fn)
    r = sub.choices["run"]
    r.add_argument("--all", action="store_true")
    r.add_argument("--env")
    r.add_argument("--test", action="append")
    r.add_argument("--seeds")
    r.add_argument("--rerun-list")
    r.add_argument("--csv")
    s = sub.choices["serve"]
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except BoardError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
