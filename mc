#!/usr/bin/env bash
# Mission Control launcher (Debian/Linux):
#   ./mc serve              the board on http://127.0.0.1:8765/
#   ./mc run --all          every test of every environment, headless
#   ./mc validate           check the manifests in manifests/
#   ./mc list               list the tests of each environment
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
[ -d "$HERE/.deps" ] || python3 "$HERE/scripts/install_deps.py" >/dev/null || echo "warning: python packages for the checks environment are missing" >&2
export PYTHONPATH="$HERE/src:$HERE/.deps${PYTHONPATH:+:$PYTHONPATH}"
cd "$HERE" && exec python3 -m missionctl "$@"
