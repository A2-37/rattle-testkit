# Reproduce a failing input

A test can pass, fail and pass again simply because it saw different inputs. Keep the input seed beside the original result and check it again before diagnosing intermittent behavior.

## Start without a compiler

From the Testkit root, run this Python example with a new report path. The cooperating child exits 7 only when the input is twelve. The overall command intentionally exits 1.

```bash
python3 testkit.py --seed 11 --runs 3 --replay-failure --json-report orders.json -- \
  python3 -c 'import os, sys; sys.exit(7 if os.environ["TESTKIT_SEED"] == "12" else 0)'
```

The child receives the decimal starting seed plus the zero-based attempt index. The main sample sees 11, 12 and 13. Testkit repeats the **first nonzero seed once** at the end, including after `--fail-fast`. A passing replay cannot undo a failure. The replay is separate from `runs`, totals, percentages and JUnit. Compare exit codes, then inspect local diagnostics before claiming the same cause. A command launch failure still returns 2.

To investigate one input, use `--seed 12 --fixed-seed --runs 3` with the same command. To replay the original sequence, repeat the original command with a fresh filename. Keep the command, source revision, generator version and environment under your control. Reports contain no executable replay instructions.

## Try the Rattle test

Use [the prepared disposable module](../projects/README.md#prepare-a-disposable-workspace) outside Git with the existing Rattle compiler. Run in Bash from the Testkit root. Keep the local console output private.

```bash
mkdir "$RATTLE_DIR/seeded" && cp -R examples/seeded/. "$RATTLE_DIR/seeded/"
check_seed() {
  python3 testkit.py --seed 11 --runs 3 --replay-failure --case-id order-v1 \
    --rattle-dir "$RATTLE_DIR" --rattle-target //seeded:seeded_test \
    --json-report "$LAB/$1.json"
}
check_seed before
```

In the disposable `$RATTLE_DIR/seeded/src/lib.rt` change just `count <= 12` to `count < 12`. Keep the test unchanged. Run `check_seed changed` separately and expect exit 1. Restore the inclusive comparison and run the following.

```bash
check_seed restored
python3 dashboard.py "$LAB/before.json" "$LAB/changed.json" "$LAB/restored.json" -o "$LAB/seeds.html"
```

The [test](src/lib.rt) reads the seed from its environment and maps it to a byte modulo 256. In the live WSL exercise on Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, the control and repair passed all three inputs. In both faulty batches, twelve was rejected, the replay returned 3 and the two other inputs passed. The two faulty reports matched byte for byte without timings. An exit code alone does not identify a Bazel timeout.

## What the seed controls

- Use public unsigned 32-bit values. The full sequence must fit. A fixed plan may repeat the maximum value. Seed options require a real command. Preview with `--dry-run`.
- For custom commands, Testkit sets `TESTKIT_SEED` on the child only. The command must read it and choose its inputs deterministically. With `--attempt-dir` the replay gets fresh scratch space.
- For `--rattle-target`, Testkit passes the value explicitly with `--test_env=TESTKIT_SEED=N` and disables cached test results and inner retries. A custom Bazel command after `--` must forward the variable itself, for example with `--test_env=TESTKIT_SEED`. A seed cannot force a third-party tool to consume it.
- JSON records `seed_mode` and a seed per run. Comparisons require matching modes and starting seeds. Sequence plans also require equal requested lengths. Historical unseeded reports still work together. For verified project and suite evidence use [seeded CI](../../RATTLE_CI.md#repeat-a-failing-input-in-ci). Keep command reports separate.
