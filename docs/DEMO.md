# Demo script

## M2 review (5 minutes)

1. (30 s) `./mc serve`, open the page: three environments and one job, all plugged in by manifest; validator panel shows 4 valid manifests.
2. (90 s) **Run all**. While it runs: queued/running chips, the clock of each running test with the share of its timeout used, the doc_scan job's progress bars, the update delay in the header. When done, press **why?** on a row to see the reason: quick_rc2 **failed** with the evidence line `ERROR reset DEBOUNCE` and "runner alone says: passed"; irq_wait **timed out** after 15 s (show with `ps` that no vvp is left; or press **■ stop** on its row instead of waiting); smoke_eco17 **error**: "this run wrote no JUnit file"; gpio_export **error** (traceback, not a failure).
3. (60 s) Plug-in by manifest only: copy `manifests/gpio.json` to `manifests/gpio2.json`, change `"name"` to `gpio2`, **Reload manifests**: a new environment appears. Break it on purpose (remove `timeout_s`), reload: the validator panel shows why it is rejected.
4. (60 s) Input the reviewer brings: a new test or seed via **+ Add a test** (e.g. skb smoke with seeds 3, 42, **Add and run**; stop it with **■ stop** on its row), or a new manifest for their environment.
5. (60 s) Numbers: `results/eval_m2.csv` (16 of 16 correct vs 11 of 16 for the runners alone), fault tests `results/tests_m2.csv`, event overhead.

Question to prepare (redo one decision from its evidence): D-05 (why the whole process group is killed), D-07 (why an old JUnit file is not a verdict), D-08 (why ESUAT is not always a failure). Each takes one command from the "What I ran" column.

## Final defense (10 minutes)

Same as above, plus: history and trends (run all twice, change nothing, then plant a stale JUnit: the baseline column and "new failures" react), a rerun list (`./mc run --rerun-list`), the interface note (docs/INTERFACE.md) and the innovation note's measurement (`python3 scripts/measure_events.py`).
