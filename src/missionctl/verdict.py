"""Verdict decision (Member B).

Six states: queued, running, passed, failed, timed_out, error.
`decide` turns what happened to one run into exactly one final state plus the
evidence for it (file + line + text). The order of the rules is the contract;
it is explained in DECISIONS.md (D-02) and in docs/INTERFACE.md:

  1. the command could not start                       -> error
  2. stopped by the user / ran past timeout_s          -> timed_out
  3. ended by SIGKILL/SIGTERM/SIGINT/SIGHUP            -> timed_out (killed, never passed)
     ended by any other signal (crash)                 -> error
  4. an error pattern in the output or JUnit text      -> error
  5. exit code neither in ok_exit_codes nor fail_exit_codes -> error
  6. JUnit expected: missing, stale, malformed, <error>, nothing ran -> error
  7. a required line is missing                        -> error
  8. JUnit failure, a fail pattern, or a fail exit code -> failed
  9. the pass pattern (or a passing JUnit file, or a job's ok exit) -> passed
 10. anything else (no verdict line at all)            -> error

There is no path from a hang, a kill, a crash or a missing verdict to "passed".

`baseline_decide` is the plain baseline: what a naive board would show if it
trusted each environment's own runner (exit code + the runner's summary line or
any JUnit file found, no timeout).
"""
from __future__ import annotations

import os
import re
import signal
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional, Tuple

STATES = ("queued", "running", "passed", "failed", "timed_out", "error")
FINAL = ("passed", "failed", "timed_out", "error")
KILL_SIGNALS = {signal.SIGKILL, signal.SIGTERM, signal.SIGINT, signal.SIGHUP}


class Outcome:
    """What happened to the process of one run."""

    def __init__(self, launch_error: Optional[str] = None, timed_out: bool = False, stopped: bool = False,
                 returncode: Optional[int] = None, timeout_s: float = 0.0):
        self.launch_error = launch_error
        self.timed_out = timed_out
        self.stopped = stopped
        self.returncode = returncode
        self.timeout_s = timeout_s


def _sig_name(n: int) -> str:
    try:
        return signal.Signals(n).name
    except ValueError:
        return f"signal {n}"


def find(rx: "re.Pattern[str]", text: str) -> Optional[Tuple[int, str]]:
    """First match of rx in text as (1-based line number, full line)."""
    m = rx.search(text)
    if not m:
        return None
    start = text.rfind("\n", 0, m.start()) + 1
    end = text.find("\n", m.start())
    line = text[start:] if end < 0 else text[start:end]
    return text.count("\n", 0, m.start()) + 1, line.rstrip("\r")


# ----------------------------------------------------------------------------
# JUnit
# ----------------------------------------------------------------------------
def snapshot(path: str) -> Optional[Tuple[int, int, int]]:
    """(mtime_ns, size, inode) of a file before the run, or None if absent."""
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size, st.st_ino)
    except OSError:
        return None


def read_junit(path: str, before: Optional[Tuple[int, int, int]], t_start: float,
               must_be_fresh: bool = True) -> Dict[str, Any]:
    """Read a JUnit XML file written by this run.

    Fresh means: the file did not exist before the run, or its mtime/size/inode
    changed during the run, and it is not older than the run start.
    """
    info: Dict[str, Any] = {"path": path, "status": "ok", "tests": 0, "failures": 0, "errors": 0,
                            "skipped": 0, "text": "", "detail": ""}
    now = snapshot(path)
    if now is None:
        info["status"] = "missing"
        return info
    if must_be_fresh:
        unchanged = before is not None and now == before
        too_old = now[0] / 1e9 < t_start - 2.0
        if unchanged or too_old:
            info["status"] = "stale"
            info["detail"] = "unchanged by this run" if unchanged else "older than the run start"
            return info
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as e:
        info["status"] = "malformed"
        info["detail"] = str(e)
        return info
    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    if root.tag not in ("testsuite", "testsuites"):
        info["status"] = "malformed"
        info["detail"] = f"root element <{root.tag}> is not <testsuite(s)>"
        return info
    texts: List[str] = []
    for s in suites:
        for tc in s.iter("testcase"):
            info["tests"] += 1
            for kind in ("failure", "error", "skipped"):
                for el in tc.findall(kind):
                    info["failures" if kind == "failure" else ("errors" if kind == "error" else "skipped")] += 1
                    msg = el.get("message") or (el.text or "").strip()
                    texts.append(f"JUNIT {kind.upper()} {tc.get('name')}: {msg}".rstrip())
            for tag in ("system-out", "system-err"):
                for el in tc.findall(tag):
                    if el.text:
                        texts.append(el.text.rstrip("\n"))
        for tag in ("system-out", "system-err"):
            for el in s.findall(tag):
                if el.text:
                    texts.append(el.text.rstrip("\n"))
    info["text"] = "\n".join(texts)
    return info


# ----------------------------------------------------------------------------
# decision
# ----------------------------------------------------------------------------
def _v(state: str, reason: str, source: str = "", line: int = 0, text: str = "") -> Dict[str, Any]:
    return {"state": state, "reason": reason, "evidence": {"source": source, "line": line, "text": text[:300]}}


def decide(spec: Dict[str, Any], kind: str, outcome: Outcome, output: str,
           junit: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Decide the final state of one run. spec is Manifest.verdict."""
    if outcome.launch_error:
        return _v("error", f"could not start: {outcome.launch_error}")
    if outcome.stopped:
        return _v("timed_out", "stopped from the board; the whole process group was killed")
    if outcome.timed_out:
        return _v("timed_out", f"still running after {outcome.timeout_s:g} s; the whole process group was killed")
    rc = outcome.returncode
    if rc is not None and rc < 0:
        if -rc in KILL_SIGNALS:
            return _v("timed_out", f"killed by {_sig_name(-rc)} from outside the board; counted as killed, never as passed")
        return _v("error", f"crashed with {_sig_name(-rc)}")

    jtext = junit["text"] if junit else ""
    sources = [("output", output), ("junit", jtext)]

    for rx in spec["error_patterns"]:
        for name, txt in sources:
            hit = find(rx, txt)
            if hit:
                return _v("error", f"error line /{rx.pattern}/", name, hit[0], hit[1])

    ok, fl = spec["ok_exit_codes"], spec["fail_exit_codes"]
    if rc not in ok and rc not in fl:
        return _v("error", f"exit code {rc} is not an expected exit code (ok {ok}, fail {fl})")

    if spec.get("junit"):
        if junit is None or junit["status"] == "missing":
            return _v("error", "this run wrote no JUnit file (nothing to read a verdict from)", "junit", 0, "(file not found)")
        if junit["status"] == "stale":
            return _v("error", f"JUnit file not written by this run ({junit['detail']}); an old verdict is not used",
                      "junit", 0, f"(stale file: {junit['detail']})")
        if junit["status"] == "malformed":
            return _v("error", f"JUnit file cannot be read: {junit['detail']}", "junit")
        if junit["errors"]:
            hit = find(re.compile(r"^JUNIT ERROR", re.M), jtext)
            return _v("error", "JUnit reports an <error> (the test did not complete)", "junit",
                      *(hit if hit else (0, "")))
        if junit["tests"] == 0 or junit["skipped"] >= junit["tests"]:
            return _v("error", "JUnit file reports no test that ran", "junit")

    for rx in spec["require_patterns"]:
        if not any(find(rx, txt) for _, txt in sources):
            return _v("error", f"expected line /{rx.pattern}/ is missing, so the check did not run to the end")

    if junit and junit.get("failures"):
        hit = find(re.compile(r"^JUNIT FAILURE", re.M), jtext)
        return _v("failed", "JUnit reports a failure", "junit", *(hit if hit else (0, "")))
    for rx in spec["fail_patterns"]:
        for name, txt in sources:
            hit = find(rx, txt)
            if hit:
                return _v("failed", f"fail line /{rx.pattern}/", name, hit[0], hit[1])
    if rc in fl:
        return _v("failed", f"exit code {rc} means failure for this environment")

    if spec["pass_pattern"] is not None:
        for name, txt in sources:
            hit = find(spec["pass_pattern"], txt)
            if hit:
                return _v("passed", f"pass line /{spec['pass_pattern'].pattern}/ and no fail or error line", name, hit[0], hit[1])
        return _v("error", f"no pass line /{spec['pass_pattern'].pattern}/ and no fail line: no verdict")
    if spec.get("junit"):
        return _v("passed", f"JUnit: {junit['tests']} test(s), no failure or error", "junit")
    if kind == "job":
        return _v("passed", f"job ended with exit code {rc} and no error line")
    return _v("error", "no verdict source matched")


def baseline_decide(rv: Dict[str, Any], outcome: Outcome, output: str, junit_any: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Plain baseline: trust the environment's own runner, as a naive board would.

    rv is Manifest.runner_verdict. The naive board has no timeout, so a run that
    had to be killed is recorded as 'hang' (the naive board would wait forever).
    """
    if outcome.launch_error:
        return {"state": "error", "says": f"cannot start: {outcome.launch_error}"}
    if outcome.timed_out or outcome.stopped:
        return {"state": "hang", "says": "(no output: the runner never returns)"}
    rc = outcome.returncode
    if rc != 0:
        return {"state": "error", "says": f"exit code {rc}"}
    if rv.get("junit"):
        if junit_any is None or junit_any["status"] == "missing":
            return {"state": "error", "says": "no JUnit file"}
        if junit_any["status"] == "malformed":
            return {"state": "error", "says": "unreadable JUnit file"}
        if junit_any["failures"] or junit_any["errors"]:
            return {"state": "failed", "says": f"JUnit failures={junit_any['failures']} errors={junit_any['errors']}"}
        return {"state": "passed", "says": f"JUnit tests={junit_any['tests']} failures=0"}
    for key, state in (("fail_pattern", "failed"), ("pass_pattern", "passed")):
        rx = rv.get(key)
        if rx is not None:
            hit = find(rx, output)
            if hit:
                return {"state": state, "says": hit[1]}
    if rv.get("pass_pattern") is None and rv.get("fail_pattern") is None:
        return {"state": "passed", "says": "exit code 0"}
    return {"state": "error", "says": "no summary line"}
