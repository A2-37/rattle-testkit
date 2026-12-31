# Measure a repeatable command

For a guided exercise with a deliberate delay and a repair, follow the [performance cookbook](../../docs/community/PERFORMANCE.md). It also covers measuring compiler and proof actions separately.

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

## Scale the inventory example

Use the [prepared disposable module](../inventory/SETUP.md) on Linux or WSL. From the Testkit root stage [inventory](../inventory/src/lib.rt) if needed. Use fresh directories. Check an existing copy before reusing it. The following builds an application with the existing compiler.

```bash
mkdir "$RATTLE_DIR/examples/inventory" && cp -R examples/inventory/. "$RATTLE_DIR/examples/inventory/"
mkdir "$RATTLE_DIR/examples/stockload" && cp -R examples/performance/stockload/. "$RATTLE_DIR/examples/stockload/"
(cd "$RATTLE_DIR" && bazel build //examples/stockload)
driver="$RATTLE_DIR/bazel-bin/examples/stockload/stockload"
python3 inventory_load.py --driver "$driver" --profile volume --host-id lab-a \
  --toolchain-id rattle-3237c14 --output "$LAB/volume"
```

| Profile | Sequence of orders per invocation | Question |
| --- | --- | --- |
| load | 1,000 | How variable is a representative batch? |
| stress | 1,000 → 10,000 → 100,000 | Does cost per order rise as work increases? |
| spike | 100 → 100,000 → 100 | Does the small batch recover after a burst? |
| endurance | Ten stages of 10,000 | Does repeated batch time drift? |
| volume | 10 → 100 → 1,000 → 10,000 → 100,000 | Where does fixed overhead dominate? |

Each stage defaults to two warmups and twenty measured fresh processes. The entire profile is limited to 2,000 invocations. Stage IDs include their position. Compare equivalent stages across runs. Preserve the original order for a scaling plot.

The [Rattle driver](stockload/src/main.rt) varies stock between 6 and 20, cycles quantities from 0 to 15, and checks acceptance, conservation of stock and discount on every order. `work_ns` measures the loop including these checks using a monotonic clock inside the program. This is the basis of the reported batch times and orders per second. `elapsed_ns` separately records the whole process. Very small batches can be dominated by timer overhead.

Use only the trusted driver. Its single output line contains the requested count and positive elapsed nanoseconds. Failed stages have no performance summary and stop the profile. A missing or invalid response exits 2. Only consider a profile complete when every stage succeeds. These are sequential workloads on a pure library. They cannot establish concurrent capacity, service latency or a long-running process's memory behavior.

For concurrent workloads and stability over time, run the [reliability exercise](../../docs/community/RELIABILITY.md).

## Measure CPU and peak resident memory

Add `--resources` to a custom command or the inventory driver. Linux and WSL2 with `wait4` record per-child user and system CPU seconds and peak resident set size (KiB). Other hosts explicitly report unavailable and still measure time. The instrumentation setting is part of compatibility.

```bash
python3 benchmark.py --resources --warmup 1 --runs 10 --json-report cpu.json -- \
  python3 -c 'import sys; data=bytearray(8000000); sys.exit(sum(data)!=0)'
```

CPU percent is total measured CPU time divided by total measured whole-process wall time, multiplied by 100. Multiple threads can exceed 100%. Peak memory is the maximum reported child RSS. Growth is the last minus first measured peak. A missing peak leaves the aggregate unavailable. Warmups remain separate.

The OS can include launcher overhead and accounting for descendants waited on by the child. Very short commands are sensitive to timer resolution and process launch costs. On Linux without a usable PID file descriptor the wait can add about a millisecond of polling latency. Repeated child peaks cannot establish a memory leak in a persistent service. No host-wide monitoring is performed. The verified Bazel mode refuses resource tracking because a shared server is outside the measured process.

## Read an offline report

Pass one benchmark, an oldest-first series of comparable runs or a complete load profile. The output is a self-contained HTML file. For a history, compare the first and last median under the default policy. For a profile, compare the shape of the ordered workloads. The histogram always describes the latest measured samples.

```bash
python3 performance_dashboard.py before.json after.json -o history.html --summary history.md
python3 performance_dashboard.py --profile volume "$LAB/volume/"*.json -o volume.html
```

The [performance workflow](../../.github/workflows/performance.yml) runs on pull requests, pushes to main, manual dispatch and Tuesdays at 07:17 UTC. It validates two Python batches at the same revision within a single job. A noisy or slow measurement is advisory. A broken command, invalid report or failed export still fails the job. The job publishes only the named smoke reports. Never compare its `same-job` labels across hosted runners or present those timings as Rattle evidence.
