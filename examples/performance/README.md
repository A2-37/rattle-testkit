# Measure a repeatable command

Run from the Testkit root. Use fresh output names and trusted commands. The first example measures the complete launch, check and exit of a Python process. The three public labels describe the workload, a controlled machine and the toolchain. Choose meaningful labels without personal information.

```bash
python3 benchmark.py --warmup 2 --runs 20 --case-id sum-v1 --host-id lab-a \
  --toolchain-id python-local --json-report before.json -- \
  python3 -c 'import sys; sys.exit(sum(range(10000)) != 49995000)'
```

For a verified Rattle target, [stage the even example](../even/README.md) in a prepared module. This measures the whole adapter invocation, including tool startup, Bazel, builds, verification and test execution. Test result caching is disabled. Build caches and persistent services may still warm up.

```bash
python3 benchmark.py --warmup 1 --runs 10 --case-id even-v1 --host-id lab-a \
  --toolchain-id rattle-3237c14 --rattle-dir "$RATTLE_DIR" \
  --rattle-target //examples/even:even_test --json-report even.json
```

- Each invocation starts a new child. Warmups (0–10,000) are saved separately from measured samples (1–10,000). They can warm the surrounding system. They do not preserve a child process. Use a quiet host and record conditions privately.
- `--timeout` defaults to 300 seconds per invocation, maximum 86,400. The Bazel adapter gets ten extra seconds to report the client result. A process deadline has no observed exit. A verified test timeout needs matching Bazel evidence. Other exits from ordinary commands convey no failure cause.
- JSON stores nanoseconds and sanitized statuses. The summary reports seconds, sample standard deviation and dimensionless coefficient of variation (standard deviation divided by mean). P90, P95 and P99 use the nearest rank at 10, 20 and 100 samples respectively. Below those minimums they are null. Small samples can have noisy tails.
- Throughput is total work divided by total measured time. The default unit is one invocation. Set `--units N` only when each custom command checks exactly N units of work. Verify correctness inside the command and return nonzero on any mismatch.
- Exit 0 means every invocation passed. A failure or timeout anywhere, including warmup, returns 1 and withholds statistics. Invalid setup, missing Bazel evidence or publication errors return 2. Child output is suppressed. Run a single command locally when investigating a problem.
- Reports contain public IDs and the selected Bazel label, never command arguments or raw logs. Choose labels before running. Keep reports private until reviewed. Older reliability JSON remains separate.

## Is the change actionable?

Repeat the same command with a new filename (`after.json`) on the same controlled host. Keep the input, build options, environment, toolchain, measurement plan and load comparable. Use a fresh run even if the program is unchanged. Keep the revisions in your experiment notes.

```bash
python3 compare_performance.py before.json after.json --threshold 10 --json-report comparison.json
python3 compare_performance.py before.json after.json --metric units_per_second --gate
```

Matching plans and explicit `--case-id`, `--host-id` and `--toolchain-id` are required. Labels are declarations. Testkit cannot verify identical hosts, programs or work. Compare the same workload across code revisions. Never compare the same file to itself.

The default metric is median time. P90, P95, P99 and throughput are selectable. The change is signed relative to baseline. Longer time or lower throughput beyond the threshold is a regression. Equality is within budget. Both samples need at least ten observations and a coefficient of variation at most 0.20 by default. Adjust `--min-samples` and `--max-cv` before the experiment. The percentile minimum still applies.

Advisory mode returns 0 after a valid comparison. With `--gate`, a regression returns 1 and inconclusive evidence returns 2. Invalid inputs, unhealthy samples and incompatible plans always return 2. These are policy checks, not significance tests. Rerun noisy samples under controlled conditions before making an attribution.
