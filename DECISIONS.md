
# Decision Log - T11 Mission Control

**Team:** Mission Control

**Members:**
- Anamaria Lazarescu - Member A
- Samantu Astrid Noemi - Member B
- Member C responsibilities - shared by both team members

**Repository:** https://github.com/AstridSamantu/Mission-Control

Each row documents a technical question, conflict or assumption, the evidence examined, the selected solution and the reason alternative approaches were rejected.

Evidence is provided through source file references or reproducible commands and their corresponding results.

The original hand-over pack is maintained under `data/pack/`. Its integrity is verified by `tests/test_envs_untouched.py`.

The technical decisions were documented with AI assistance from Claude (Anthropic). Supporting verification results are available under `results/` and `logs/`.

The responsibility column identifies the team member or members responsible for the corresponding technical area.

| ID | Question / conflict | Sources checked | Verification command and evidence | Decision | Reason for rejecting alternatives | Confidence | Responsible member(s) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D-01 | Where do manifests live and in which format? | data/pack/README.md:13; ProjectTopicsAutomation.pdf p.14; M2 PDF p.1 | `./mc validate manifests` -> results/validator_m2.txt | One JSON file per environment in `manifests/`, with paths relative to the manifest (`root`), parsed using the Python standard library. The format is documented in docs/INTERFACE.md. | YAML requires PyYAML; TOML requires tomllib, unavailable in Python 3.9. Modifying the original environment scripts is prohibited. | High | Anamaria Lazarescu |
| D-02 | In which order are the six states decided? | src/missionctl/verdict.py:140; sim.py:24; regress.py:17; verifica.py:13 | `python3 scripts/run_tests.py` -> results/tests_m2.csv | Fixed priority: cannot start -> error; stopped or timeout -> timed out; external termination -> timed out; crash signal -> error; error pattern -> error; unexpected exit code -> error; invalid, missing or stale JUnit -> error; required line missing -> error; fail pattern or JUnit failure -> failed; valid pass evidence -> passed; otherwise -> error. | Trusting exit codes alone produces incorrect results. A missing failure message is not sufficient evidence that a test passed. | High | Samantu Astrid Noemi |
| D-03 | Can the board trust sim.py's TEST PASS message? | data/pack/envs/env_ioana_gpio/sim.py:24; notes/cum_rulam.md:3; manifests/gpio.json:12-17 | `python3 scripts/hand_check.py` -> results/truth_m1.csv, logs/hand/gpio_quick_rc2@1.log | Interpret testbench output directly. Failure patterns take priority over a standalone TEST PASSED line. Compilation errors and Python tracebacks are classified as errors. | quick_rc2 reports TEST PASSED even though the same log contains a failed register check. | High | Anamaria Lazarescu and Samantu Astrid Noemi |
| D-04 | What is the true verdict of quick_rc2? | tb/tb_gpio_quick.sv:110, :52; rtl/gpio_lite_rc2.sv:102; notes/cum_rulam.md:4 | `python3 scripts/hand_check.py` -> logs/hand/gpio_quick_rc2@1.log, line 8 | Failed. The test completed but detected an incorrect DEBOUNCE reset value. | Passed would ignore a failed check. Error would incorrectly suggest that the test could not execute. | High | Samantu Astrid Noemi |
| D-05 | How should a hanging irq_wait test be terminated? | tb/tb_irq_wait.sv:3; sim.py:21; notes/cum_rulam.md:5; src/missionctl/runner.py:55, :145 | `./mc run --env gpio --test irq_wait`; `python3 scripts/board_eval.py` -> results/truth_m2.csv; tests/test_faults_backend.py::test_hung_child_is_killed_with_its_parent | Configure a 15-second timeout. Execute each test in its own process group and terminate the entire group using SIGTERM followed by SIGKILL when necessary. Report timed out. | Terminating only the parent process leaves the simulator running. Without a timeout, the board may wait indefinitely. | High | Samantu Astrid Noemi |
| D-06 | Should gpio_export be classified as failed or error? | data/pack/envs/env_andrei_checks/verifica.py:7, :10; notes/cum_rulam.md:9 | `python3 scripts/hand_check.py` -> logs/hand/checks_gpio_export.log | Error. The required input file is missing and no validation was performed. | Failed would imply that an existing register file was checked and found incorrect. | High | Samantu Astrid Noemi |
| D-07 | Can an existing SKB JUnit report be trusted? | data/pack/envs/env_radu_skb/regress.py:12-17; rtl/skb_stream_eco17.sv:25; src/missionctl/verdict.py:81-99 | `python3 scripts/board_eval.py` -> results/truth_m2.csv, scenario S1 stale JUnit | Accept a JUnit report only if it was created or modified by the current execution and is not older than the run start. | A stale JUnit report could incorrectly classify a design that does not compile as passed. | High | Samantu Astrid Noemi |
| D-08 | Does `rezultat: ESUAT` always indicate an incorrect register file? | verifica.py:12-13; common/validate.py:14, :69; manifests/checks.json:15-17 | `python3 scripts/board_eval.py` -> results/truth_m2.csv, scenario S2 no jsonschema; logs/hand/S2_no_jsonschema_checks_tmr_export.log | Require the validator's own summary: `N records, M invalid`. Missing summary lines or zero processed records are errors. A pass requires at least one valid processed record and zero invalid records. | A missing dependency or crashed validator does not prove that the register file is incorrect. Zero processed records must not count as a successful validation. | High | Anamaria Lazarescu and Samantu Astrid Noemi |
| D-09 | Do seeds affect every environment? | tb/tb_skb_smoke.sv:15; GPIO testbench source files; sim.py:21 | `python3 scripts/board_eval.py` -> results/truth_m2.csv, SKB seeds 1 and 5 | GPIO uses `seeds.effective = false` and runs with seed 1 only. SKB supports different seeds and is evaluated using seeds 1 and 5. | Repeating GPIO tests with different ineffective seeds would incorrectly suggest increased verification coverage. | High | Anamaria Lazarescu |
| D-10 | How can SKB tests be listed when regress.py has no list option? | data/pack/envs/env_radu_skb/regress.py:6-7; data/pack/README.md:13 | `./mc list`; results/validator_m2.txt | Use a static test list in manifests/skb.json through `list.tests`, based on the original regression script. | Parsing the runner's source dynamically would be fragile. Adding a list option would require modifying the supplied script. | Medium | Anamaria Lazarescu |
| D-11 | Should smoke_eco17 be classified as failed or error? | rtl/skb_stream_eco17.sv:25; notes/cum_rulam.md:7 | `python3 scripts/hand_check.py` -> logs/hand/skb_smoke_eco17@1.log | Error. The design contains a syntax error, compilation fails and no simulation or JUnit report is produced. | Failed would imply that the design executed and an incorrect behaviour was detected. The simulation never ran. | High | Samantu Astrid Noemi |
| D-12 | How should external termination and crashes be classified? | ProjectTopicsAutomation.pdf p.15; notes/cum_rulam.md:5; src/missionctl/verdict.py:36 | `python3 scripts/board_eval.py` -> results/truth_m2.csv, scenario S3 Ctrl+C; results/tests_m2.csv | SIGKILL, SIGTERM, SIGINT and SIGHUP are classified as timed out. Crash signals, including SIGSEGV and SIGABRT, are classified as errors. | External termination of a hanging test must never become passed. A crash is different from a timeout and must remain distinguishable. | Medium | Samantu Astrid Noemi |
| D-13 | Which web architecture should be used? | ProjectTopicsAutomation.pdf p.15; M2 PDF p.1 | `python3 scripts/board_eval.py` -> results/update_delay.csv, results/board_resources.csv | Use Python standard library `http.server`, Server-Sent Events and plain JavaScript. Poll `/api/state` every second if the SSE connection is interrupted. | Additional web frameworks would introduce more dependencies. WebSockets are unnecessary for one-way status updates. | High | Anamaria Lazarescu and Samantu Astrid Noemi |
| D-14 | How should non-test job progress be reported? | src/missionctl/events.py:1-25; jobs/mc_events.py | `python3 scripts/measure_events.py` -> results/event_overhead.csv | Define the lightweight mc1 format: `@mc <stage> <i>/<n> [item] [k=v ...]`, emitted through standard output. | JSON lines require more bytes and escaping. Separate sockets or progress files introduce additional setup and integration complexity. | Medium | Anamaria Lazarescu and Samantu Astrid Noemi |
| D-15 | Which DEBOUNCE reset value is correct when comments and RTL disagree? | rtl/gpio_lite.sv:9, :102; rtl/gpio_lite_rc2.sv:102; tb/tb_gpio_lite.sv:52 | `python3 scripts/hand_check.py` -> logs/hand/gpio_regs_main@1.log, logs/hand/gpio_regs_rc2@1.log | Report the verified test outcomes: regs_main passed and regs_rc2 failed. The correct specification value remains an open question for the GPIO owners. | Mission Control must report evidence rather than independently modify the specification or testbench. | Medium | Samantu Astrid Noemi |
| D-16 | How can manually established true verdicts remain reproducible? | M2 PDF p.5; data/hand/truth_hand.csv | `python3 scripts/hand_check.py` -> results/truth_m1.csv, logs/hand/*.log | Run the original environment commands independently from the board. Collect execution evidence and compare it with the ground-truth verdict table. The script fails if required evidence is no longer present. | A manually written table without reproducible evidence can become inconsistent with the project implementation. | High | Samantu Astrid Noemi |
| D-17 | What should be used as the evaluation baseline? | ProjectTopicsAutomation.pdf p.14; src/missionctl/verdict.py:211 | `python3 scripts/eval_m2.py` -> results/eval_m2.csv, runner_baseline | Use a board that trusts the original runner's exit code, summary line or existing JUnit report, without timeout protection. | An always-pass baseline would provide an unrealistic and unfair comparison. The selected baseline represents a straightforward implementation of the original integration contract. | High | Samantu Astrid Noemi |
| D-18 | How should Python compatibility and offline dependencies be handled? | Debian Python versions; common/validate.py:15; M2 PDF p.1; requirements.txt | `python3 scripts/install_deps.py` -> .deps/; test suite executed on Python 3.9.25, 3.11.15 and 3.13 | The board uses only the Python standard library and supports Python 3.9 or newer. Validator dependencies are distributed as pinned offline wheels for CPython 3.9-3.14 on x86_64 and aarch64. | Older system jsonschema versions may not provide referencing. Installing packages from the internet violates offline execution requirements, and shipping a virtual environment is not appropriate. | High | Anamaria Lazarescu and Samantu Astrid Noemi |
| D-19 | What should happen when a required simulator is missing or outdated? | regress.py:10; scripts/preflight.py | `./run_all.sh`; `./run_all.sh --allow-missing`; results/tool_versions.txt; logs/preflight.txt | Stop the full evaluation before modifying results/ and report the required tools. The optional allow-missing mode writes to results_partial/, where affected tests correctly receive error verdicts. | Overwriting the verified results with errors caused by an incomplete execution environment would invalidate the documented evaluation. | High | Samantu Astrid Noemi |

## Responsibility summary

The responsibilities follow the project task split:

- Anamaria Lazarescu: manifest architecture, environment integration and manifest validation.
- Samantu Astrid Noemi: backend architecture, process management, timeout handling, verdict interpretation and evaluation.
- Both team members: dashboard architecture, progress-event monitoring, integration, dependency management, testing and documentation.

Further details are provided in `docs/CONTRIBUTION.md`.

## Verification and reproducibility

The main technical decisions can be verified using:

    ./mc validate manifests
    ./mc list
    ./run_all.sh

Supporting results are maintained in `results/` and `logs/`.

AI-use documentation is maintained in `ai-log/`.
