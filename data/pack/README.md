# Hand-over: one board for three environments

Ioana Marin (DV lead), 14.10.2026

Fiecare din noi are scriptul lui de rulat teste. Vrem un singur board care le ruleaza pe toate si arata corect ce a trecut, ce a picat, ce s-a blocat si ce nu a rulat deloc.

## Ce gasiti aici
- `envs/env_ioana_gpio/` - Icarus, `sim.py` (vezi comentariul de sus din script).
- `envs/env_radu_skb/` - Verilator, `regress.py`, rezultate JUnit in `results/`.
- `envs/env_andrei_checks/` - Python, `verifica.py` (mesaje in romana).
- `notes/cum_rulam.md` - cum le folosim noi azi.

Nu exista manifest pentru niciunul. Nu schimbati scripturile noastre: board-ul trebuie sa se adapteze lor (puteti scrie un adaptor langa ele).

## Ce trebuie sa iasa
1. Manifestul pentru fiecare mediu si board-ul care le foloseste.
2. Pentru fiecare test: verdictul pe care il arata board-ul, si dovada ca e verdictul corect (nu doar ce zice scriptul).
3. `DECISIONS.md`: cum decide board-ul pass / fail / timeout / error pentru fiecare mediu, si unde scriptul nostru minte sau nu spune nimic.
