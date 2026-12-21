# Interface note - how an environment joins Mission Control

An environment joins the board through **one JSON manifest file**, with no change to the board and no change to the environment's scripts. Drop the file in `manifests/` (or keep it in the environment's own repository with `"root": "."` and point the board at it), then press **Reload manifests** on the page or run `./mc validate`.

## Manifest v1

| Key | Required | Meaning |
| --- | --- | --- |
| `manifest_version` | yes | `1` |
| `name` | yes | short id, `^[a-z][a-z0-9_]{1,31}$`, unique |
| `kind` | yes | `tests` (a test list) or `job` (one non-test job) |
| `root` | yes | folder of the environment, relative to the manifest file; commands run there |
| `list` | tests | `{"command": "{python} sim.py --list"}` (one name per line) or `{"tests": ["a", "b"]}` |
| `run` | yes | `{"command": "...", "timeout_s": 15, "max_parallel": 2}`; a run longer than `timeout_s` is killed with its whole process group and shown as **timed out** |
| `build` | no | `{"command": "...", "timeout_s": 300}` run once per batch before the tests; if it fails, the tests show error "did not run" |
| `seeds` | no | `{"supported": true, "default": [1], "effective": true}`; `effective: false` = the seed is passed but changes nothing |
| `plusargs` | no | `true` if the command has `{plusargs}` |
| `env` | no | extra environment variables (may use `{root}`, `{out}`) |
| `log.files` | no | extra files shown with the run |
| `verdict` | yes | how the board decides (below) |
| `runner_verdict` | no | what the runner itself claims (`pass_pattern`, `fail_pattern` or `junit`); only used for the baseline comparison |
| `events` | no | `{"format": "mc1"}` if the job prints progress events |
| `artifacts` | no | `[{"label": "kill matrix", "path": "results/kill_matrix.csv"}]`, shown as a table |

Placeholders: `{python}` (the board's Python 3), `{root}`, `{test}`, `{seed}`, `{out}` (a fresh folder per run), `{plusargs}`. The command is split into words first and filled in after, never through a shell, so a test name cannot inject a command. No absolute paths.

## Verdict (`verdict` block) and the six states

`queued`, `running`, then exactly one of `passed`, `failed`, `timed_out`, `error`. Rules, first match wins:

1. the command cannot start -> error
2. stopped from the board, or still running after `timeout_s` -> timed out
3. ended by SIGKILL, SIGTERM, SIGINT or SIGHUP -> timed out; by any other signal -> error (crash)
4. a line matches one of `error_patterns` (output or JUnit text) -> error
5. exit code not in `ok_exit_codes` (default `[0]`) nor in `fail_exit_codes` -> error
6. `junit` given and the file is missing, **not written by this run** (`must_be_fresh`, default true), unreadable, has `<error>`, or reports no test that ran -> error
7. a line of `require_patterns` is missing (the check did not run to its end) -> error
8. JUnit `<failure>`, a line matching `fail_patterns`, or an exit code in `fail_exit_codes` -> failed
9. a line matches `pass_pattern` (or, without one: the JUnit file passed; or a job ended with an ok exit code) -> passed
10. anything else (no verdict line) -> error

Patterns are Python regular expressions, matched per line (`^` = start of a line). Every verdict carries its evidence: file, line number and the line itself.

## Progress events (`mc1`)

One line on standard output, flushed: `@mc <stage> <i>/<n> [<item>] [<key>=<number> ...]`, e.g. `@mc parse 3/12 tmr_datasheet.pdf#p3 chars=2311`. `stage` is `[a-z][a-z0-9_]{0,23}`, `0 <= i <= n`, `n >= 1`, `item` has no spaces and no `=`. Other lines are ordinary output. Emitter to copy: `jobs/mc_events.py`; `MC_EVENTS=0` switches it off.

## Inputs from neighbouring topics

- Topic 10 (regression runner): give its JUnit XML in `verdict.junit`; pytest's `--junitxml` works as is.
- Topic 9 (rerun list): `./mc run --rerun-list rerun.txt`, one `env/test` or `env/test@seed` per line, `#` comments.
- Topics 6 and 8 (kill matrices): list the CSV under `artifacts`; the page shows it as a table.

## HTTP API (local, 127.0.0.1)

`GET /api/state`, `GET /api/events` (Server-Sent Events: `run`, `progress`, `batch`, `envs`), `GET /api/log?run=ID&offset=N`, `GET /api/artifact?env=E&i=K`, `POST /api/run` (`{"all": true}` or `{"items": [{"env", "test", "seeds", "plusargs"}]}`), `POST /api/stop`, `POST /api/tests` (add a test: env, name, base, seeds, plusargs), `POST /api/tests/delete`, `POST /api/reload`.
