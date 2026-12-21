
# Mission Control (Topic 11)

A local verification platform for automated test execution, real-time regression monitoring and evidence-based verdict analysis.

Mission Control lists, runs and monitors tests across multiple verification environments. Each test is displayed as **queued, running, passed, failed, timed out or error** on a live dashboard, with evidence supporting every verdict (file, line and text).

The three environments of the hand-over pack are integrated through manifests only, without modifying their original scripts.

## Team

- **Anamaria Lazarescu - Member A:** manifest format, environment integration and manifest validation.
- **Samantu Astrid Noemi - Member B:** backend, test execution, timeout handling, verdict interpretation and evaluation.
- **Member C - shared responsibilities:** dashboard, real-time updates, progress events, testing and documentation.

**Repository:** https://github.com/AstridSamantu/Mission-Control

**Final archive:** Proiect_final_Anamaria_Astrid.zip

## System requirements

- Debian 12 or 13 (x86_64 or arm64, including a virtual machine).
- 8 GB RAM.
- Python 3.
- Icarus Verilog.
- Verilator.
- GNU Make.
- G++.
- Unzip.

The application runs offline and does not require a GPU or a language model.

## Installation

1. Install the required tools (this step requires internet access):

       sudo apt update
       sudo apt install -y python3 iverilog verilator make g++ unzip

2. Extract the archive into a dedicated directory:

       unzip Proiect_final_Anamaria_Astrid.zip -d Proiect_final_Anamaria_Astrid

3. Enter the project directory:

       cd Proiect_final_Anamaria_Astrid

4. Enable execution permissions:

       chmod +x mc run_all.sh

The Python packages required by the validation environment (jsonschema and pypdf) are included in `wheels/` and are unpacked into `.deps/` automatically by `run_all.sh` and `./mc`.

No pip, virtual environment or internet connection is required during execution.

Package versions are specified in `requirements.txt`.

Alternatively, dependencies can be installed using pip:

       python3 -m venv .venv
       .venv/bin/pip install --no-index --find-links wheels -r requirements.txt

## Quick start

### Launch the dashboard

       ./mc serve

Open the following address in a browser:

       http://127.0.0.1:8765/

Tests can be launched directly from the dashboard. Running `run_all.sh` beforehand is not required.

### Execute the complete project evaluation

       ./run_all.sh

The evaluation regenerates the results and supporting logs.

## Available commands

| What | Command | Output |
| --- | --- | --- |
| Complete evaluation (approximately 2 minutes) | `./run_all.sh` | Every file in `results/`, logs in `logs/`, summary in `logs/run_all.log` |
| Live dashboard | `./mc serve` | Open http://127.0.0.1:8765/ |
| Dashboard accessible from the host of a VM | `./mc serve --host 0.0.0.0` | Open http://VM-IP:8765/; use only on a trusted private network |
| All tests without the dashboard | `./mc run --all --csv out.csv` | CSV containing verdicts and evidence |
| Selected tests | `./mc run --env skb --test smoke --seeds 1,5` | Selected test executions |
| Rerun list (Topic 9) | `./mc run --rerun-list rerun.txt` | Lines `env/test` or `env/test@seed` |
| Manifest validation | `./mc validate manifests` | Validation results |
| List available tests | `./mc list` | Test inventory |
| Unit and fault-injection tests | `PYTHONPATH=src:.deps python3 scripts/run_tests.py` | `results/tests_m2.txt`, `results/tests_m2.csv` |

`run_all.sh` first checks the required tools through `scripts/preflight.py`.

If a required tool is missing or too old (for example, Verilator older than version 5), execution stops without modifying `results/`.

Alternatively:

       ./run_all.sh --allow-missing

This mode writes partial evaluation results to `results_partial/`. Tests requiring unavailable tools correctly receive an error verdict.

The complete evaluation performs the following steps:

1. Offline Python dependency installation.
2. Validation of the four supplied manifests.
3. Validation of 24 deliberately broken manifests.
4. Ground-truth verification using the environments' original commands (`scripts/hand_check.py`).
5. Evaluation through the live board (`scripts/board_eval.py`).
6. Measurement of progress-event overhead (`scripts/measure_events.py`).
7. Execution of unit and fault-injection tests.
8. Generation of `results/eval_m2.csv`.
9. Verification that the marked numerical results in the project documentation match their corresponding result files (`results/doc_check.txt`).

## Using the dashboard

- **Run all:** executes all available tests.
- **Run selected:** executes only selected tests.
- **Seeds:** overrides the default seeds where supported.
- **Run individual test:** launches a single test directly from its row.
- **Log:** displays the available test output.
- **Why?:** displays the verdict explanation, including the decision rule, evidence file, line, text and original runner verdict.
- **Show why:** displays verdict explanations for all tests.
- **Time:** displays execution time, queued waiting time and the consumed timeout budget.
- **Run time:** identifies the longest-running tests.
- **Stop:** stops an individual test and its process group. A running test is marked as timed out, while a cancelled queued test is marked as error.
- **Stop all:** stops all queued and running tests.
- **Add a test:** creates a named variant of an existing test with custom seeds and plusargs, where permitted by the manifest.
- **Add and run:** creates and immediately executes a test variant.
- **History:** displays the results, pass rates and durations of previous batches.
- **Baseline:** compares tests against the last completed Run all execution.
- **Jobs:** monitors non-test jobs that produce `@mc` progress events, including `doc_scan`.
- **Reload manifests:** discovers new environments without restarting the board.

## Adding an environment

New verification environments can be integrated without modifying the Mission Control backend.

1. Create a JSON manifest following `docs/INTERFACE.md`.
2. Place the manifest inside `manifests/`.
3. Validate it:

       ./mc validate manifests

4. Select **Reload manifests** in the dashboard.

An example is available in `manifests/gpio.json`.

## Evaluation results

The shipped evaluation results demonstrate:

- 16 out of 16 correct verdicts.
- 11 out of 16 correct verdicts for the plain runner-based baseline.
- Zero false passed verdicts.
- 49 out of 49 unit and fault-injection tests passed.
- 40 out of 40 fault-injection tests passed.
- 24 out of 24 invalid manifests correctly rejected.
- Maximum measured server-to-client status update delay of 0.006 seconds.
- Peak board server memory usage of 23.4 MB during regression.
- Progress-event emission cost of 1.46 microseconds per event.

The corresponding evidence is available in `results/` and `logs/`.

Detailed analysis, measurement conditions and limitations are documented in `docs/FINAL.md` and `docs/INNOVATION.md`.

## Project architecture

| Path | Description |
| --- | --- |
| `src/missionctl/manifest.py` | Manifest format and validation |
| `src/missionctl/runner.py` | Test execution, process groups and timeout management |
| `src/missionctl/verdict.py` | Verdict interpretation, evidence and runner baseline |
| `src/missionctl/board.py` | Test queue, execution state and history |
| `src/missionctl/server.py` | HTTP server and API endpoints |
| `src/missionctl/web/` | Browser frontend |
| `src/missionctl/events.py` | Progress-event parsing |
| `manifests/` | GPIO, SKB, Python checks and doc_scan manifests |
| `data/pack/` | Original hand-over pack, unchanged and byte-checked against `data/handover/T11_Mission_Control_student.zip` |
| `data/hand/truth_hand.csv` | Ground-truth verdicts and supporting evidence |
| `jobs/` | Demonstration job and progress-event emitter |
| `scripts/` | Dependency installation, evaluation and measurement scripts |
| `tests/` | 49 unit and fault-injection tests, a fake environment and 24 invalid manifests |
| `results/` | Generated evaluation results |
| `logs/` | Execution logs and supporting evidence |
| `docs/` | Project documentation |
| `DECISIONS.md` | Technical decisions and supporting evidence |
| `ai-log/` | AI-use documentation |
| `wheels/` | Pinned Python dependencies for offline installation |

## Documentation

| Document | Purpose |
| --- | --- |
| `docs/FINAL.md` | Final project report |
| `docs/M2.md` | Milestone 2 report |
| `docs/INTERFACE.md` | Manifest format and integration interface |
| `docs/INNOVATION.md` | Innovation challenge and measured results |
| `docs/CONTRIBUTION.md` | Individual and shared team contributions |
| `docs/AI_REFLECTION.md` | AI-assisted development reflection |
| `docs/DEMO.md` | Live demonstration instructions |
| `DECISIONS.md` | Technical decisions, alternatives and evidence |

## Tool versions used for the shipped results

According to `results/tool_versions.txt`:

- Python 3.13.18
- Icarus Verilog 12.0
- Verilator 5.020
- GNU Make 4.3
- g++ 13.3.0
- jsonschema 4.25.1
- pypdf 6.1.1
- Ubuntu 24.04

The measurements were obtained in an environment with two CPU cores, 8 GB RAM and no GPU.

The board and its tests were also run with Python 3.9.25 and 3.11.15.

Debian 12 ships Icarus 11 and Verilator 5.006, while Debian 13 ships Icarus 12 and Verilator 5.032. The required simulation commands are supported by these versions, but the shipped measurements were obtained using the tool versions listed above.

## AI-assisted development

Both team members used Claude (Anthropic) as an AI assistant during development, debugging, testing and documentation.

Individual contributions are described in `docs/CONTRIBUTION.md`. AI-use records and supporting documentation are maintained under `ai-log/`.

The application itself does not require artificial intelligence during execution.

No language model, model weights, virtual environment or compiled build output is included in the final archive.
