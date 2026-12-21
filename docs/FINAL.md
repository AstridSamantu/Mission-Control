
# Final - T11 Mission Control

Repository: https://github.com/AstridSamantu/Mission-Control

## Team members

- Anamaria Lazarescu - Member A
- Samantu Astrid Noemi - Member B
- Member C responsibilities - shared by both team members

Archive: Proiect_final_Anamaria_Astrid.zip
Run everything: `./run_all.sh`
Board: `./mc serve` -> http://127.0.0.1:8765/

Other final documents:
- Interface note: docs/INTERFACE.md
- Innovation note: docs/INNOVATION.md
- Contribution statement: docs/CONTRIBUTION.md
- AI reflection: docs/AI_REFLECTION.md
- Demo script: docs/DEMO.md
- M2 report: docs/M2.md

## 1. What the tool does

Mission Control is a local web application built with a Python standard library backend and a JavaScript frontend, requiring no internet connection.

It runs and monitors the tests of any verification environment described by a manifest file. Each test ends in exactly one of the following states: passed, failed, timed out or error, with the evidence line that determined its verdict.

The three environments of the hand-over pack (Icarus, Verilator and Python) are integrated through manifests only. Their original scripts remain byte-identical to the supplied pack (tests/test_envs_untouched.py).

## 2. Success metrics of the topic (ProjectTopicsAutomation.pdf p.15)

| Metric | Result | Evidence |
| --- | --- | --- |
| All three environments plugged in without editing board code | Yes: 4<!--src:eval_m2.csv|ALL|manifests_valid|validator--> valid manifests (3 environments + 1 job); a new manifest appears with **Reload manifests** | results/validator_m2.txt; tests/test_faults_board.py (reload) |
| Progress updates within 2 s of a test finishing | Max 0.0060<!--src:eval_m2.csv|ALL|update_delay_max_s|board|lt:2--> s over 14 runs (median 0.0031<!--src:eval_m2.csv|ALL|update_delay_median_s|board|lt:2--> s) | results/update_delay.csv |
| A killed or hung test shows as timed out, never as passed | 2<!--src:eval_m2.csv|ALL|hung_or_killed_shown_timed_out|board--> of 2 in the evaluation, 0<!--src:eval_m2.csv|ALL|false_passes|board--> false passes; every timeout/kill/crash case has a fault test | results/truth_m2.csv; tests/test_faults_backend.py |
| Runs on an 8 GB laptop beside a running regression | Board server peak memory 23.4<!--src:eval_m2.csv|ALL|board_rss_peak_mb|board|lt:300--> MB while driving the regression | results/board_resources.csv |

## 3. Deliverable checklist

| Requirement | Implementation |
| --- | --- |
| Live progress view: queued, running, passed, failed, timed out and error | Page header counters and per-test status indicators; `src/missionctl/web/` |
| Logs streaming as they grow | **Log** button, `/api/log` polled every 0.4 s |
| Partial pass rates and trends against the last baseline | Pass-rate bar, baseline column per test, new failures and fixed tests against the last completed Run all, History panel |
| Form to add a test (name, seeds, plusargs) and run it or a selected subset | **+ Add a test** dialog, validated against the manifest; **Run selected** |
| Manifest validator | `./mc validate`; Validator panel |
| Innovation: progress events for non-test jobs | `@mc` format, doc_scan job, docs/INNOVATION.md |

### Improvements implemented after M2

The following functionality was added to the dashboard (`src/missionctl/web/`) without modifying the backend:

- Live execution time for each test.
- Visual indication of the consumed timeout budget.
- Execution time monitoring for complete batches.
- Individual test cancellation.
- Interactive addition of test variants.
- On-demand verdict explanations through the **why?** button.
- Evidence display showing the reason, source file, line and original runner verdict.

These improvements were developed with AI assistance. The corresponding prompts and verification activities are recorded in the AI-use documentation under `ai-log/`.

## 4. Evaluation (results/eval_m2.csv)

The evaluation consists of 16 inputs: the 10 tests of the pack (seed 1), the skb tests with seed 5, and 3 fault scenarios on the real environments (stale JUnit, missing jsonschema, Ctrl+C on the hanging test).

True verdicts are obtained from the hand check (results/truth_m1.csv).

The baseline is a board that trusts each runner (exit code and summary line or any JUnit file, no timeout).

| Metric | Mission Control | Plain baseline |
| --- | --- | --- |
| Correct verdicts (of 16) | 16<!--src:eval_m2.csv|ALL|verdicts_correct|board--> | 11<!--src:eval_m2.csv|ALL|verdicts_correct|runner_baseline--> |
| Accuracy, all inputs | 1.00<!--src:eval_m2.csv|ALL|verdict_accuracy|board--> | 0.69<!--src:eval_m2.csv|ALL|verdict_accuracy|runner_baseline--> |
| Accuracy, the 13 real runs | 1.00<!--src:eval_m2.csv|REAL|verdict_accuracy|board--> | 0.85<!--src:eval_m2.csv|REAL|verdict_accuracy|runner_baseline--> |
| False passes | 0<!--src:eval_m2.csv|ALL|false_passes|board--> | 2<!--src:eval_m2.csv|ALL|false_passes|runner_baseline--> |
| Fault tests passing | 40<!--src:eval_m2.csv|ALL|fault_tests_passed|board--> of 40<!--src:eval_m2.csv|ALL|fault_tests|board--> | - |
| Broken manifests rejected | 24<!--src:eval_m2.csv|ALL|broken_manifests_rejected|validator--> of 24<!--src:eval_m2.csv|ALL|broken_manifests|validator--> | - |

Innovation (progress events), same job with and without events: 2160<!--src:eval_m2.csv|doc_scan|progress_updates_visible|events_on--> progress updates per run instead of 0<!--src:eval_m2.csv|doc_scan|progress_updates_visible|events_off-->, for 1.46<!--src:eval_m2.csv|doc_scan|emit_us_per_event|events_on|lt:50--> µs per event (predicted overhead 0.6<!--src:eval_m2.csv|doc_scan|estimated_overhead_pct_from_emit_cost|events_on|lt:10--> % of the job) and 43.1<!--src:eval_m2.csv|doc_scan|mc1_bytes_per_event|events_on--> bytes per event.

## 5. Limitations

- The board streams what a runner prints. sim.py and regress.py print only when they finish, so their logs appear at the end. Following a simulator's own log file while it runs would require a new manifest entry.

- The update delay is measured up to a client on the event stream, not up to the rendered pixels in the browser.

- The board has no authentication and listens on 127.0.0.1 by default.

- A test run with several seeds has one row on the page: the seed that is running, otherwise the last one. Every seed is included in History, individual log folders and the CSV generated by `./mc run`.

- The dashboard improvements introduced after M2 (why on request, run time, individual test cancellation and the add-test dialog) were checked manually in a browser against the board's API. They are not covered by dedicated automated tests, and run_all does not exercise them.

- Measurements were obtained in a 2-core, 8 GB container with Python 3.13, Icarus 12.0 and Verilator 5.020. The board's tests also pass on Python 3.9 and 3.11.

- Specification question D-15 (DEBOUNCE reset) remains with the GPIO owners.

## 6. Integration with neighbouring topics

- Topic 10: JUnit XML (`verdict.junit`) and headless execution through `./mc run --csv`.
- Topic 9: rerun list integration through `./mc run --rerun-list`.
- Topics 6 and 8: kill matrices displayed as artifact tables.
- Topics 2 and 5: progress monitoring through `@mc` events.

Further details are provided in docs/INTERFACE.md.

## 7. Team contributions

### Anamaria Lazarescu - Member A

Responsible for:

- Manifest format and configuration.
- Manifest implementation and validation.
- Integration of the three verification environments.
- Fault-injection tests for invalid manifests.

Main components:

- `manifests/`
- `src/missionctl/manifest.py`
- `tests/test_faults_validator.py`
- `tests/test_envs_untouched.py`

### Samantu Astrid Noemi - Member B

Responsible for:

- Backend architecture and implementation.
- Test execution and process management.
- Timeout handling and test state transitions.
- Verdict interpretation and evidence collection.
- Ground-truth evaluation and baseline comparison.

Main components:

- `src/missionctl/runner.py`
- `src/missionctl/verdict.py`
- `src/missionctl/board.py`
- `scripts/hand_check.py`
- `scripts/board_eval.py`
- `tests/test_faults_backend.py`

### Shared responsibilities - Member C

Both team members contributed to:

- Web dashboard development.
- Real-time status updates using Server-Sent Events.
- Progress-event format and non-test job monitoring.
- Integration and functional testing.
- Results verification.
- Technical documentation and final project preparation.

Further details are provided in docs/CONTRIBUTION.md.

## 8. AI-assisted development

Both team members used Claude (Anthropic) as an AI assistant during project development, debugging, testing and documentation.

The team members were responsible for directing the development, reviewing the generated output, verifying the implementation, and understanding the technical decisions relevant to their respective contributions.

AI-use documentation is maintained in `ai-log/`.

Technical decisions and their supporting evidence are documented in DECISIONS.md. Individual contributions are described in docs/CONTRIBUTION.md.
