# One process, many Rattle workers

Use the [disposable Linux or WSL2 workspace](../inventory/SETUP.md) and an existing compiler. Run from the Testkit root with a new output folder `LAB`. Stage only into a fresh package.

```bash
mkdir "$RATTLE_DIR/examples/workers" &&
  cp -R examples/workers/. "$RATTLE_DIR/examples/workers/" &&
  (cd "$RATTLE_DIR" && bazel build //examples/workers)
python3 concurrency.py --driver "$RATTLE_DIR/bazel-bin/examples/workers/workers" \
  --workers 1 2 4 8 16 --requests 100 --seed 11 --runs 3 --json-report "$LAB/workers.json"
```

The first level is a sequential control. Each batch starts a fresh process. The scoped Rattle threads wait together at a barrier. Worker `i` owns every request with `id % workers == i`. The seed selects values, never the operating system schedule. The [driver](src/main.rt) sums integers below each value. Testkit independently checks the triangular number, input and ownership for every ID. It accepts any completion order.

A compatible trusted driver receives worker count, request count and seed. Emit one line per request with five space-separated unsigned decimals, `id worker value answer elapsed_ns`. Inputs are `(seed + 37 * id) % 256`. Use a single process with no descendants. Only the supplied driver demonstrates Rattle threads. A Python protocol fixture exercises the collector alone.

Read the `workers-v1` report for per-worker completion and failure counts. Median, P95 and P99 are **operation** durations, excluding the output lock. The two tail estimates need 20 and 100 observations. A zero duration suppresses the timing summary. Throughput includes launch, synchronization, output and exit. The deadline wait can add polling overhead. Avoid speedup claims from small batches.

Choose up to ten distinct levels of 1–100 workers, 1–10,000 requests (at least one per worker), 1–100 trials and at most 100,000 total requests. Seeds are unsigned 32-bit integers. `--timeout` caps each child at 30 seconds by default, maximum 300. A deadline stops and reaps that child. Exit 0 requires all planned batches to pass, 1 stops at a failed batch, and 2 indicates an invalid plan, response or output. Review the report locally. It excludes child output and executable paths.
