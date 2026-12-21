"""Paths and helpers shared by the run_all scripts."""
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
RESULTS = ROOT / os.environ.get("RESULTS_DIR", "results")
LOGS = ROOT / "logs"
PACK = ROOT / "data" / "pack"
ENVS = PACK / "envs"
RESULTS.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)


def run_capture(argv, cwd, timeout, env=None, kill_after=None, kill_signal=signal.SIGINT):
    """Run a command in its own process group; return (exit code or None, output, how it ended).

    kill_after: send kill_signal to the whole group after that many seconds
    (used to reproduce 'Ioana stops irq_wait with Ctrl+C').
    """
    p = subprocess.Popen(argv, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True, env=env)
    t0 = time.time()
    ended = "exited"
    out = b""
    try:
        if kill_after is not None:
            try:
                out, _ = p.communicate(timeout=kill_after)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, kill_signal)
                ended = f"stopped with {signal.Signals(kill_signal).name} after {kill_after:g} s"
        out2, _ = p.communicate(timeout=max(0.1, timeout - (time.time() - t0)))
        out += out2 or b""
    except subprocess.TimeoutExpired:
        ended = f"killed after {timeout:g} s (no exit)"
        os.killpg(p.pid, signal.SIGKILL)
        out2, _ = p.communicate()
        out += out2 or b""
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # nothing of the run may survive (vvp)
        except (ProcessLookupError, PermissionError):
            pass
    return (None if ended.startswith("killed") else p.returncode), out.decode("utf-8", "replace"), ended


def portable(text):
    return text.replace(str(ROOT) + "/", "")
