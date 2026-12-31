# Did the reservation happen?

A customer requests three of twenty items. Only the first commit should change stock. [This driver](src/main.rt) injects deterministic in-process dependency responses and keeps one delivery key for the lifetime of a trial. Each trial starts with a new shop. There is no external network or persistent database.

Use Bash in Testkit with a fresh `LAB`, a [prepared disposable module](../inventory/SETUP.md) and [inventory](../inventory/README.md) staged under `examples/inventory`. Do not overwrite a package. Build the example using the existing compiler.

```bash
mkdir "$RATTLE_DIR/examples/recovery" &&
  cp -R examples/recovery/. "$RATTLE_DIR/examples/recovery/" &&
  (cd "$RATTLE_DIR" && bazel build //examples/recovery)
driver="$RATTLE_DIR/bazel-bin/examples/recovery/recovery"
python3 fault_injection.py --driver "$driver" --json-report "$LAB/faults.json"
```

| Plan | Fault | Expected observation with three attempts available |
| --- | --- | --- |
| control | None | Stock 20 → 17 |
| delay | Delay the first response by at least 40 ms, then discard it | Second attempt commits |
| offline | Dependency unavailable | Stop after one refusal with 20 |
| invalid | Request thirteen units | Reject at the business boundary with 20 |
| duplicate | Deliver the same request twice | Return the saved result with 17 |
| interrupted | Interrupt between computing and committing | First attempt leaves 20, second commits |
| transient | Refuse the first attempt | Second attempt commits |
| exhausted | Refuse every attempt | Stop with 20 after the exact budget |
| lost-reply | Commit but lose the acknowledgement | Return the recorded result with 17 on retry |

## Shorten the budget

```bash
python3 fault_injection.py --driver "$driver" --scenario lost-reply --attempts 1 \
  --json-report "$LAB/uncertain.json"
python3 fault_injection.py --driver "$driver" --scenario lost-reply --attempts 2 \
  --json-report "$LAB/replayed.json"
```

Run separately. The first exits 1 with `commit_unconfirmed`. The simulated customer lacks a reply even though the test observes stock 17. The second exits 0. If the replay also deducted stock, the final balance would be 14 and the model would report `state_changed`.

The `faults-v1` report records a per-attempt timeline with elapsed nanoseconds, events and before/after balances. `--attempts` includes the original request, ranges from 1 to 5 and must allow two deliveries for duplicate and lab modes. Each process has a separate `--timeout`, ten seconds by default. An expired client never counts as an injected delay. Single plans exit 1 on unresolved outcomes. The default lab exits 0 only when all nine expected sequences and states match, including the intended refusals. Invalid evidence and setup errors exit 2. The evidence covers controlled exercises only.
