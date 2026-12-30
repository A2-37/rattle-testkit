# Can 100 customers buy ten items safely?

The [shop](src/main.rt) uses the [original inventory policy](../inventory/src/lib.rt) for one-unit reservations. The shop starts with ten items. Each worker operates in the same process. A receipt records the request ID, worker, customer key, grant bit and transaction duration in nanoseconds. The driver finishes with remaining stock and an independent sales counter. Receipt output order need not match commit order.

Use a [prepared disposable module](../inventory/SETUP.md) on Linux or WSL2 and a fresh `LAB`. From the Testkit root stage inventory once if absent, then build the application with the existing compiler.

```bash
mkdir "$RATTLE_DIR/examples/inventory" &&
  cp -R examples/inventory/. "$RATTLE_DIR/examples/inventory/"
mkdir "$RATTLE_DIR/examples/reservations" &&
  cp -R examples/reservations/. "$RATTLE_DIR/examples/reservations/" &&
  (cd "$RATTLE_DIR" && bazel build //examples/reservations)
shop="$RATTLE_DIR/bazel-bin/examples/reservations/reservations"
python3 reliability.py --driver "$shop" --workers 1 --json-report "$LAB/one.json"
python3 reliability.py --driver "$shop" --workers 100 --scenario lab --json-report "$LAB/shop.json"
```

| Scenario | Deliberate change | Required observation |
| --- | --- | --- |
| atomic | Hold the lock across validation and commit | 10 granted, 90 refused, 0 remaining, 10 counted |
| stale | First wave reads stock before a barrier and commits old values | More than ten grants and a broken stock balance |
| duplicate | Replay five keys without deduplication | Ten grants with repeated keys |
| deduplicate | Commit each key at most once | Five grants, 95 refusals, five left |
| lost-count | Protect stock but increment the counter from a stale snapshot | Correct receipts and balance, incorrect counter |

The split transactions take a second barrier after writing, before any worker can try again. These are logical races even though every individual read and write takes a lock. The 100-worker stale example grants all 100 requests. With fewer workers, later requests can compete for the remaining nine items. Tests check invariants independently of worker order. A successful sample cannot exclude every other schedule.

The `lab` runs seven stages including controls and repairs. Exit 0 means every expected violation and repair matched. In single-scenario mode a violation always returns 1. Use at least two workers for the lab. One worker can mask split updates. A process deadline or driver failure cannot stand in for a detected mutation. Setup and invalid evidence return 2. The `reservations-v1` report withholds latency on invariant violations and retains aggregate evidence without request logs.
