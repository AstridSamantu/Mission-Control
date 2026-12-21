
# Innovation Note - T11 Mission Control

**Team:** Mission Control

**Members:** Anamaria Lazarescu and Samantu Astrid Noemi

## Idea

Extend the monitoring capabilities of Mission Control beyond verification tests.

A long-running job, such as a document extraction process or a scoring script, emits lightweight progress events. The same dashboard used for regression monitoring can display the stages and progress of these jobs in real time.

The innovation challenge (topic description, p.15) is to identify a minimal progress-event format that provides useful information while introducing minimal execution overhead.

## Implementation

We developed the `mc1` format, consisting of one text line written to standard output and flushed immediately:

    @mc <stage> <i>/<n> [<item>] [<key>=<number> ...]
    @mc parse 3/12 tmr_datasheet.pdf#p3 chars=2311

No additional library is required by the job. The emitter, implemented in `jobs/mc_events.py`, consists of 12 lines of code.

The progress events remain readable in ordinary log files, and a job can execute independently of Mission Control.

The board's runner already processes every output line to stream the execution log. Lines beginning with `@mc` are parsed during this process.

Invalid event lines are counted and displayed without modifying the execution verdict.

The dashboard is updated at most 10 times per second per job.

The demonstration job, `jobs/doc_scan.py`, processes the documents of the hand-over pack in three stages and is integrated through a manifest using `kind: job`.

Alternative approaches considered and rejected:

- JSON lines: approximately twice the event size, with additional escaping requirements.
- A separate progress file or socket: requires additional setup and makes integration more complex.

The corresponding technical decision is documented in DECISIONS.md (D-14).

## Measured results against the baseline

Measurements were obtained using `scripts/measure_events.py` and are recorded in `results/event_overhead.csv`.

The experiment consists of 11 runs with events and 11 runs without events, alternating through the board's own runner. Execution times are measured using the job's own CPU clock.

| Metric | Baseline: no events | mc1 events |
| --- | --- | --- |
| Progress updates the page can show during one run | 0<!--src:eval_m2.csv|doc_scan|progress_updates_visible|events_off--> ("running") | 2160<!--src:eval_m2.csv|doc_scan|progress_updates_visible|events_on--> |
| Cost of emitting one event | - | 1.46<!--src:eval_m2.csv|doc_scan|emit_us_per_event|events_on|lt:50--> µs |
| Overhead this predicts for the job (CPU time) | - | 0.6<!--src:eval_m2.csv|doc_scan|estimated_overhead_pct_from_emit_cost|events_on|lt:10--> % |
| Bytes per event | - | 43.1<!--src:eval_m2.csv|doc_scan|mc1_bytes_per_event|events_on--> (the same events as JSON: 93.7<!--src:eval_m2.csv|doc_scan|json_bytes_per_event|events_on-->) |
| Board cost to parse one event | - | 2.66<!--src:eval_m2.csv|doc_scan|board_parse_us_per_event|events_on|lt:50--> µs |
| Whole job timed 11+11 times: fastest runs | 0.436<!--src:eval_m2.csv|doc_scan|job_cpu_min_s|events_off|lt:30--> s | 0.452<!--src:eval_m2.csv|doc_scan|job_cpu_min_s|events_on|lt:30--> s (+3.7<!--src:eval_m2.csv|doc_scan|event_overhead_pct|events_on|lt:60--> %) |
| Same, median of paired runs | - | +6.1<!--src:eval_m2.csv|doc_scan|event_overhead_median_paired_pct|events_on|lt:60--> % |
| Spread of identical runs (machine noise) | 68<!--src:eval_m2.csv|doc_scan|job_cpu_spread_pct|events_on|lt:500--> % | |

The measurement script confirms that the job produces the same result with and without progress events.

The most relevant measurements are the cost of emitting an individual event and the predicted execution overhead, rather than the total execution time, which is much more sensitive to environmental noise.

Identical runs differ by tens of percent on the shared machine. In repeated measurements, the observed whole-job overhead varied between approximately 1% and 30%, so these measurements should be interpreted with caution.

The same communication channel also carries test execution logs, while the measured status update delay remained below the required 2-second limit (`results/update_delay.csv`).

## Recommendation and limitations

We recommend using `mc1` as the progress-monitoring interface for jobs developed in Topics 2, 5 and 10.

The format introduces only a few microseconds of processing cost per event, requires no additional library and does not depend on the presence of the Mission Control dashboard.

Jobs should emit at most one event per item and stage. A final `score` stage can report numerical results intended for comparison with the previous baseline.

Further evaluation is required on a real, longer-running extraction job from a neighbouring topic.

The delay up to the browser's actual rendering has not yet been measured.
