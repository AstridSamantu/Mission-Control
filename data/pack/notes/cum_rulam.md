# Cum rulam testele (notite Ioana, 09/2026)

- gpio: `python sim.py --test regs_main` -> se uita dupa PASS la final. Exit code-ul nu-l folosim.
  quick_rc2 e varianta rapida, merge mereu (n-am mai avut timp sa ma uit de ce e asa de rapida).
  irq_wait: uneori sta mult, il opresc cu Ctrl+C.
- skb (Radu): `python regress.py -t smoke -s 5`. Rezultatul e in results/, scriptul zice doar "done".
  eco17 e varianta Elenei, nu stiu daca merge.
- checks (Andrei): `python verifica.py --lista`, apoi `python verifica.py <test>`. Scrie "rezultat: REUSIT" sau "ESUAT".
  gpio_export il face Andrei saptamana viitoare.
