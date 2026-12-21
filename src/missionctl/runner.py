"""Run ONE test (or job) from its manifest (Member B).

- the command is built from the manifest template, never through a shell;
- it runs in its own process group (start_new_session) so that on timeout or
  stop the WHOLE group is killed: sim.py starts vvp as a child, and killing
  only sim.py leaves vvp running at 100 % CPU (see DECISIONS D-05);
- after a normal exit, anything the test left running in its group is killed;
- stdout+stderr go line by line to <run dir>/output.log (the page streams it)
  and every line is offered to the mc1 event parser.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .events import JobProgress
from .manifest import Manifest, child_env, expand_argv, fill
from .verdict import Outcome, baseline_decide, decide, read_junit, snapshot

LOG_CAP = 50 * 1024 * 1024  # bytes kept per run log


def group_members(pgid: int) -> List[int]:
    """PIDs of the LIVE processes of a process group (zombies do not count).

    Uses /proc on Linux; elsewhere falls back to kill(0) on the group.
    """
    proc = Path("/proc")
    if not proc.is_dir():
        try:
            os.killpg(pgid, 0)
            return [pgid]
        except (ProcessLookupError, PermissionError):
            return []
    out = []
    for d in proc.iterdir():
        if not d.name.isdigit():
            continue
        try:
            stat = (d / "stat").read_text()
        except OSError:
            continue
        rest = stat[stat.rfind(")") + 2:].split()
        if len(rest) > 2 and rest[0] != "Z" and int(rest[2]) == pgid:
            out.append(int(d.name))
    return out


def kill_group(pgid: int, leader: Optional[subprocess.Popen] = None, grace: float = 2.0) -> None:
    """SIGTERM the whole process group, then SIGKILL whatever is still alive."""
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    end = time.time() + grace
    while time.time() < end:
        if leader is not None:
            leader.poll()  # reap the leader so it does not linger as a zombie
        if not group_members(pgid):
            return
        time.sleep(0.02)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def group_alive(pgid: int) -> bool:
    return bool(group_members(pgid))


def _line_in_file(path: str, text: str) -> int:
    """Line number of `text` in the raw file (JUnit evidence points into the XML)."""
    probe = text.replace("JUNIT FAILURE ", "").replace("JUNIT ERROR ", "").split(":")[0].strip()[:60]
    if not probe or probe.startswith("("):
        return 0
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for no, ln in enumerate(fh, 1):
                if probe in ln or (text.startswith("JUNIT") and ("<failure" in ln or "<error" in ln)):
                    return no
    except OSError:
        pass
    return 0


def execute(m: Manifest, run: Dict[str, Any], run_dir: Path, python: str = sys.executable,
            stop: Optional[threading.Event] = None,
            on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
            on_start: Optional[Callable[[int], None]] = None,
            extra_env: Optional[Dict[str, str]] = None,
            command: Optional[str] = None, timeout_s: Optional[float] = None) -> Dict[str, Any]:
    """Run one test/job synchronously and return the finished record fields.

    run needs: test, seed (int or None), plusargs (list). The result has the
    final state, reason, evidence, baseline verdict, timestamps and paths.
    """
    run_dir = Path(run_dir).resolve()  # the runner's cwd is the env root, so paths must be absolute
    run_dir.mkdir(parents=True, exist_ok=True)
    env_out = run_dir / "env_out"
    env_out.mkdir(exist_ok=True)
    log_path = run_dir / "output.log"
    values = {"python": python, "root": str(m.root), "test": run["test"],
              "seed": "" if run.get("seed") is None else str(run["seed"]),
              "out": str(env_out), "plusargs": list(run.get("plusargs") or [])}
    tmo = float(timeout_s if timeout_s is not None else m.timeout_s)
    res: Dict[str, Any] = {"log": str(log_path), "env_out": str(env_out)}
    junit_path = None
    jspec = m.verdict.get("junit")
    if jspec:
        junit_path = str(m.root / fill(jspec["path"], {"test": run["test"], "seed": values["seed"]}))
    runner_junit = None
    if m.runner_verdict.get("junit"):
        runner_junit = str(m.root / fill(m.runner_verdict["junit"], {"test": run["test"], "seed": values["seed"]}))
    before = snapshot(junit_path) if junit_path else None
    progress = JobProgress()

    try:
        argv = expand_argv(command or m.run_command, values)
    except (KeyError, ValueError) as e:
        argv = []
        launch_error: Optional[str] = f"bad command template: {e}"
    else:
        launch_error = None
    res["argv"] = argv

    env = child_env(m, env_out)
    if extra_env:
        env.update(extra_env)

    t_start = time.time()
    res["t_start"] = t_start
    timed_out = stopped = False
    rc: Optional[int] = None
    proc = None
    if launch_error is None:
        try:
            proc = subprocess.Popen(argv, cwd=str(m.root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, start_new_session=True, env=env, bufsize=0)
        except OSError as e:
            launch_error = f"{type(e).__name__}: {e}"

    lines: List[str] = []
    written = [0]
    truncated = [False]

    def reader(p: subprocess.Popen, fh) -> None:
        assert p.stdout is not None
        for raw in iter(p.stdout.readline, b""):
            text = raw.decode("utf-8", "replace")
            if written[0] < LOG_CAP:
                fh.write(raw)
                fh.flush()
                written[0] += len(raw)
                lines.append(text)
            elif not truncated[0]:
                truncated[0] = True
                fh.write(b"\n[missionctl: log truncated at 50 MB]\n")
                fh.flush()
            if text.startswith("@mc"):
                progress.feed(text)
                if on_event:
                    on_event(progress.as_dict())

    with open(log_path, "wb") as fh:
        if proc is not None:
            if on_start:
                on_start(proc.pid)
            th = threading.Thread(target=reader, args=(proc, fh), daemon=True)
            th.start()
            deadline = t_start + tmo
            while True:
                try:
                    rc = proc.wait(timeout=0.05)
                    break
                except subprocess.TimeoutExpired:
                    pass
                if stop is not None and stop.is_set():
                    stopped = True
                elif time.time() > deadline:
                    timed_out = True
                if stopped or timed_out:
                    kill_group(proc.pid, proc)
                    rc = proc.wait()
                    break
            t_exit = time.time()
            leftover = group_alive(proc.pid)
            if leftover:
                kill_group(proc.pid, proc, grace=0.5)
            th.join(timeout=5.0)
            res["leftover_killed"] = leftover
        else:
            t_exit = time.time()
            fh.write(f"[missionctl: could not start: {launch_error}]\n".encode())
    res["t_exit"] = t_exit
    res["returncode"] = rc
    output = "".join(lines)

    junit = read_junit(junit_path, before, t_start, jspec.get("must_be_fresh", True)) if junit_path else None
    junit_copy = None
    if junit_path and os.path.exists(junit_path):  # keep this run's JUnit file as evidence (the next run overwrites it)
        junit_copy = str(run_dir / Path(junit_path).name)
        shutil.copy2(junit_path, junit_copy)
    junit_any = read_junit(runner_junit, None, 0.0, must_be_fresh=False) if runner_junit else None
    outcome = Outcome(launch_error=launch_error, timed_out=timed_out, stopped=stopped, returncode=rc, timeout_s=tmo)
    v = decide(m.verdict, m.kind, outcome, output, junit)
    if v["evidence"]["source"] == "output":
        v["evidence"]["file"] = str(log_path)
    elif v["evidence"]["source"] == "junit" and junit_path:
        v["evidence"]["file"] = junit_copy or junit_path
        v["evidence"]["line"] = _line_in_file(junit_copy or junit_path, v["evidence"]["text"])
    res.update(v)
    res["baseline"] = baseline_decide(m.runner_verdict, outcome, output, junit_any)
    res["junit"] = {k: junit[k] for k in ("path", "status", "tests", "failures", "errors", "skipped", "detail")} if junit else None
    res["progress"] = progress.as_dict() if (progress.events or progress.bad) else None
    res["truncated"] = truncated[0]
    res["t_done"] = time.time()
    return res
