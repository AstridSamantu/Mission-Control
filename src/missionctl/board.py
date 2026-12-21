"""The board: test table, run queue, workers, history and live events (Member B).

All state lives in memory, guarded by one lock. Finished batches are appended
to <workdir>/history.jsonl, which gives the "last baseline" for trends.
Every state change is published to subscribers (the page via SSE).
"""
from __future__ import annotations

import json
import queue
import re
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .manifest import PLUSARG_RE, TEST_RE, Manifest, discover, format_report, validate_paths
from .runner import execute

VERSION = "1.0"
LABEL_RE = TEST_RE


class Broker:
    """Fan-out of events to any number of subscribers (one queue each)."""

    def __init__(self) -> None:
        self._subs: List["queue.Queue[Dict[str, Any]]"] = []
        self._lock = threading.Lock()
        self._seq = 0

    def subscribe(self) -> "queue.Queue[Dict[str, Any]]":
        q: "queue.Queue[Dict[str, Any]]" = queue.Queue(maxsize=5000)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q: "queue.Queue[Dict[str, Any]]") -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def publish(self, ev: Dict[str, Any]) -> None:
        with self._lock:
            self._seq += 1
            ev = dict(ev, seq=self._seq, t_sent=time.time())
            for q in list(self._subs):
                try:
                    q.put_nowait(ev)
                except queue.Full:  # a stuck client must not block the board
                    self._subs.remove(q)


class BoardError(ValueError):
    pass


class Board:
    def __init__(self, manifest_paths: List[str], workdir: Path, python: str = sys.executable,
                 workers: int = 2, extra_env: Optional[Dict[str, str]] = None):
        self.manifest_args = list(manifest_paths)
        self.workdir = Path(workdir).resolve()  # absolute: runners use other working folders
        self.workdir.mkdir(parents=True, exist_ok=True)
        (self.workdir / "runs").mkdir(exist_ok=True)
        self.python = python
        self.workers = max(1, int(workers))
        self.extra_env = extra_env or {}
        self.broker = Broker()
        self.lock = threading.RLock()
        self.cv = threading.Condition(self.lock)
        self.envs: Dict[str, Manifest] = {}
        self.tests: Dict[str, List[str]] = {}
        self.env_info: Dict[str, Dict[str, Any]] = {}
        self.validator_text = ""
        self.runs: Dict[str, Dict[str, Any]] = {}
        self.pending: List[str] = []
        self.running_env: Dict[str, int] = {}
        self.stops: Dict[str, threading.Event] = {}
        self.batches: Dict[str, Dict[str, Any]] = {}
        self.n_runs = 0
        self.n_batches = 0
        self.last_progress_pub: Dict[str, float] = {}
        self.custom_path = self.workdir / "custom_tests.json"
        self.history_path = self.workdir / "history.jsonl"
        self.custom: List[Dict[str, Any]] = self._load_json(self.custom_path, [])
        self.history: List[Dict[str, Any]] = self._load_history()
        self.reload()
        self._threads = [threading.Thread(target=self._worker, name=f"worker{i}", daemon=True)
                         for i in range(self.workers)]
        for t in self._threads:
            t.start()

    # ------------------------------------------------------------------ setup
    @staticmethod
    def _load_json(p: Path, default: Any) -> Any:
        try:
            return json.loads(p.read_text())
        except (OSError, ValueError):
            return default

    def _load_history(self) -> List[Dict[str, Any]]:
        out = []
        try:
            for ln in self.history_path.read_text().splitlines():
                if ln.strip():
                    out.append(json.loads(ln))
        except (OSError, ValueError):
            pass
        return out

    def reload(self) -> str:
        """(Re)read and validate every manifest. New manifest files are picked up."""
        paths = discover(self.manifest_args)
        good, report = validate_paths(paths)
        with self.lock:
            self.envs = {m.name: m for m in good}
            self.tests = {}
            self.env_info = {}
            for m in good:
                row = next(r for r in report if r[0] == m.path)
                self.tests[m.name] = row[2] or []
                self.env_info[m.name] = {
                    "tools": {t: shutil.which(t) is not None for t in m.requires},
                    "warnings": [str(i) for i in row[1] if i.level == "WARN"],
                }
            self.invalid = [{"path": str(p), "issues": [str(i) for i in iss]}
                            for p, iss, _ in report if any(i.level == "ERROR" for i in iss)]
            self.validator_text = format_report(report, base=Path.cwd())
        self.broker.publish({"type": "envs"})
        return self.validator_text

    # ------------------------------------------------------------------ custom tests
    def add_custom(self, env: str, name: str, base: str, seeds: List[int], plusargs: List[str]) -> Dict[str, Any]:
        with self.lock:
            m = self.envs.get(env)
            if m is None:
                raise BoardError(f"unknown environment '{env}'")
            if m.kind != "tests":
                raise BoardError(f"'{env}' is a job, not a test environment")
            if not isinstance(name, str) or not LABEL_RE.match(name):
                raise BoardError("test name: letters, digits, _ . - only (max 64)")
            if name in self.tests[env] or any(c["env"] == env and c["name"] == name for c in self.custom):
                raise BoardError(f"'{name}' already exists in {env}")
            if base not in self.tests[env]:
                raise BoardError(f"base test '{base}' is not listed by {env}")
            seeds = self._check_seeds(m, seeds)
            plusargs = self._check_plusargs(m, plusargs)
            c = {"env": env, "name": name, "base": base, "seeds": seeds, "plusargs": plusargs}
            self.custom.append(c)
            self.custom_path.write_text(json.dumps(self.custom, indent=1))
        self.broker.publish({"type": "envs"})
        return c

    def remove_custom(self, env: str, name: str) -> None:
        with self.lock:
            n = len(self.custom)
            self.custom = [c for c in self.custom if not (c["env"] == env and c["name"] == name)]
            if len(self.custom) == n:
                raise BoardError(f"no added test '{name}' in {env}")
            self.custom_path.write_text(json.dumps(self.custom, indent=1))
        self.broker.publish({"type": "envs"})

    @staticmethod
    def _check_seeds(m: Manifest, seeds: Any) -> List[int]:
        if seeds in (None, "", []):
            return []
        if isinstance(seeds, str):
            try:
                seeds = [int(s) for s in re.split(r"[,\s]+", seeds.strip()) if s]
            except ValueError:
                raise BoardError("seeds: give whole numbers, e.g. 1, 5, 42")
        if not isinstance(seeds, list) or not all(isinstance(s, int) and not isinstance(s, bool) for s in seeds):
            raise BoardError("seeds: give whole numbers")
        if not m.seeds_supported:
            raise BoardError(f"{m.name} does not take a seed (its manifest says seeds.supported = false)")
        if len(seeds) > 100 or any(s < 0 or s > 2**31 - 1 for s in seeds):
            raise BoardError("seeds: at most 100 seeds, each 0..2147483647")
        return seeds

    @staticmethod
    def _check_plusargs(m: Manifest, plusargs: Any) -> List[str]:
        if plusargs in (None, "", []):
            return []
        if isinstance(plusargs, str):
            plusargs = plusargs.split()
        if not isinstance(plusargs, list) or not all(isinstance(p, str) for p in plusargs):
            raise BoardError("plusargs: give them as +NAME=value separated by spaces")
        if not m.plusargs:
            raise BoardError(f"{m.name} cannot pass plusargs (its runner has no option for them; manifest plusargs = false)")
        for p in plusargs:
            if not PLUSARG_RE.match(p):
                raise BoardError(f"plusarg '{p}' is not of the form +NAME or +NAME=value")
        return plusargs

    # ------------------------------------------------------------------ submit / stop
    def all_items(self) -> List[Dict[str, Any]]:
        with self.lock:
            items = []
            for env, m in self.envs.items():
                for t in self.tests[env]:
                    items.append({"env": env, "test": t})
                for c in self.custom:
                    if c["env"] == env:
                        items.append({"env": env, "test": c["name"]})
            return items

    def submit(self, items: List[Dict[str, Any]], label: str = "selection") -> Dict[str, Any]:
        """Queue runs. Each item: env, test (listed or added name), optional seeds, plusargs."""
        if not items:
            raise BoardError("nothing to run")
        now = time.time()
        with self.lock:
            specs = []
            for it in items:
                env = it.get("env")
                m = self.envs.get(env)
                if m is None:
                    raise BoardError(f"unknown environment '{env}'")
                name = it.get("test") if m.kind == "tests" else m.name
                custom = next((c for c in self.custom if c["env"] == env and c["name"] == name), None)
                if m.kind == "tests" and name not in self.tests[env] and custom is None:
                    raise BoardError(f"'{name}' is not a test of {env}")
                base = custom["base"] if custom else name
                seeds = self._check_seeds(m, it.get("seeds")) if it.get("seeds") not in (None, "", []) else []
                if not seeds:
                    seeds = (custom["seeds"] if custom and custom["seeds"] else m.default_seeds) if m.seeds_supported else []
                plus = self._check_plusargs(m, it.get("plusargs")) if it.get("plusargs") else (custom["plusargs"] if custom else [])
                for s in (seeds or [None]):
                    specs.append((m, name, base, s, plus))
            self.n_batches += 1
            bid = f"b{self.n_batches:04d}"
            batch = {"id": bid, "label": label, "runs": [], "t_start": now, "t_end": None, "done": False}
            builds: Dict[str, str] = {}

            def new_rec(m: Manifest, kind: str, name: str, base: str, seed: Any, plus: List[str],
                        after: Optional[str]) -> str:
                self.n_runs += 1
                rid = f"r{self.n_runs:05d}"
                rec = {"id": rid, "batch": bid, "env": m.name, "kind": kind, "label": name, "test": base,
                       "seed": seed, "plusargs": plus, "state": "queued", "reason": "", "evidence": None,
                       "t_queued": now, "t_start": None, "t_exit": None, "t_done": None, "returncode": None,
                       "baseline": None, "progress": None, "rev": 1, "log": None, "after": after}
                self.runs[rid] = rec
                self.pending.append(rid)
                batch["runs"].append(rid)
                self._pub_run(rec)
                return rid

            for m, name, base, seed, plus in specs:
                if m.build and m.name not in builds:  # one build per environment per batch, before its tests
                    builds[m.name] = new_rec(m, "build", "build", "build", None, [], None)
                new_rec(m, m.kind, name, base, seed, plus, builds.get(m.name))
            self.batches[bid] = batch
            self.cv.notify_all()
            return {"batch": bid, "runs": list(batch["runs"])}

    def stop(self, run_id: Optional[str] = None, everything: bool = False) -> int:
        n = 0
        with self.lock:
            ids = list(self.runs) if everything else [run_id]
            for rid in ids:
                rec = self.runs.get(rid or "")
                if rec is None:
                    continue
                if rec["state"] == "queued" and rid in self.pending:
                    self.pending.remove(rid)
                    self._finish_locked(rec, {"state": "error", "reason": "cancelled before it started: it did not run",
                                              "evidence": None, "t_done": time.time()})
                    n += 1
                elif rec["state"] == "running" and rid in self.stops:
                    self.stops[rid].set()
                    n += 1
            self.cv.notify_all()
        return n

    # ------------------------------------------------------------------ worker
    def _pick(self) -> Optional[str]:
        for rid in list(self.pending):
            rec = self.runs[rid]
            dep = self.runs.get(rec.get("after") or "")
            if dep is not None:
                if dep["state"] in ("queued", "running"):
                    continue
                if dep["state"] != "passed":
                    self.pending.remove(rid)
                    self._finish_locked(rec, {"state": "error", "evidence": None, "t_done": time.time(),
                                              "reason": f"build {dep['id']} ended as {dep['state']}: the test did not run"})
                    continue
            m = self.envs.get(rec["env"])
            limit = m.max_parallel if m else 1
            if self.running_env.get(rec["env"], 0) < limit:
                return rid
        return None

    def _worker(self) -> None:
        while True:
            with self.cv:
                rid = self._pick()
                while rid is None:
                    self.cv.wait(timeout=1.0)
                    rid = self._pick()
                self.pending.remove(rid)
                rec = self.runs[rid]
                m = self.envs.get(rec["env"])
                self.running_env[rec["env"]] = self.running_env.get(rec["env"], 0) + 1
                stop = threading.Event()
                self.stops[rid] = stop
                rec["state"] = "running"
                rec["t_start"] = time.time()
                run_dir = self.workdir / "runs" / f"{rid}__{rec['env']}__{rec['label']}__{rec['seed'] if rec['seed'] is not None else '-'}"
                rec["log"] = str(run_dir / "output.log")
                self._pub_run(rec)
            try:
                if m is None:
                    res = {"state": "error", "reason": "environment was removed by a reload", "evidence": None}
                elif rec["kind"] == "build":
                    res = execute(m, rec, run_dir, python=self.python, stop=stop, extra_env=self.extra_env,
                                  command=m.build["command"], timeout_s=float(m.build["timeout_s"]))
                    if res["state"] != "timed_out":
                        ok = res.get("returncode") == 0
                        res.update(state="passed" if ok else "error", evidence=None,
                                   reason="build done" if ok else f"build failed (exit code {res.get('returncode')}); see its log")
                else:
                    res = execute(m, rec, run_dir, python=self.python, stop=stop,
                                  on_event=lambda p, r=rec: self._progress(r, p), extra_env=self.extra_env)
            except Exception as e:  # the board must survive any runner bug
                res = {"state": "error", "reason": f"board error: {type(e).__name__}: {e}", "evidence": None,
                       "t_done": time.time()}
            with self.cv:
                self.running_env[rec["env"]] -= 1
                self.stops.pop(rid, None)
                self._finish_locked(rec, res)
                self.cv.notify_all()

    def _progress(self, rec: Dict[str, Any], prog: Dict[str, Any]) -> None:
        now = time.time()
        if now - self.last_progress_pub.get(rec["id"], 0) < 0.1:  # at most 10 updates/s per run
            rec["progress"] = prog
            return
        self.last_progress_pub[rec["id"]] = now
        with self.lock:
            rec["progress"] = prog
        self.broker.publish({"type": "progress", "run": rec["id"], "progress": prog})

    def _finish_locked(self, rec: Dict[str, Any], res: Dict[str, Any]) -> None:
        for k in ("state", "reason", "evidence", "t_exit", "t_done", "returncode", "baseline", "progress", "junit",
                  "leftover_killed", "argv", "truncated", "t_start"):
            if k in res and (k != "t_start" or res[k]):
                rec[k] = res[k]
        rec["t_done"] = rec.get("t_done") or time.time()
        self._pub_run(rec)
        b = self.batches.get(rec["batch"])
        if b and not b["done"] and all(self.runs[r]["state"] in ("passed", "failed", "timed_out", "error") for r in b["runs"]):
            b["done"] = True
            b["t_end"] = time.time()
            entry = {"batch": b["id"], "label": b["label"], "t_start": b["t_start"], "t_end": b["t_end"],
                     "counts": self._counts([self.runs[r] for r in b["runs"]]),
                     "results": {self.key(self.runs[r]): self.runs[r]["state"] for r in b["runs"]}}
            self.history.append(entry)
            try:
                with open(self.history_path, "a") as fh:
                    fh.write(json.dumps(entry) + "\n")
            except OSError:
                pass
            self.broker.publish({"type": "batch", "batch": entry})

    def _pub_run(self, rec: Dict[str, Any]) -> None:
        rec["rev"] = rec.get("rev", 0) + 1
        self.broker.publish({"type": "run", "run": self.public(rec)})

    # ------------------------------------------------------------------ views
    @staticmethod
    def key(rec: Dict[str, Any]) -> str:
        return f"{rec['env']}/{rec['label']}@{rec['seed'] if rec['seed'] is not None else '-'}"

    @staticmethod
    def _counts(recs: List[Dict[str, Any]]) -> Dict[str, int]:
        c = {s: 0 for s in ("queued", "running", "passed", "failed", "timed_out", "error")}
        for r in recs:
            c[r["state"]] = c.get(r["state"], 0) + 1
        return c

    def public(self, rec: Dict[str, Any]) -> Dict[str, Any]:
        keys = ("id", "batch", "env", "kind", "label", "test", "seed", "plusargs", "state", "reason", "evidence",
                "t_queued", "t_start", "t_exit", "t_done", "returncode", "baseline", "progress", "rev", "junit",
                "leftover_killed")
        out = {k: rec.get(k) for k in keys}
        if out["evidence"] and out["evidence"].get("file"):
            out["evidence"] = dict(out["evidence"], file=self._rel(out["evidence"]["file"]))
        out["log"] = self._rel(rec["log"]) if rec.get("log") else None
        return out

    def _rel(self, p: str) -> str:
        try:
            return str(Path(p).resolve().relative_to(Path.cwd().resolve()))
        except ValueError:
            return p

    def baseline_for(self, exclude_batch: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """The last finished full regression ('all'), the reference for trends."""
        for h in reversed(self.history):
            if h["label"] == "all" and h["batch"] != exclude_batch:
                return h
        return None

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            envs = []
            for name, m in self.envs.items():
                envs.append({
                    "name": name, "kind": m.kind, "description": m.description, "manifest": self._rel(str(m.path)),
                    "root": self._rel(str(m.root)), "tests": list(self.tests.get(name, [])),
                    "custom": [c for c in self.custom if c["env"] == name],
                    "seeds_supported": m.seeds_supported, "seeds_effective": m.seeds_effective,
                    "default_seeds": m.default_seeds, "plusargs": m.plusargs, "timeout_s": m.timeout_s,
                    "max_parallel": m.max_parallel, "notes": m.notes,
                    "artifacts": [a["label"] for a in m.artifacts], **self.env_info.get(name, {}),
                })
            runs = [self.public(r) for r in list(self.runs.values())[-2000:]]
            current = None
            if self.batches:
                bid = max(self.batches)
                b = self.batches[bid]
                current = {"id": bid, "label": b["label"], "done": b["done"], "t_start": b["t_start"], "t_end": b["t_end"],
                           "counts": self._counts([self.runs[r] for r in b["runs"]])}
            base = self.baseline_for(exclude_batch=current["id"] if current else None)
            return {"version": VERSION, "t": time.time(), "envs": envs, "invalid": self.invalid, "runs": runs,
                    "current_batch": current, "baseline": base, "history": self.history[-20:],
                    "validator": self.validator_text, "workers": self.workers}

    def artifact(self, env: str, idx: int) -> Dict[str, Any]:
        m = self.envs.get(env)
        if m is None or not (0 <= idx < len(m.artifacts)):
            raise BoardError("no such artifact")
        a = m.artifacts[idx]
        p = (m.root / a["path"]).resolve()
        if m.root not in p.parents and p != m.root:
            raise BoardError("artifact path leaves the environment root")
        try:
            text = p.read_text(errors="replace")
        except OSError as e:
            return {"label": a["label"], "path": a["path"], "error": str(e), "rows": []}
        import csv
        rows = list(csv.reader(text.splitlines()))[:500]
        return {"label": a["label"], "path": a["path"], "rows": rows}

    def wait_batch(self, bid: str, poll: float = 0.2) -> Dict[str, Any]:
        while True:
            with self.lock:
                b = self.batches[bid]
                if b["done"]:
                    return b
            time.sleep(poll)
