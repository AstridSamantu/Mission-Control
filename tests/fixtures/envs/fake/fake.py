#!/usr/bin/env python3
"""A fake verification environment for the board's fault-injection tests.

    python3 fake.py --list
    python3 fake.py <mode> [--seed N] [+PLUSARG ...]

Each mode is one deliberately broken (or good) behaviour of a runner.
"""
import os
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
MODES = ["pass", "fail", "error_line_then_pass", "hang", "pass_then_hang", "child_hang", "orphan_after_pass",
         "no_verdict", "crash", "exit3", "segv", "selfkill", "not_anchored", "junit_pass", "junit_fail",
         "junit_error", "junit_skip", "junit_malformed", "junit_none", "summary_missing", "summary_ok",
         "summary_zero", "events_ok", "events_bad", "slow_pass", "echo_args"]


def junit(name, body, passed_text="TEST PASSED"):
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", f"junit_{name}.xml"), "w") as fh:
        fh.write('<?xml version="1.0"?>\n<testsuite name="fake" tests="1">\n'
                 f'  <testcase classname="fake" name="{name}">{body}<system-out><![CDATA[{passed_text}\n]]></system-out></testcase>\n'
                 '</testsuite>\n')


def main():
    if sys.argv[1] == "--list":
        print("\n".join(MODES))
        return 0
    mode = sys.argv[1]
    p = print
    if mode == "pass":
        p("CHECK a PASS"); p("TEST PASSED")
    elif mode == "fail":
        p("ERROR value 3 expected 4"); p("TEST FAILED 1 errors")
    elif mode == "error_line_then_pass":            # like quick_rc2: checks fail, summary says passed
        p("ERROR reset value wrong"); p("CHECK reset FAIL (1)"); p("TEST PASSED")
    elif mode == "hang":                            # like irq_wait
        p("waiting for irq ..."); sys.stdout.flush(); time.sleep(3600)
    elif mode == "pass_then_hang":
        p("TEST PASSED"); sys.stdout.flush(); time.sleep(3600)
    elif mode == "child_hang":                      # like sim.py + vvp: the child hangs
        p("starting child"); sys.stdout.flush()
        subprocess.run([sys.executable, "-c", "import time; time.sleep(3600)"])
    elif mode == "orphan_after_pass":               # leaves a background process behind
        with open(os.path.join(HERE, "orphan.pid"), "w") as fh:
            c = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(3600)"])
            fh.write(str(c.pid))
        p("TEST PASSED")
    elif mode == "no_verdict":                      # like regress.py: prints only 'done'
        p("done")
    elif mode == "crash":                           # like verifica.py gpio_export
        open(os.path.join(HERE, "no_such_file.jsonl")).read()
    elif mode == "exit3":
        p("TEST PASSED"); return 3
    elif mode == "segv":
        p("TEST PASSED"); sys.stdout.flush(); os.kill(os.getpid(), signal.SIGSEGV)
    elif mode == "selfkill":                        # killed from outside, e.g. by the OOM killer
        p("TEST PASSED"); sys.stdout.flush(); os.kill(os.getpid(), signal.SIGKILL)
    elif mode == "not_anchored":                    # the pass text appears, but not as the verdict line
        p("INFO: the next line should be TEST PASSED"); p("done")
    elif mode == "junit_pass":
        junit(mode, "")
    elif mode == "junit_fail":
        junit(mode, '<failure message="value mismatch"/>', "TEST FAILED")
    elif mode == "junit_error":
        junit(mode, '<error message="segmentation fault"/>', "")
    elif mode == "junit_skip":
        junit(mode, '<skipped/>', "")
    elif mode == "junit_malformed":
        os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
        open(os.path.join(HERE, "results", f"junit_{mode}.xml"), "w").write("<testsuite><testcase name='x'>")
    elif mode == "junit_none":                      # like regress.py when Verilator fails
        p("done")
    elif mode == "summary_missing":                 # like verifica.py when validate.py crashed
        p("rezultat: ESUAT")
    elif mode == "summary_ok":
        p("10 records, 0 invalid"); p("rezultat: REUSIT")
    elif mode == "summary_zero":
        p("0 records, 0 invalid"); p("rezultat: REUSIT")
    elif mode == "events_ok":
        for i in range(1, 6):
            p(f"@mc parse {i}/5 doc{i}.pdf chars={100 * i}"); sys.stdout.flush(); time.sleep(0.05)
        p("TEST PASSED")
    elif mode == "events_bad":
        p("@mc parse 7/5 doc.pdf"); p("@mc parse x/5"); p("@mcparse 1/5"); p("@mc parse 1/5 doc.pdf")
        p("TEST PASSED")
    elif mode == "slow_pass":
        time.sleep(0.6); p("TEST PASSED")
    elif mode == "echo_args":
        p("ARGS " + " ".join(sys.argv[2:])); p("TEST PASSED")
    else:
        p(f"unknown mode {mode}"); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
