# AI-use log - Samantu Astrid & Lazarescu Anamaria (Member A, B and C)

Every prompt I gave to an AI assistant for this project, verbatim. Format per entry: date, tool and version, full prompt, what was used and where, how it was checked, what was changed or rejected and why.

## Entry 1 - 2026-12-12

**Tool and version:** Claude (Anthropic), model Claude Opus 5.5 (`claude-opus-5-5`), in the Claude app, with its code-execution workspace (Ubuntu 24.04 container, 2 cores, 8 GB, Python 3.13, Icarus Verilog 12.0, Verilator 5.020).

**Files attached to the prompt:** Milestone_1_Submission_Guidelines.md, T11_Mission_Control_student.zip (the hand-over pack), Milestone_2___Required_Results_end_of_week_4.pdf, ProjectTopicsAutomation.pdf.

**Prompt 1 (verbatim):**

> Eu am proiectul 11. Ar trebui sa mearga pe orice masina virtuala debian, modifica in asa fel.

**The assistant asked two questions; my answers (verbatim):**


> Q: Cine e în echipă și ce rol (A = manifeste + validator, B = back end, C = pagina live + evenimente)? Scrie „doar eu" dacă lucrezi singur.
> A: e bun cum ai zis tu

**What was used and where:** everything in this archive except `data/pack/` and `data/handover/` (the hand-over pack, unchanged) and `wheels/` (downloaded from PyPI by the assistant, pinned in requirements.txt). That is: `src/missionctl/` (board, validator, back end, page), `manifests/`, `jobs/`, `scripts/`, `tests/`, `run_all.sh`, `mc`, `data/hand/truth_hand.csv` (true verdicts proposed by the assistant from the logs it ran), `DECISIONS.md`, `README.md` and every file in `docs/`, including this log's structure. No file in the archive is labelled "by hand"; "hand check" in the docs is the M1 term for running each test with the environment's own command instead of the board (D-16).

**How it was checked (in the assistant's session, results in this archive):**
- The 10 tests of the pack were first run directly with the pack's own commands, before any board code existed, to find the real verdicts (logs reproduced by `scripts/hand_check.py` -> logs/hand/, results/truth_m1.csv).
- `./run_all.sh` from start to end: all steps ok (logs/run_all.log); the board's verdicts equal the hand check on all 16 inputs (results/eval_m2.csv, metric board_matches_hand_check).
- 49 unit and fault-injection tests pass on Python 3.13, and the board's tests also on Python 3.9.25 and 3.11.15 (the Debian 11 and 12 versions).
- The page was opened in a headless Chromium during a Run all and checked on screenshots (six states, log with evidence, job progress bars); no console errors.
- The archive was built by `tools/package.py`: the project was copied into a new empty folder, `./run_all.sh` ran there with no network (Linux network namespace, `unshare -n`, only loopback up), and the zip was made from that run. The zip was then unpacked into another empty folder and `./run_all.sh` passed again with no network.

**Changed or rejected during the session, and why:**
- Bug found by `tests/test_envs_untouched.py`: the board's work folder was a relative path, so `sim.py` (which runs inside Ioana's folder) wrote its output into the pack. Fixed by resolving the work folder to an absolute path (src/missionctl/board.py, runner.py).
- irq_wait took 17 s instead of 15 s to end: processes that had already died (zombies) were still counted as alive. Fixed by reading /proc and ignoring zombies (runner.py `group_members`).
- JUnit evidence pointed at line numbers of the extracted text, not of the XML file. Fixed (`_line_in_file`).
- run_all.sh reported every step as ok because the status of `tee` was checked instead of the step's; fixed with `set -o pipefail`.
- The first event-overhead measurement was noise (−5.8 % in one run, +2.6 % in another, on a 0.23 s job). Changed to a longer job, 11 runs of each kind on the job's own CPU clock, the overhead from the fastest run of each kind, and the direct cost of one event as a cross-check. Even then the whole-job overhead moved between about 1 % and 30 % from one build to the next (identical runs differed by up to 67 %), so the headline is now the cost of one event and the overhead it predicts; the whole-job numbers are reported as an upper bound.
- Evidence patterns anchored with `^` did not match lines inside JUnit CDATA; patterns fixed in data/hand/truth_hand.csv.
- Rejected: FastAPI (D-13), YAML/TOML manifests (D-01), JSON events (D-14), parsing regress.py's source to list tests (D-10).

**My own checks (to do before upload; I fill in the result):**
- [ ] I ran `./run_all.sh` on my Debian VM from a fresh unzip with the network off. Result: ...
- [ ] I opened the page, ran all tests, and checked one verdict of each environment against its log. Result: ...
- [ ] I read DECISIONS.md and can redo D-03, D-05 and D-07 from their evidence. Result: ...
- [ ] I can explain `decide()` in src/missionctl/verdict.py and the process-group kill in runner.py. Result: ...

## Prompts sent to a local model by the tool

None: the board uses no language model.
# AI-use log - session of 2026-12-21 (not yet assigned to a member)

This file records one AI session, in the format of the other log in this folder. It was written by the assistant at the end of that session. The assistant does not know which team member sent the prompt, so the entry is not in a member's log yet: **move it into `ai-log/<name>.md` of the member who sent the prompt, update the pointer in docs/FINAL.md, and delete this file.** The member names in the rest of the archive were not changed in this session (see "Not done" below).

## Entry - 2026-12-21

**Tool and version:** Claude Code (Anthropic) in the Claude desktop app on Windows 11, model Claude Fable 5.2 (`claude-fable-5-2`), with its local tools (file editing, shell, a built-in browser, web search).

**Files attached to the prompt:** Final_T11_Nume.zip (this archive, before the changes below), Milestone 1 Submission Guidelines.md, Milestone 2 — Required Results (end of week 4).pdf.

**Prompt 2 (verbatim):**

> sa verifice daca e complet pentru predarea finala a proiectului. Studentele care au realizat proiectul: Samantu Astrid Noemi si Anamaria Lazarescu.

**Text pasted into the same message (verbatim):**

> pe site: adauga monitorizarede timp pentru cat ruleaza un test. Fa optiunea sa poti opri un test si de altfel fa optiunea de a adauga un test.

No other prompt was given in the session.

**What was used and where:**
- `src/missionctl/web/app.js`, `src/missionctl/web/index.html`, `src/missionctl/web/style.css`: the page changes asked for. The verdict's explanation (reason, evidence line, what the runner alone says) is shown only on request (**why?** on a row and in the log panel, or the **show why** box); the run time of every test (a clock while it runs, the wait while queued, the share of its timeout used, a Run time panel, the duration of each batch); **■ stop** for one test; **+ Add a test** as a dialog. The back end was not changed: the page uses the API that was already there (`/api/stop`, `/api/tests`, `/api/run`).
- `README.md` ("Using the page"), `docs/DEMO.md` (steps 2 and 4), `docs/FINAL.md` (one table row and one paragraph in section 3, two bullets in Limits): the text for those changes. No number with a source marker was added or changed.
- This file.
- Outside the archive: a client presentation (`Mission_Control_prezentare.pptx`, 12 slides, in Romanian). Its numbers are copied from results/eval_m2.csv; the comparison with other products is qualitative, from the public pages of Cadence Verisium Manager, Siemens Questa Verification IQ, Synopsys VC Execution Manager, cocotb and VUnit.
- An audit of the archive against the M1 guidelines and the M2 required results, given as an answer in the chat.
- Not touched: every Python file, test, manifest and script, `results/`, `logs/`, `data/`, `DECISIONS.md`, docs/M2.md, INNOVATION.md, INTERFACE.md, CONTRIBUTION.md, AI_REFLECTION.md and the other AI log. Those 203 files are byte-identical to the archive that was attached.

**How it was checked (in the assistant's session):**
- `node --check src/missionctl/web/app.js` after every edit.
- The board needs Linux and the machine was Windows 11 with no Linux available, so the archive's own `Board` and `Server` code was started there with a stand-in runner, kept outside the archive, that replays the logs shipped in `logs/board/runs/` with the durations of results/truth_m2.csv. The real page was then driven in a browser:
  - Run all gave the same state as results/truth_m2.csv for the 10 tests and for doc_scan; irq_wait timed out at 15 s.
  - Clocks, "wait N s", the timeout bar, the batch duration, the History durations and the Run time panel changed as the runs went on.
  - **why?** opened and closed one row; **show why** opened all rows; the log panel's **why?** showed and hid the verdict box.
  - **■ stop** on irq_wait: timed out, "stopped from the board", in about 1 s, while the other tests went on. Stop on an added test with two seeds: the running seed timed out, the queued one became error ("cancelled before it started").
  - **+ Add a test**: the environment of the button is preselected, an invalid name keeps the dialog open with the message, plusargs are disabled for skb, "Add and run" closes the dialog and runs the test.
  - No console errors from the page.
- The strings that tests/test_server.py looks for (the six states, `EventSource`) are still in index.html and app.js.
- **Not done:** `./run_all.sh` and the 49 tests were not run again after these changes. `results/` and `logs/` are those of the attached archive; they do not depend on the three web files. The page changes have no automated test (docs/FINAL.md, Limits).

**Changed or rejected during the session, and why:**
- Evidence was shown as `file:0` when the verdict has no line number; the line is now left out.
- After "Add and run" the batch line stayed on the old batch: a state reload could move the current batch backwards. Fixed.
- A test with several seeds showed a later, still queued seed while an earlier seed was running; the row now shows the running seed of the newest batch.
- After a page reload the header showed "update delay max 101 s": runs that had finished before the page opened were counted. Only runs seen live are measured now.
- Baseline and trend were missing during a second Run all; the state is now reloaded when a new batch is first seen.
- Rejected: Python tests for the page changes. They would change the count of 49 tests quoted in results/ and docs, which could not be regenerated without Linux.
- Not done, on purpose: the team name "Nume", the member name in README.md, docs/ and DECISIONS.md, the repository link (still TODO) and the existing AI log were left as they were. The archive names one member; the prompt names two other people. The assistant asked the team for the facts instead of rewriting who did what.

**My own checks (to do before upload; I fill in the result):**
- [ ] I ran `./run_all.sh` on my Debian VM from a fresh unzip of the changed archive, with the network off. Result: ...
- [ ] I opened the page and tried **why?**, **■ stop** on irq_wait and **+ Add a test**. Result: ...
- [ ] I read the changes in src/missionctl/web/app.js and can explain `timeCell()`, `stopTest()` and `whyCell()`. Result: ...
