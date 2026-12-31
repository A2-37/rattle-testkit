# When two workers stop

**Always use the bounded watchdog.** The cycle scenario deliberately blocks both threads. Stage the [driver](src/main.rt) in a fresh [disposable module](../inventory/SETUP.md). Use the existing compiler, Bash and a fresh `LAB`.

```bash
mkdir "$RATTLE_DIR/examples/waitgraph" &&
  cp -R examples/waitgraph/. "$RATTLE_DIR/examples/waitgraph/" &&
  (cd "$RATTLE_DIR" && bazel build //examples/waitgraph)
observe() {
  python3 watchdog.py --driver "$RATTLE_DIR/bazel-bin/examples/waitgraph/waitgraph" \
    --scenario "$2" --json-report "$LAB/$1.json" "${@:3}"
}
observe control healthy
observe locks cycle
```

Run each command separately. The control returns 0. Each deliberate problem below should return 1. Use a different output name for repeats. Exit 2 indicates an invalid request, stream or output.

| Command | Observation | Why |
| --- | --- | --- |
| `observe locks cycle` | circular_wait | Both workers hold a different lock at a barrier and then request each other's lock |
| `observe slow one-way` | suspected_deadlock | Only one wait edge is active. The owner is deliberately slow |
| `observe still idle` | no_progress | No increasing count or completion within two seconds |
| `observe failed failure` | worker_failure | A worker explicitly reports failure |
| `observe worker idle --worker-timeout 1` | worker_deadline | The worker limit expires first |
| `observe client idle --timeout 1` | process_timeout | The parent deadline expires first |

The two-worker protocol accepts `progress ID COUNT`, `wait ID OWNER`, `resume ID`, `done ID` and `fail ID`. IDs are 0 and 1. Increasing counts and completions reset the global idle clock. A wait or resume cannot fake progress. The per-worker clock measures time since launch or that worker's last progress. A completed process requires both completion events and a successful exit. The parent kills and reaps its direct child on early termination. Use only a trusted single-process driver with no descendants.

The `progress-v1` timeline records when the parent observed each event. Only the instrumented fixture establishes the lock ownership described above. A wait cycle in reported events cannot prove permanent deadlock in arbitrary programs. Raise the idle and worker limits above ten seconds to watch the one-way scenario recover. Deadlines are capped at 300 seconds. Keep them distinct from a [Bazel test timeout](../../RATTLE_CI.md) which requires Bazel evidence.
