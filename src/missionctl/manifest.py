"""Manifest format v1 and the manifest validator (Member A).

A verification environment joins the board through ONE manifest file (JSON).
The board never needs code changes for a new environment: everything it needs
(how to list tests, how to run one test with a seed, where the logs are and how
to read the verdict) is in the manifest.

Paths inside a manifest are relative; `root` is resolved against the folder
that holds the manifest file. Absolute paths are rejected so that a manifest
works on every machine.

Only the Python standard library is used (runs on Debian 11-13, Python >= 3.9).
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

MANIFEST_VERSION = 1
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
TEST_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
PLUSARG_RE = re.compile(r"^\+[A-Za-z_][A-Za-z0-9_]*(=[^\s'\"`$;|&<>]*)?$")
PLACEHOLDER_RE = re.compile(r"\{([A-Za-z_]*)\}")

# allowed placeholders per template
ALLOWED = {
    "run.command": {"python", "root", "test", "seed", "out", "plusargs"},
    "list.command": {"python", "root"},
    "build.command": {"python", "root", "out"},
    "verdict.junit.path": {"test", "seed"},
    "runner_verdict.junit": {"test", "seed"},
    "log.files": {"out", "test", "seed"},
    "env": {"root", "out"},
    "artifacts.path": set(),
}

TOP_KEYS = {
    "manifest_version", "name", "description", "kind", "root", "requires", "list", "build",
    "run", "seeds", "plusargs", "env", "log", "verdict", "runner_verdict", "events",
    "artifacts", "notes",
}
REQUIRED_TOP = ["manifest_version", "name", "kind", "root", "run", "verdict"]


class Issue:
    """One validator finding. level is ERROR or WARN; where is a JSON path."""

    def __init__(self, level: str, where: str, msg: str):
        self.level, self.where, self.msg = level, where, msg

    def __str__(self) -> str:
        return f"{self.level} {self.where}: {self.msg}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Issue({self.level!r}, {self.where!r}, {self.msg!r})"


class Manifest:
    """A validated manifest with resolved paths and defaults filled in."""

    def __init__(self, data: Dict[str, Any], path: Path):
        self.data = data
        self.path = path
        self.name: str = data["name"]
        self.kind: str = data["kind"]
        self.description: str = data.get("description", "")
        self.root: Path = (path.parent / data["root"]).resolve()
        self.requires: List[str] = list(data.get("requires", []))
        self.list_spec: Optional[Dict[str, Any]] = data.get("list")
        self.build: Optional[Dict[str, Any]] = data.get("build")
        run = data["run"]
        self.run_command: str = run["command"]
        self.timeout_s: float = float(run["timeout_s"])
        self.max_parallel: int = int(run.get("max_parallel", 1))
        seeds = data.get("seeds") or {}
        self.seeds_supported: bool = bool(seeds.get("supported", False))
        self.default_seeds: List[int] = list(seeds.get("default", [1] if self.seeds_supported else []))
        self.seeds_effective: bool = bool(seeds.get("effective", self.seeds_supported))
        self.plusargs: bool = bool(data.get("plusargs", False))
        self.env: Dict[str, str] = dict(data.get("env", {}))
        self.log_files: List[str] = list((data.get("log") or {}).get("files", []))
        v = data["verdict"]
        self.verdict = {
            "ok_exit_codes": list(v.get("ok_exit_codes", [0])),
            "fail_exit_codes": list(v.get("fail_exit_codes", [])),
            "error_patterns": [re.compile(p, re.M) for p in v.get("error_patterns", [])],
            "fail_patterns": [re.compile(p, re.M) for p in v.get("fail_patterns", [])],
            "require_patterns": [re.compile(p, re.M) for p in v.get("require_patterns", [])],
            "pass_pattern": re.compile(v["pass_pattern"], re.M) if v.get("pass_pattern") else None,
            "junit": v.get("junit"),
        }
        rv = data.get("runner_verdict") or {}
        self.runner_verdict = {
            "pass_pattern": re.compile(rv["pass_pattern"], re.M) if rv.get("pass_pattern") else None,
            "fail_pattern": re.compile(rv["fail_pattern"], re.M) if rv.get("fail_pattern") else None,
            "junit": rv.get("junit"),
        }
        self.events_format: Optional[str] = (data.get("events") or {}).get("format")
        self.artifacts: List[Dict[str, str]] = list(data.get("artifacts", []))
        self.notes: List[str] = list(data.get("notes", []))

    # ----- test listing -------------------------------------------------
    def list_tests(self, python: str = sys.executable, timeout: float = 30.0) -> List[str]:
        """Return the test names. Raises RuntimeError with a readable reason."""
        if self.kind == "job":
            return [self.name]
        assert self.list_spec is not None
        if "tests" in self.list_spec:
            return list(self.list_spec["tests"])
        argv = expand_argv(self.list_spec["command"], {"python": python, "root": str(self.root)})
        try:
            p = subprocess.run(argv, cwd=str(self.root), capture_output=True, text=True,
                               timeout=timeout, env=child_env(self, None))
        except FileNotFoundError as e:
            raise RuntimeError(f"list command cannot start: {e}") from e
        except subprocess.TimeoutExpired as e:
            raise RuntimeError(f"list command did not finish in {timeout:.0f} s") from e
        if p.returncode != 0:
            raise RuntimeError(f"list command exit code {p.returncode}: {(p.stderr or p.stdout).strip()[:200]}")
        names = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]
        bad = [n for n in names if not TEST_RE.match(n)]
        if bad:
            raise RuntimeError(f"list command printed invalid test names: {bad[:3]}")
        if not names:
            raise RuntimeError("list command printed no tests")
        if len(set(names)) != len(names):
            raise RuntimeError("list command printed duplicate test names")
        return names


# ----------------------------------------------------------------------------
# template helpers (shared with the runner)
# ----------------------------------------------------------------------------
def expand_argv(template: str, values: Dict[str, Any]) -> List[str]:
    """Split the template like a shell would, THEN substitute per token.

    Substituting after splitting means a value can never inject extra shell
    words. {plusargs} expands to zero or more separate tokens.
    """
    out: List[str] = []
    for tok in shlex.split(template):
        if tok == "{plusargs}":
            out.extend(values.get("plusargs", []) or [])
            continue
        out.append(fill(tok, values))
    return out


def fill(text: str, values: Dict[str, Any]) -> str:
    def rep(m: "re.Match[str]") -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"placeholder {{{key}}} has no value here")
        v = values[key]
        return " ".join(v) if isinstance(v, list) else str(v)
    return PLACEHOLDER_RE.sub(rep, text)


def child_env(m: Manifest, out: Optional[Path]) -> Dict[str, str]:
    env = dict(os.environ)
    env.setdefault("PYTHONUNBUFFERED", "1")
    for k, v in m.env.items():
        env[k] = fill(v, {"root": str(m.root), "out": str(out) if out else ""})
    return env


# ----------------------------------------------------------------------------
# validation
# ----------------------------------------------------------------------------
def _is_abs(p: str) -> bool:
    return p.startswith("/") or p.startswith("~") or bool(re.match(r"^[A-Za-z]:[\\/]", p)) or p.startswith("\\")


def _check_template(issues: List[Issue], where: str, text: Any, allowed: set) -> None:
    if not isinstance(text, str) or not text.strip():
        issues.append(Issue("ERROR", where, "must be a non-empty string"))
        return
    for key in PLACEHOLDER_RE.findall(text):
        if key not in allowed:
            issues.append(Issue("ERROR", where, f"unknown placeholder {{{key}}}; allowed: "
                                + ", ".join("{%s}" % a for a in sorted(allowed))))
    try:
        toks = shlex.split(text)
    except ValueError as e:
        issues.append(Issue("ERROR", where, f"cannot be split into words: {e}"))
        return
    for t in toks:
        if _is_abs(t):
            issues.append(Issue("ERROR", where, f"absolute path '{t}' is not portable; use a path relative to root"))
    if "{plusargs}" in text and "{plusargs}" not in toks:
        issues.append(Issue("ERROR", where, "{plusargs} must be a separate word"))


def _check_regex(issues: List[Issue], where: str, pat: Any) -> None:
    if not isinstance(pat, str) or not pat:
        issues.append(Issue("ERROR", where, "must be a non-empty regular expression string"))
        return
    try:
        rx = re.compile(pat, re.M)
    except re.error as e:
        issues.append(Issue("ERROR", where, f"invalid regex: {e}"))
        return
    if rx.match(""):
        issues.append(Issue("ERROR", where, "pattern matches the empty string, so it would match every log"))


def _int_list(issues: List[Issue], where: str, v: Any) -> List[int]:
    if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in v):
        issues.append(Issue("ERROR", where, "must be a list of integers"))
        return []
    return v


def _number(issues: List[Issue], where: str, v: Any, lo: float, hi: float) -> None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        issues.append(Issue("ERROR", where, "must be a number"))
    elif not (lo < v <= hi):
        issues.append(Issue("ERROR", where, f"must be > {lo:g} and <= {hi:g}"))


def validate_data(data: Any, manifest_path: Path, check_tools: bool = True) -> List[Issue]:
    """Validate parsed manifest data. Returns the list of issues (empty = valid)."""
    I: List[Issue] = []
    if not isinstance(data, dict):
        return [Issue("ERROR", "$", "manifest must be a JSON object")]
    for k in data:
        if k not in TOP_KEYS:
            close = [t for t in TOP_KEYS if _similar(k, t)]
            hint = f" (did you mean '{close[0]}'?)" if close else ""
            I.append(Issue("ERROR", k, f"unknown key{hint}"))
    for k in REQUIRED_TOP:
        if k not in data:
            I.append(Issue("ERROR", k, "required key missing"))
    if I and any(i.where in REQUIRED_TOP and "missing" in i.msg for i in I):
        return I

    if data["manifest_version"] != MANIFEST_VERSION:
        I.append(Issue("ERROR", "manifest_version", f"must be {MANIFEST_VERSION}"))
    if not isinstance(data["name"], str) or not NAME_RE.match(data["name"]):
        I.append(Issue("ERROR", "name", "must match ^[a-z][a-z0-9_]{1,31}$"))
    kind = data["kind"]
    if kind not in ("tests", "job"):
        I.append(Issue("ERROR", "kind", "must be 'tests' or 'job'"))
    if "description" in data and not isinstance(data["description"], str):
        I.append(Issue("ERROR", "description", "must be a string"))

    # root
    root = data["root"]
    if not isinstance(root, str) or not root:
        I.append(Issue("ERROR", "root", "must be a non-empty relative path"))
    elif _is_abs(root):
        I.append(Issue("ERROR", "root", "absolute path is not portable; give it relative to the manifest file"))
    elif not (manifest_path.parent / root).is_dir():
        I.append(Issue("ERROR", "root", f"folder not found: {root} (relative to {manifest_path.parent.name}/)"))

    # requires
    req = data.get("requires", [])
    if not isinstance(req, list) or not all(isinstance(x, str) and x for x in req):
        I.append(Issue("ERROR", "requires", "must be a list of program names"))
    elif check_tools:
        for t in req:
            if shutil.which(t) is None:
                I.append(Issue("WARN", "requires", f"'{t}' is not on PATH on this machine; its tests will end as error"))

    # list
    if kind == "tests":
        lst = data.get("list")
        if not isinstance(lst, dict):
            I.append(Issue("ERROR", "list", "required for kind 'tests': {\"command\": ...} or {\"tests\": [...]}"))
        else:
            extra = set(lst) - {"command", "tests"}
            if extra:
                I.append(Issue("ERROR", "list", f"unknown keys {sorted(extra)}"))
            if ("command" in lst) == ("tests" in lst):
                I.append(Issue("ERROR", "list", "give exactly one of 'command' or 'tests'"))
            if "command" in lst:
                _check_template(I, "list.command", lst["command"], ALLOWED["list.command"])
            if "tests" in lst:
                t = lst["tests"]
                if not isinstance(t, list) or not t:
                    I.append(Issue("ERROR", "list.tests", "must be a non-empty list"))
                else:
                    for i, n in enumerate(t):
                        if not isinstance(n, str) or not TEST_RE.match(n):
                            I.append(Issue("ERROR", f"list.tests[{i}]", "invalid test name"))
                    if len(set(map(str, t))) != len(t):
                        I.append(Issue("ERROR", "list.tests", "duplicate test names"))
    elif "list" in data:
        I.append(Issue("ERROR", "list", "a job has no test list"))

    # build
    b = data.get("build")
    if b is not None:
        if not isinstance(b, dict):
            I.append(Issue("ERROR", "build", "must be an object or null"))
        else:
            _check_template(I, "build.command", b.get("command"), ALLOWED["build.command"])
            _number(I, "build.timeout_s", b.get("timeout_s"), 0, 86400)

    # run
    run = data["run"]
    if not isinstance(run, dict):
        I.append(Issue("ERROR", "run", "must be an object"))
        run = {}
    extra = set(run) - {"command", "timeout_s", "max_parallel"}
    if extra:
        I.append(Issue("ERROR", "run", f"unknown keys {sorted(extra)}"))
    cmd = run.get("command")
    _check_template(I, "run.command", cmd, ALLOWED["run.command"])
    if "timeout_s" not in run:
        I.append(Issue("ERROR", "run.timeout_s", "required: a hung test must end as timed out"))
    else:
        _number(I, "run.timeout_s", run["timeout_s"], 0, 86400)
    if "max_parallel" in run and (not isinstance(run["max_parallel"], int) or isinstance(run["max_parallel"], bool)
                                  or not 1 <= run["max_parallel"] <= 64):
        I.append(Issue("ERROR", "run.max_parallel", "must be an integer 1..64"))
    cmd_s = cmd if isinstance(cmd, str) else ""
    if kind == "tests" and cmd_s and "{test}" not in cmd_s:
        I.append(Issue("ERROR", "run.command", "must contain {test}"))

    # seeds
    seeds = data.get("seeds")
    sup = False
    if seeds is not None:
        if not isinstance(seeds, dict) or not isinstance(seeds.get("supported"), bool):
            I.append(Issue("ERROR", "seeds", "must be {\"supported\": true|false, ...}"))
        else:
            extra = set(seeds) - {"supported", "default", "effective"}
            if extra:
                I.append(Issue("ERROR", "seeds", f"unknown keys {sorted(extra)}"))
            sup = seeds["supported"]
            if "default" in seeds:
                d = _int_list(I, "seeds.default", seeds["default"])
                if sup and not d:
                    I.append(Issue("ERROR", "seeds.default", "must not be empty when seeds are supported"))
                if not sup and d:
                    I.append(Issue("ERROR", "seeds.default", "seeds are not supported, so there can be no default seeds"))
            if "effective" in seeds and not isinstance(seeds["effective"], bool):
                I.append(Issue("ERROR", "seeds.effective", "must be true or false"))
    if cmd_s:
        if sup and "{seed}" not in cmd_s:
            I.append(Issue("ERROR", "run.command", "seeds.supported is true but the command has no {seed}"))
        if not sup and "{seed}" in cmd_s:
            I.append(Issue("ERROR", "run.command", "the command uses {seed} but seeds.supported is not true"))

    # plusargs
    pa = data.get("plusargs", False)
    if not isinstance(pa, bool):
        I.append(Issue("ERROR", "plusargs", "must be true or false"))
    elif cmd_s:
        if pa and "{plusargs}" not in cmd_s:
            I.append(Issue("ERROR", "run.command", "plusargs is true but the command has no {plusargs}"))
        if not pa and "{plusargs}" in cmd_s:
            I.append(Issue("ERROR", "run.command", "the command uses {plusargs} but plusargs is not true"))

    # env
    env = data.get("env", {})
    if not isinstance(env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items()):
        I.append(Issue("ERROR", "env", "must map names to strings"))
    else:
        for k, v in env.items():
            for key in PLACEHOLDER_RE.findall(v):
                if key not in ALLOWED["env"]:
                    I.append(Issue("ERROR", f"env.{k}", f"unknown placeholder {{{key}}}"))
            if _is_abs(v):
                I.append(Issue("ERROR", f"env.{k}", "absolute path is not portable"))

    # log
    log = data.get("log")
    if log is not None:
        files = log.get("files") if isinstance(log, dict) else None
        if not isinstance(files, list):
            I.append(Issue("ERROR", "log.files", "must be a list of relative paths"))
        else:
            for i, f in enumerate(files):
                if not isinstance(f, str) or _is_abs(f):
                    I.append(Issue("ERROR", f"log.files[{i}]", "must be a relative path"))
                else:
                    for key in PLACEHOLDER_RE.findall(f):
                        if key not in ALLOWED["log.files"]:
                            I.append(Issue("ERROR", f"log.files[{i}]", f"unknown placeholder {{{key}}}"))

    # verdict
    v = data["verdict"]
    if not isinstance(v, dict):
        I.append(Issue("ERROR", "verdict", "must be an object"))
        v = {}
    extra = set(v) - {"ok_exit_codes", "fail_exit_codes", "error_patterns", "fail_patterns",
                      "require_patterns", "pass_pattern", "junit"}
    if extra:
        I.append(Issue("ERROR", "verdict", f"unknown keys {sorted(extra)}"))
    ok = _int_list(I, "verdict.ok_exit_codes", v.get("ok_exit_codes", [0]))
    fl = _int_list(I, "verdict.fail_exit_codes", v.get("fail_exit_codes", []))
    if not ok and "ok_exit_codes" in v:
        I.append(Issue("ERROR", "verdict.ok_exit_codes", "must not be empty"))
    if set(ok) & set(fl):
        I.append(Issue("ERROR", "verdict.fail_exit_codes", f"overlaps ok_exit_codes: {sorted(set(ok) & set(fl))}"))
    for key in ("error_patterns", "fail_patterns", "require_patterns"):
        pats = v.get(key, [])
        if not isinstance(pats, list):
            I.append(Issue("ERROR", f"verdict.{key}", "must be a list of regular expressions"))
            continue
        for i, p in enumerate(pats):
            _check_regex(I, f"verdict.{key}[{i}]", p)
    if v.get("pass_pattern") is not None:
        _check_regex(I, "verdict.pass_pattern", v["pass_pattern"])
    j = v.get("junit")
    if j is not None:
        if not isinstance(j, dict) or not isinstance(j.get("path"), str):
            I.append(Issue("ERROR", "verdict.junit", "must be {\"path\": \"...\", \"must_be_fresh\": true}"))
        else:
            if _is_abs(j["path"]):
                I.append(Issue("ERROR", "verdict.junit.path", "absolute path is not portable"))
            for key in PLACEHOLDER_RE.findall(j["path"]):
                if key not in ALLOWED["verdict.junit.path"]:
                    I.append(Issue("ERROR", "verdict.junit.path", f"unknown placeholder {{{key}}}"))
            if kind == "tests" and "{test}" not in j["path"]:
                I.append(Issue("WARN", "verdict.junit.path", "has no {test}: all tests would share one JUnit file"))
            if "must_be_fresh" in j and not isinstance(j["must_be_fresh"], bool):
                I.append(Issue("ERROR", "verdict.junit.must_be_fresh", "must be true or false"))
            if j.get("must_be_fresh") is False:
                I.append(Issue("WARN", "verdict.junit.must_be_fresh", "false: a JUnit file left by an older run can be read as this run's verdict"))
    if kind == "tests" and not v.get("pass_pattern") and not v.get("junit") and not fl:
        I.append(Issue("ERROR", "verdict", "no way to decide PASS: give pass_pattern or junit"))

    # runner_verdict (optional; describes what the environment's own runner claims)
    rv = data.get("runner_verdict")
    if rv is not None:
        if not isinstance(rv, dict):
            I.append(Issue("ERROR", "runner_verdict", "must be an object"))
        else:
            extra = set(rv) - {"pass_pattern", "fail_pattern", "junit"}
            if extra:
                I.append(Issue("ERROR", "runner_verdict", f"unknown keys {sorted(extra)}"))
            for key in ("pass_pattern", "fail_pattern"):
                if rv.get(key) is not None:
                    _check_regex(I, f"runner_verdict.{key}", rv[key])
            if rv.get("junit") is not None and (not isinstance(rv["junit"], str) or _is_abs(rv["junit"])):
                I.append(Issue("ERROR", "runner_verdict.junit", "must be a relative path"))

    # events
    ev = data.get("events")
    if ev is not None:
        if not isinstance(ev, dict) or ev.get("format") != "mc1":
            I.append(Issue("ERROR", "events", "must be {\"format\": \"mc1\"}"))

    # artifacts
    arts = data.get("artifacts", [])
    if not isinstance(arts, list):
        I.append(Issue("ERROR", "artifacts", "must be a list"))
    else:
        for i, a in enumerate(arts):
            if not isinstance(a, dict) or not isinstance(a.get("label"), str) or not isinstance(a.get("path"), str):
                I.append(Issue("ERROR", f"artifacts[{i}]", "must be {\"label\": ..., \"path\": ...}"))
            elif _is_abs(a["path"]):
                I.append(Issue("ERROR", f"artifacts[{i}].path", "absolute path is not portable"))

    # command program exists?
    if cmd_s and isinstance(root, str) and not _is_abs(root):
        try:
            first = shlex.split(cmd_s)[0]
        except (ValueError, IndexError):
            first = ""
        if first and first != "{python}" and "{" not in first:
            rootp = manifest_path.parent / root
            if not (rootp / first).exists() and shutil.which(first) is None:
                I.append(Issue("WARN", "run.command", f"program '{first}' not found in root or on PATH"))
            if first in ("python", "python3"):
                I.append(Issue("WARN", "run.command", "use {python} instead of a fixed interpreter name (Debian has no 'python')"))
        if first == "{python}":
            try:
                script = shlex.split(cmd_s)[1]
            except (ValueError, IndexError):
                script = ""
            if script and "{" not in script and not script.startswith("-") and not (manifest_path.parent / root / script).exists():
                I.append(Issue("ERROR", "run.command", f"script '{script}' not found in root"))
    return I


def _similar(a: str, b: str) -> bool:
    if a == b:
        return False
    a, b = a.lower(), b.lower()
    if abs(len(a) - len(b)) > 2:
        return False
    # cheap edit-distance <= 2
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= 2


def load_file(path: Path, check_tools: bool = True) -> Tuple[Optional[Manifest], List[Issue]]:
    """Parse and validate one manifest file."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        return None, [Issue("ERROR", "$", f"cannot read file: {e}")]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return None, [Issue("ERROR", "$", f"not valid JSON: {e.msg} at line {e.lineno} column {e.colno}")]
    issues = validate_data(data, path, check_tools=check_tools)
    if any(i.level == "ERROR" for i in issues):
        return None, issues
    return Manifest(data, path), issues


def validate_paths(paths: List[Path], try_list: bool = True, check_tools: bool = True
                   ) -> Tuple[List[Manifest], List[Tuple[Path, List[Issue], Optional[List[str]]]]]:
    """Validate several manifests together (names must be unique).

    Returns (valid manifests, report rows). With try_list the list command of
    each valid manifest is run, so a broken listing is caught before a run.
    """
    good: List[Manifest] = []
    report = []
    seen: Dict[str, Path] = {}
    for p in paths:
        m, issues = load_file(p, check_tools=check_tools)
        tests: Optional[List[str]] = None
        if m is not None:
            if m.name in seen:
                issues.append(Issue("ERROR", "name", f"'{m.name}' is already used by {seen[m.name].name}"))
                m = None
            else:
                seen[m.name] = p
        if m is not None and try_list:
            try:
                tests = m.list_tests()
            except RuntimeError as e:
                issues.append(Issue("ERROR", "list", str(e)))
                m = None
        if m is not None:
            good.append(m)
        report.append((p, issues, tests))
    return good, report


def format_report(report, base: Optional[Path] = None) -> str:
    lines = []
    for p, issues, tests in report:
        shown = os.path.relpath(p, base) if base else str(p)
        errs = [i for i in issues if i.level == "ERROR"]
        warns = [i for i in issues if i.level == "WARN"]
        if errs:
            lines.append(f"{shown}: INVALID ({len(errs)} error(s), {len(warns)} warning(s))")
        else:
            n = f"{len(tests)} test(s): {', '.join(tests)}" if tests is not None else "not listed"
            lines.append(f"{shown}: VALID ({n}; {len(warns)} warning(s))")
        for i in errs + warns:
            lines.append(f"  {i}")
    return "\n".join(lines) + "\n"


def discover(paths: List[str]) -> List[Path]:
    """Expand files and folders into a sorted list of *.json manifest files."""
    out: List[Path] = []
    for s in paths:
        p = Path(s)
        if p.is_dir():
            out.extend(sorted(p.glob("*.json")))
        else:
            out.append(p)
    return out
