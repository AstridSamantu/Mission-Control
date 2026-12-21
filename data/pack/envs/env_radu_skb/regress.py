#!/usr/bin/env python3
# regress.py (Radu) - Verilator. python regress.py -t <test> -s <seed>
# result in results/junit_<test>.xml
import argparse, subprocess, pathlib, shutil
H = pathlib.Path(__file__).resolve().parent
T = {"smoke": "rtl/skb_stream.sv", "smoke_nightly": "rtl/skb_stream_nightly.sv", "smoke_eco17": "rtl/skb_stream_eco17.sv"}
ap = argparse.ArgumentParser(); ap.add_argument("-t"); ap.add_argument("-s", type=int, default=1); a = ap.parse_args()
w = H / "build" / a.t; shutil.rmtree(w, ignore_errors=True); w.mkdir(parents=True)
res = H / "results"; res.mkdir(exist_ok=True)
b = subprocess.run(["verilator", "--binary", "--timing", "-Wno-fatal", "-Wno-lint", "-Wno-style", "--top-module", "tb_skb_smoke", "-Mdir", str(w), "-o", "simv",
                    str(H / T[a.t]), str(H / "tb/tb_skb_smoke.sv")], capture_output=True, text=True)
if b.returncode == 0:
    r = subprocess.run([str(w / "simv"), f"+SEED={a.s}"], capture_output=True, text=True); out = r.stdout
    fail = "" if "TEST PASSED" in out else f'<failure message="see system-out"/>'
    (res / f"junit_{a.t}.xml").write_text(f'<?xml version="1.0"?>\n<testsuite name="skb" tests="1" failures="{int(bool(fail))}">\n'
        f'  <testcase classname="skb" name="{a.t}">{fail}<system-out><![CDATA[{out}]]></system-out></testcase>\n</testsuite>\n')
print("done")
