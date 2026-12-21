#!/usr/bin/env bash
# run_all.sh - rebuilds every file in results/ from a fresh unzip, offline.
#   ./run_all.sh                  full run (needs python3, iverilog, verilator>=5, make, g++)
#   ./run_all.sh --allow-missing  if a tool is missing: run anyway, write to results_partial/
# Nothing is downloaded. Python packages come from wheels/ (unpacked into .deps/).
set -u -o pipefail
cd "$(dirname "$0")"
ROOT="$(pwd)"
PY="${PYTHON:-python3}"
export PYTHONPATH="$ROOT/src:$ROOT/.deps"
export PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1 PYTHONUNBUFFERED=1
export RESULTS_DIR=results
mkdir -p logs
LOG=logs/run_all.log
: > "$LOG"
FAILED=()
step() {  # step NAME command...
  local name="$1"; shift
  printf '\n== %s\n' "$name" | tee -a "$LOG"
  local t0=$SECONDS
  if "$@" 2>&1 | tee -a "$LOG"; then
    printf -- '-- %s: ok (%ss)\n' "$name" "$((SECONDS - t0))" | tee -a "$LOG"
  else
    printf -- '-- %s: FAILED (%ss)\n' "$name" "$((SECONDS - t0))" | tee -a "$LOG"
    FAILED+=("$name")
  fi
}

step "python packages (offline, from wheels/)" "$PY" scripts/install_deps.py
if ! "$PY" scripts/preflight.py --out logs/preflight.txt 2>&1 | tee -a "$LOG"; then
  if [ "${1:-}" != "--allow-missing" ]; then
    echo "Missing tools (see above). results/ was NOT changed. Install them, or run ./run_all.sh --allow-missing" | tee -a "$LOG"
    exit 2
  fi
  export RESULTS_DIR=results_partial
  echo "continuing with missing tools: writing to results_partial/ (tests needing them will show as error)" | tee -a "$LOG"
fi
R="$RESULTS_DIR"
rm -rf "$R" logs/hand logs/board logs/events data/pack/envs/env_radu_skb/build data/pack/envs/env_radu_skb/results
mkdir -p "$R"
cp logs/preflight.txt "$R/tool_versions.txt"

step "manifest validator: the 4 manifests" "$PY" -m missionctl validate manifests --out "$R/validator_m2.txt"
step "manifest validator: 24 broken manifests (each must be INVALID)" bash -c \
  "\"$PY\" -m missionctl validate tests/fixtures/broken_manifests --out \"$R/validator_faults.txt\"; test \$? -eq 1 && ! grep -q ': VALID' \"$R/validator_faults.txt\""
step "hand check: every input with the environments' own commands" "$PY" scripts/hand_check.py
step "board evaluation: live server, Run all + seed 5, 3 fault scenarios" "$PY" scripts/board_eval.py
step "progress events: overhead" "$PY" scripts/measure_events.py
step "unit and fault-injection tests" "$PY" scripts/run_tests.py
step "evaluation table" "$PY" scripts/eval_m2.py
if [ "$R" = results ]; then
  DOCS="docs/M2.md docs/INNOVATION.md"
  [ -f docs/FINAL.md ] && DOCS="$DOCS docs/FINAL.md"
  step "numbers in the docs match results/" "$PY" scripts/check_docs.py $DOCS
fi
rm -rf data/pack/envs/env_radu_skb/build   # Verilator build output, not a result
find logs -name "*.vvp" -delete           # Icarus compiled simulations, not results

echo
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "run_all: all steps ok; results in $R/, logs in logs/" | tee -a "$LOG"
else
  echo "run_all: FAILED steps: ${FAILED[*]}" | tee -a "$LOG"
  exit 1
fi
