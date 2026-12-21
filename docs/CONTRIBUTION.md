# Contribution Statement – T11 Mission Control

**Team:** Mission Control

**Team members:**
- Samantu Astrid Noemi – Member B
- Anamaria Lazarescu – Member A

## Individual contributions

### Anamaria Lazarescu – Member A

Responsible for the manifest format, manifest implementation and validation, integration of the three verification environments, and fault-injection tests for invalid manifests.

### Samantu Astrid Noemi – Member B

Responsible for the backend architecture, test execution, process management, timeout handling, verdict interpretation, evidence collection, and evaluation of the results against the baseline.

### Shared responsibilities – Member C

Both team members contributed to the web dashboard, real-time updates through Server-Sent Events (SSE), progress reporting for non-test jobs, application testing, results verification and project documentation.

## Implementation and verification

| Component | Responsible | Main files | Verification |
| --- | --- | --- | --- |
| Manifests and validator | Anamaria Lazarescu | `manifests/`, `src/missionctl/manifest.py` | Validator and fault-injection tests |
| Backend and verdicts | Samantu Astrid Noemi | `runner.py`, `verdict.py`, `board.py`, `scripts/hand_check.py`, `scripts/board_eval.py` | Backend tests, truth tables and evaluation results |
| Dashboard and progress events | Both members | `server.py`, `web/`, `events.py`, `jobs/` | Server tests and progress measurements |
| Testing and documentation | Both members | `tests/`, `docs/`, `results/`, `README.md` | Functional testing and evaluation |

## AI-assisted development

Both team members used Claude (Anthropic) as an AI assistant during development, debugging, testing and documentation.

AI-assisted contributions and prompts are documented in the individual AI-use logs. Both members were responsible for reviewing the generated output, verifying the implementation, and understanding the technical decisions relevant to their contributions.

The project was developed collaboratively, with clearly defined individual responsibilities and shared responsibility for integration, testing and the final deliverable.
