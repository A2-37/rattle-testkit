# Reliability cookbook

Can 100 customers buy the same ten items? What if the reply is lost after an order commits? Use the evidence from each stage to decide what to fix.

## Try the investigation in Python

From the Testkit root, use Python 3.8+ and a fresh folder. No network, compiler or browser service is required.

```bash
python3 reliability_lab.py --demo --output review
```

Open `review/index.html`. Choose **Inventory integrity**. The control, deliberate defect and repair all show a match. Only two of those three are safe. In the stale stage the stock balance and the number of receipts disagree. The lab expects to catch this violation. Open **Recovery timeline** and find the attempt where the customer cannot tell whether a reservation succeeded.

All five demo reports use synthetic observations. [The hosted check](../../.github/workflows/reliability.yml) includes a real 30-second Python process emitting simulated progress. The [demo implementation](../../reliability_lab.py) labels the evidence and the dashboard keeps it separate from unmarked driver reports.

## Run the live lab

The Rattle examples were exercised with [revision 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) and the existing compiler in WSL2. Follow [setup](../../examples/inventory/SETUP.md) first. In Bash set `RATTLE_DIR` to the absolute path of a **disposable** prepared inner module. Run from the Testkit root. These commands expect new package directories and deliberately stop on a collision. If you already installed a package, check it against the current source before reusing it.

```bash
umask 077
LAB=$(mktemp -d)
stage_lab() {
  for name in inventory workers reservations waitgraph recovery soak permits; do
    dest="$RATTLE_DIR/examples/$name"
    mkdir "$dest" && cp -R "examples/$name/." "$dest/" || return 1
  done
  (cd "$RATTLE_DIR" && bazel build //examples/workers //examples/reservations \
    //examples/waitgraph //examples/recovery //examples/soak)
}
stage_lab
```

Continue only after a successful build. Keep this shell and use a fresh `LAB` each time. The [live walkthrough](../../reliability_lab.py) starts a separate process per scenario. Each threaded scenario uses workers inside that process. The last stage keeps one process alive for 30 seconds.

```bash
BIN="$RATTLE_DIR/bazel-bin/examples"
python3 reliability_lab.py --driver-root "$BIN" --output "$LAB/live"
```

Expect `Driver exercise matched`. Open `$LAB/live/index.html` and follow the recipes. An incomplete exercise preserves the files already written. Inspect the earliest failing stage before rerunning. Never execute a driver from an untrusted report. These tools run trusted, single-process fixtures with no descendants. They do not sandbox arbitrary code.

## 1. Concurrency • Does each request have one owner?

Start at **Worker scaling**. Expand **Per-worker outcomes**. Every trial checks 100 operations and each request belongs to exactly one worker. With four workers expect 25 each. With eight workers expect four workers with 13 and four with 12. A missing or duplicate receipt invalidates the sample. The [worker driver](../../examples/workers/src/main.rt) is also a template for a new library.

## 2. Synchronization • Did the workers start together?

Read the [Rattle barrier and lock definitions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/library/std/src/sync.rt) and the [scoped thread example](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/library/sync/src/main.rt#L113-L138). In our driver each worker reaches a barrier before its loop. The barrier controls readiness. The scheduler chooses which worker proceeds first. Change the seed to vary the inputs, keeping the oracle independent.

```bash
python3 concurrency.py --driver "$BIN/workers/workers" --workers 1 2 4 8 16 \
  --seed 42 --runs 3 --json-report "$LAB/workers-42.json"
```

## 3. Contention • When does more parallelism stop helping?

The walkthrough measures two batches at the same revision. Compare like worker counts across trials. The rate includes startup and serialized output. P50, P95 and P99 measure individual operations. Tail estimates need 20 and 100 observations respectively. Small workloads can be dominated by startup. Repeat with more requests before attributing a slowdown to contention.

```bash
for sample in before after; do
  python3 concurrency.py --driver "$BIN/workers/workers" --requests 2000 --runs 3 \
    --json-report "$LAB/$sample.json" || break
done
python3 reliability_dashboard.py "$LAB/after.json" --baseline "$LAB/before.json" \
  -o "$LAB/scaling.html"
```

Keep code, host, load, toolchain and build options in your experiment notes. The reader checks the plan, seed and timing availability. The change column is descriptive. For budget decisions see the [performance cookbook](PERFORMANCE.md).

## 4. Logical races • Did both clients spend the same item?

```bash
python3 reliability.py --driver "$BIN/reservations/reservations" \
  --workers 100 --scenario stale --json-report "$LAB/stale.json"
```

Expect exit 1. The deliberate defect separates the availability check from the write. A barrier makes every first request observe ten units. In the 100-worker exercise all 100 requests got a grant and the last write left nine units. Individual mutex acquisitions do not make a split transaction atomic. Run the same command with `--scenario atomic` and a new output path. Expect ten grants, ninety refusals and zero left. The [seven-stage lab](../../examples/reservations/README.md) also breaks a sales counter while preserving the stock balance.

## 5. Deadlocks • Is there a circular wait?

The walkthrough brackets the **cycle** report with healthy controls. In the [fixture](../../examples/waitgraph/src/main.rt), each worker holds a different lock. The barrier ensures both locks are held before either request for the other lock. Inspect the two opposing edges. Only this instrumented scenario supplies the ownership evidence. Never launch the blocking fixture outside its supervisor.

```bash
python3 watchdog.py --driver "$BIN/waitgraph/waitgraph" --scenario one-way \
  --json-report "$LAB/wait.json"
```

The default idle deadline expires with a single wait edge and exit 1. Repeat with `--idle 13 --worker-timeout 13` and a fresh output. The slow owner releases its lock after ten seconds and both finish. See the [watchdog recipes](../../examples/waitgraph/README.md) for worker failure, missing progress, worker deadlines and process timeout. None of these observations alone establishes a Bazel test timeout.

## 6. Fault injection • Did the fault happen at the intended step?

Open **Recovery timeline**. The delay exercise pauses for at least 40 ms and discards the first reply before committing. The offline dependency refuses immediately. The invalid order asks for thirteen units and stops. A process that times out before reporting the fault cannot satisfy the exercise. Review the [driver](../../examples/recovery/src/main.rt) before adapting any plan.

## 7. Retries • Did the client stop at the budget?

```bash
python3 fault_injection.py --driver "$BIN/recovery/recovery" --scenario exhausted \
  --attempts 2 --json-report "$LAB/retries.json"
```

Expect two refusals, exit 1, stock twenty and `budget_exhausted`. The original request counts toward the limit. Repeat with `transient` and a fresh output. Only the second attempt should commit. A known terminal error must stop immediately.

## 8. Recovery • What happens between calculation and commit?

Choose `interrupted` in the [fault lab](../../examples/recovery/README.md). Check the first before/after pair. Both balances must be twenty. The next attempt commits to seventeen. Model this as an interruption within the process. Durable recovery after a process or machine crash needs a separate storage exercise.

## 9. Idempotency • Can we send the same key twice?

Compare `duplicate` with `lost-reply`. In the latter the first attempt already committed, although the customer saw no acknowledgement. With one attempt the driver reports `commit_unconfirmed`. With two, the replay returns the saved result and the balance stays seventeen. The separate shop exercise repeats five keys across a hundred attempts. Exactly five reservations should succeed with deduplication enabled.

## 10. Endurance • Are workers still doing useful work?

```bash
python3 endurance.py --driver "$BIN/soak/soak" --profile short \
  --json-report "$LAB/short.json"
python3 reliability_dashboard.py "$LAB/short.json" -o "$LAB/short.html"
```

Expect four increasing counters and no incorrect inventory balances. Compare CPU utilization, throughput and resident memory. Four rising memory readings are a signal to investigate. Look for repeated growth in a longer controlled run before attributing a cause. The [profile guide](../../examples/soak/README.md) explains timing boundaries, missing measurements and the two-hour soak.

## 11. Resource exhaustion • Can a full pool recover?

Use a [three-slot pool](../../examples/permits/src/lib.rt) to reach the boundary safely. The fourth request is denied. Releasing one slot permits one more acquisition. Returning a slot to a full pool must also fail.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --project examples/permits/testkit.json \
  --output "$LAB/permits"
```

In a disposable copy, change `free >= 3` in `release` to `free > 3`. Expect only `reject_over_release` to fail. Restore the inclusive guard and run again with a new destination. The example models a logical capacity limit without exhausting host memory or file descriptors.

## 12. Resilience • What can we tell a teammate?

```bash
python3 reliability_dashboard.py "$LAB/live/shop.json" "$LAB/live/cycle.json" \
  "$LAB/live/repair.json" "$LAB/live/faults.json" -o "$LAB/incident.html"
```

Explain one observed violation, the control that rules out a setup issue and the exact repair that restored the invariant. Retain the command, source revision, expected outcomes, budgets and reviewed report. Never send raw event streams or private paths. Include the worker count and the schedule constraints. A seed can recover inputs but cannot replay an arbitrary thread schedule.

## Bring your own example

Start with a [worker protocol](../../examples/workers/README.md) or [new recipe](RECIPE.md). Choose an invariant your application owns. Add an independent check, a deliberate mutation and a repair. Keep your evidence label explicit. The [reader](../../reliability_reports.py) accepts the five versioned reliability formats. It checks report consistency. Verify the executable separately. Use the [original dashboard](../../dashboard.py) for existing test reports and the [performance dashboard](../../performance_dashboard.py) for benchmarks.
