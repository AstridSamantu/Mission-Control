#!/usr/bin/env python3
# verifica.py (Andrei) - verifica fisierele de registre cu validatorul comun
#   python verifica.py --lista
#   python verifica.py <test>
import subprocess, sys, pathlib
H = pathlib.Path(__file__).resolve().parent
TESTE = {"tmr_export": "date/tmr_export.reg.jsonl", "tmr_export_v2": "date/tmr_export_v2.reg.jsonl", "gpio_export": "date/gpio_export.reg.jsonl"}
if sys.argv[1] == "--lista": print("\n".join(TESTE)); sys.exit(0)
f = H / TESTE[sys.argv[1]]
text = f.read_text()
r = subprocess.run([sys.executable, str(H / "common/validate.py"), str(f), "--inputs", str(H / "date")], capture_output=True, text=True)
print(r.stdout)
print("rezultat: REUSIT" if r.returncode == 0 else "rezultat: ESUAT")
