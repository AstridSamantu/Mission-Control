"""mc1 progress events: copy this file into any job (no dependency on the board).

    from mc_events import event
    event("parse", 3, 12, "tmr_datasheet.pdf#p3", chars=2311)

writes one line '@mc parse 3/12 tmr_datasheet.pdf#p3 chars=2311' to stdout and
flushes it. Set MC_EVENTS=0 to switch events off (used to measure overhead).
"""
import os
import sys

ON = os.environ.get("MC_EVENTS", "1") != "0"


def event(stage, i, n, item="", **metrics):
    if not ON:
        return
    parts = ["@mc", stage, "%d/%d" % (i, n)]
    if item:
        parts.append(str(item).replace(" ", "_").replace("=", "-"))
    for k, v in metrics.items():
        parts.append("%s=%s" % (k, ("%.6g" % v) if isinstance(v, float) else v))
    sys.stdout.write(" ".join(parts) + "\n")
    sys.stdout.flush()
