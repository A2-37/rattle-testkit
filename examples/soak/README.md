# Endurance in one Rattle process

Can four workers continue checking inventory while sharing a process? This exercise keeps each scoped thread alive for the entire profile. Every worker checks 1,000 one-line orders against an independent balance calculation, sleeps for 100 ms and repeats. This pacing makes the run suitable for stability investigations. Use the [performance profiles](../performance/README.md) for separate batch measurements.

## Prepare and run

Use a [disposable Linux or WSL2 workspace](../inventory/SETUP.md) with the existing compiler. Stage [inventory](../inventory/README.md) under `examples/inventory` once. Use new output names under `LAB`. From the Testkit root, install this package only into an empty destination.

```bash
mkdir "$RATTLE_DIR/examples/soak" &&
  cp -R examples/soak/. "$RATTLE_DIR/examples/soak/" &&
  (cd "$RATTLE_DIR" && bazel build //examples/soak)
driver="$RATTLE_DIR/bazel-bin/examples/soak/soak"
python3 endurance.py --driver "$driver" --profile smoke --json-report "$LAB/endurance.json"
```

| Profile | Duration | Question |
| --- | --- | --- |
| smoke | 30 seconds | Do all four workers finish and report their counts? |
| short | 5 minutes | Are the intervals reasonably steady? |
| extended | 30 minutes | Does early throughput persist? |
| soak | 2 hours | Does behavior drift during sustained operation? |

For longer runs, keep the host awake and use a quiet machine. An interruption leaves no completed report. A watchdog allows at most 60 additional seconds, then stops and reaps the direct process. Run the supplied single-process [driver](src/main.rt) or a trusted compatible program without child processes. A nonzero driver exit, missing worker, deadline or incorrect balance returns 1. Invalid stream data and setup errors return 2.

## Read the evidence

Each worker emits its index, elapsed whole seconds, cumulative work and cumulative errors about once a second. The controller polls about every five seconds. All workers must report through the requested duration. The controller checks monotone counts, bounds and elapsed host time. Its `endurance-v1` report contains only numbers and fixed outcomes. Process output stays local.

- Throughput uses the additional operations received per controller interval. A partial last window can look artificially high because worker reports arrive in batches. The trend compares the mean rates in the first and last quarters of intervals lasting at least 0.9 seconds. Short runs are particularly sensitive to sampling boundaries.
- CPU utilization is the change in cumulative user and system time from Linux `/proc` divided by elapsed time between the first and last available observations. It can exceed 100%. Resident memory is sampled in KiB, so a peak between polls can be missed. Missing counters stay unavailable.
- Four consecutive strictly increasing resident memory readings warrant investigation. This heuristic cannot identify a leak. Repeat with the same inputs, monitor allocations separately and compare multiple runs.
- A full interval of at least four seconds with a flat worker count is worth checking. Missing activity can reflect scheduling, buffering or a pause. Inspect the last counts and use the [watchdog](../waitgraph/README.md) to distinguish specific wait conditions.
- The console reports observed operations, errors, error percentage and these investigation signals. A completed profile only describes this host, interval and checked workload.
