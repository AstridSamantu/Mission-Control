#!/usr/bin/env python3
# sim.py - Ioana's runner for the GPIO block (Icarus). Usage:
#   python sim.py --list
#   python sim.py --test <name> [--seed N] [--out DIR]
# writes DIR/sim.log ; prints *** TEST PASS *** or *** TEST FAIL ***
import argparse, subprocess, pathlib, sys
H = pathlib.Path(__file__).resolve().parent
TESTS = {
  "regs_main":   ("tb_gpio_lite", ["rtl/gpio_lite.sv", "tb/tb_gpio_lite.sv"]),
  "regs_rc2":    ("tb_gpio_lite", ["rtl/gpio_lite_rc2.sv", "tb/tb_gpio_lite.sv"]),
  "quick_rc2":   ("tb_gpio_lite", ["rtl/gpio_lite_rc2.sv", "tb/tb_gpio_quick.sv"]),
  "irq_wait":    ("tb_irq_wait", ["rtl/gpio_lite.sv", "tb/tb_irq_wait.sv"]),
}
ap = argparse.ArgumentParser(); ap.add_argument("--list", action="store_true"); ap.add_argument("--test"); ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--out", default="out"); a = ap.parse_args()
if a.list: print("\n".join(TESTS)); sys.exit(0)
top, files = TESTS[a.test]; out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
b = subprocess.run(["iverilog", "-g2012", "-s", top, "-o", str(out / "sim.vvp")] + [str(H / f) for f in files], capture_output=True, text=True)
log = b.stdout + b.stderr
if b.returncode == 0:
    r = subprocess.run(["vvp", "-n", str(out / "sim.vvp"), f"+SEED={a.seed}"], capture_output=True, text=True); log += r.stdout
(out / "sim.log").write_text(log)
print(log)
print("*** TEST PASS ***" if "TEST PASSED" in log else "*** TEST FAIL ***")
