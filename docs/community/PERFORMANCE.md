# Performance cookbook

What got slower? Start by choosing the operation that matters to the person waiting. A developer waiting on Bazel, a user waiting on a batch and a proof author waiting on a theorem need different measurements.

| Question | Recipes | What the clock includes |
| --- | --- | --- |
| Can I detect a deliberate change? | 1–3 · Python only | New interpreter, work and exit |
| Did the test pipeline slow down? | 4 · Rattle | Testkit adapter and uncached Bazel test |
| What happens as orders increase? | 5–10 · Rattle | Checked loop inside an inventory executable |
| Which build step ran? | 11–12 · Rattle | Individual Bazel actions for one application target |

Use Bash from the Testkit root. Python 3.8+ and the standard library suffice for the first three recipes. For live work use a [prepared disposable module](../../examples/inventory/SETUP.md) on Linux or WSL2 with the existing Rattle compiler. The live examples were exercised at [Rattle 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). Keep the compiler, flags and machine fixed. Replace the sample public IDs with accurate nonpersonal labels.

```bash
umask 077
LAB=$(mktemp -d)
```

Keep this shell open. Use fresh names for every run. Write the revisions, conditions, expected result and budget in private notes **before** measuring. Never commit event streams or raw logs.

## 1. Regression testing with an injected delay

The [Python probe](../../examples/performance/probe.py) checks the same sum each time. Introduce an 80 ms sleep, remove it and repeat the control. Predict which median will be highest. This is a controlled demonstration unrelated to Rattle execution.

```bash
bench() {
  python3 benchmark.py --resources --warmup 2 --runs 20 --case-id sum-v1 \
    --host-id lab-a --toolchain-id python-local --json-report "$LAB/$1.json" -- \
    python3 examples/performance/probe.py "$2"
}
bench before control
bench changed delay
bench repaired control
python3 compare_performance.py "$LAB/before.json" "$LAB/changed.json"
python3 compare_performance.py "$LAB/before.json" "$LAB/repaired.json"
python3 performance_dashboard.py "$LAB/before.json" "$LAB/changed.json" \
  "$LAB/repaired.json" -o "$LAB/history.html"
```

Open `history.html`. The middle run should take longer. The banner compares **first and last**. Use the two pairwise commands to evaluate both the disruption and the repair. A repaired program can still miss the budget on a busy host.

The default policy requires ten measured passes each, matching plans and IDs, and a coefficient of variation (sample standard deviation divided by mean) at most 0.20 on each side. A median increase over 10% then signals regression. If the result is inconclusive, reduce competing load and repeat the whole experiment. Keep the original observations. [Comparison options](../../examples/performance/README.md#is-the-change-actionable) include throughput, percentile budgets and an opt-in CI gate. Shared CI timings are advisory.

## 2. Warm-up testing

Inspect the separate warmup and measurement arrays from recipe 1. Try zero warmups in a separate experiment. Changing the plan makes a direct gate comparison invalid.

```bash
python3 - "$LAB/before.json" <<'PY'
import json
import sys
with open(sys.argv[1], encoding="utf-8") as stream:
    report = json.load(stream)
for group in ("warmups", "samples"):
    print(group, [round(r["elapsed_ns"] / 1e6, 2) for r in report[group]], "ms")
PY
```

Expect two excluded timings and twenty measured ones. Each starts a fresh process. Earlier launches can warm filesystem caches or shared services. They cannot warm an in-process cache for the next child. A failed warmup invalidates the summary.

## 3. Memory testing

```bash
bench memory allocate
python3 performance_dashboard.py "$LAB/before.json" "$LAB/memory.json" -o "$LAB/memory.html"
```

The variant touches 16 MiB. On Linux, compare peak resident memory (KiB) and CPU time in the two rows. Return to the control to remove the allocation. The peak difference can be smaller than the buffer because launch costs contribute to the peak. Missing support shows unavailable. Fresh child peaks cannot establish a leak in a continuing process.

## 4. End-to-end benchmarking

[Install the parity project](../../examples/even/README.md) once. Use the inner module as `RATTLE_DIR`. Run two batches with the same source first to learn how variable the environment is.

```bash
for batch in a b; do
  python3 benchmark.py --warmup 1 --runs 10 --case-id even-v1 --host-id lab-a \
    --toolchain-id rattle-3237c14 --rattle-dir "$RATTLE_DIR" \
    --rattle-target //examples/even:even_test --json-report "$LAB/even-$batch.json" || break
done
python3 compare_performance.py "$LAB/even-a.json" "$LAB/even-b.json"
```

Each invocation must have matching Bazel evidence. A test timeout and a client deadline are separate outcomes. Resolve failures before discussing speed. Build caching still applies. In one WSL repeat the median fell from 842 to 616 ms but the first sample had 56% variation. The comparison was inconclusive. That is a useful control result.

## 5. Microbenchmarking a checked batch

[Stage inventory and build stockload](../../examples/performance/README.md#scale-the-inventory-example) using the existing compiler. Stop after assigning `driver` in that setup, before running its volume command. The [driver](../../examples/performance/stockload/src/main.rt) checks acceptance, discounts and remaining stock while varying the inputs.

```bash
driver="$RATTLE_DIR/bazel-bin/examples/stockload/stockload"
"$driver" 1000
profile() {
  python3 inventory_load.py --driver "$driver" --profile "$1" --resources \
    --host-id lab-a --toolchain-id rattle-3237c14 --output "$LAB/$1" &&
  python3 performance_dashboard.py --profile "$1" "$LAB/$1/"*.json -o "$LAB/$1.html"
}
```

Expect a count and positive nanoseconds. In the following profiles `work_ns` times the checked loop. `elapsed_ns` times the whole process. Dividing loop time by the order count estimates average checked cost. It cannot isolate a single function or reveal per-order tail latency.

## 6. Load testing

Run `profile load` and open `load.html` under `$LAB`. At 1,000 orders inspect the median, P95 and histogram. Each stage excludes two warmups and measures twenty batches. P99 requires at least 100. Throughput is total orders divided by total timed work. If the driver fails, fix correctness first.

## 7. Stress testing

Run `profile stress`. Step from 1,000 through 10,000 to 100,000 orders. If cost per order climbs, repeat the same stages on a quiet machine. Investigate excess work or allocations before raising any budget. For multiple workers in one process use the [reliability lab](RELIABILITY.md). These are bounded sequential batches. They do not measure concurrent users or find a server's breaking point.

## 8. Spike testing

Run `profile spike`. Compare the two 100-order stages around a single 100,000-order stage. A slower third stage is a reason to repeat and investigate shared load. Each child exits, so this cannot measure queue recovery inside a persistent service.

## 9. Endurance testing

Run `profile endurance`. Look across ten stages of 10,000 orders. Compare early and late medians, CPU time and peaks. Check whether drift persists when the machine is idle. This short repeated-process experiment cannot establish hours of stability.

## 10. Volume testing and correctness

Run `profile volume`. Read the five stages in order from 10 through 100,000 orders. Inspect throughput and variability before trusting a tiny batch. Compare the **same stage** across revisions. A larger input naturally does more work.

In a disposable copy we tightened the maximum quantity from inclusive to exclusive. Ten orders passed. The next size reached quantity twelve and failed. The run stopped with no summary for that stage. Restore the inclusive limit and rebuild just the application. Require all five healthy stages before using the new timings. The injected defect demonstrates the value of assertions in benchmarks.

## 11. Compiler performance

Use the staged inventory library from recipe 5. A fresh application package makes it more likely the selected actions will run. This builds only the example and its dependencies using the prepared toolchain. Stop if the package exists. Keep the events private, as they can include command lines and local paths.

```bash
target=//examples/proofbench:stockload
measure_build() {
  (cd "$RATTLE_DIR" && bazel build --build_event_publish_all_actions \
    --build_event_json_file="$LAB/$1-events.json" "$target") &&
  python3 action_times.py "$LAB/$1-events.json" "$target"
}
mkdir "$RATTLE_DIR/examples/proofbench" &&
  cp -R examples/performance/stockload/. "$RATTLE_DIR/examples/proofbench/" &&
  measure_build initial
```

The [action reader](../../action_times.py) selects five action types for the exact label and configuration. It requires a successful target and a completed successful build. It prints only lists of durations in nanoseconds. Look for `RattleBodies`. Other targets may also produce `RattleInterface` or `RattleObject`. An empty list means the step was unobserved. Compilation can span multiple actions.

## 12. Proof performance

Inspect `RattleTheorem` and `RattleVerdict` from recipe 11. Repeat the identical request with a new event file.

```bash
measure_build cached
```

One live example build recorded 0.737 s for bodies, 7.140 s for theorem and 13.215 s for verdict. The repeat had no selected actions. In that case the reader returns 2 even when the build passed. Check cache use, event flags and target selection. Never treat an empty list as zero time or clear a shared cache to force a result.

These are elapsed action times, including the work done within each Bazel action. Actions can overlap. Adding durations cannot recover total build time, and a verdict action is broader than proof search. The reader ignores the separate `.tests` label and dependencies. For a proof change, repeat matching builds with the same assumptions, inspect the actual proof result, and compare only actions present on both sides. A single run cannot establish a regression.

## Share a useful result

Record the operation, input size, revisions, stage, cache conditions, sample count, variation, threshold and outcome. State which clock and which host class you used. Attach reviewed summaries, never raw event streams. Preserve failed attempts and distinguish a deliberate exercise from a product defect. See the [benchmark reference](../../examples/performance/README.md) for report fields and the [workflow](../../.github/workflows/performance.yml) for a same-job Python smoke check.
