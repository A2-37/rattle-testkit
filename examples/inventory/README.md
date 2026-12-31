# Test a stock reservation from requirement to repair

A shop lets customers reserve at most twelve units per line. An empty, oversized or unavailable order leaves stock unchanged and earns no discount. Accepted orders deduct exactly the requested quantity. Quantities 1–4 earn zero percent, 5–9 earn five percent and 10–12 earn ten percent.

**QA task.** A customer orders all twelve units with twenty on hand. Predict the remaining stock and discount. Which tests would catch an accidental limit of eleven?

**Developer task.** Read [the implementation and seven tests](src/lib.rt). Identify which guarantee allows subtraction and which business rule could change while that guarantee still holds.

## Test plan and traceability

| Requirement | Technique | Case or proof | Expected observation |
| --- | --- | --- | --- |
| INV-01 · Deduct an ordinary order | Positive test | `ordinary_sale` | 20 units minus 3 leaves 17 |
| INV-02 · Reject empty or unavailable orders | Negative test | `reject_empty_and_short_stock` | Zero rejected, insufficient stock preserved, no discount |
| INV-03 · Accept at most twelve | Boundary analysis | `order_limit` | Accept 11 and 12, reject 13 |
| INV-04 · Apply price bands | Equivalence partitions | `price_bands` | 4, 5, 9 and 10 receive 0%, 5%, 5% and 10% |
| INV-05 · Allow exact depletion | Regression test | `last_unit` | Reserving one of one leaves zero |
| INV-06 · Preserve the stock balance | Property test | `inventory_balance` | 60 stock and quantity pairs check conservation or unchanged stock |
| INV-07 · Repeat a selected order | Seeded test | `seeded_sale` | A decimal seed modulo 256 selects the quantity against stock 20 |
| INV-08 · Subtract only available stock | Contract verification | `accepts` and `deduct` | Acceptance implies sufficient stock. Deduction requires it and returns the exact difference |

The balance test widens the addition to 16 bits so even a wrong byte result plus the quantity fits. The contract protects subtraction. It permits a stricter shop policy, which is why the twelve-unit requirement also needs a test. These checks cover a pure function for a single order line. Try the [concurrent shop](../reservations/README.md) for shared stock and the [recovery lab](../recovery/README.md) for retries. Persistence and payments remain outside these examples.

## Run the complete investigation

Use [a disposable Linux or WSL2 module](SETUP.md) with the existing compiler. Run from the Testkit root. The [exercise](../../inventory_lab.py) creates its own package and a new private output directory. No manual installation is needed for this command.

```bash
python3 inventory_lab.py --workspace "$RATTLE_DIR" --output "$LAB/investigation"
```

Open `$LAB/investigation/history.html`. Read the control, defect and repair from left to right. The lab changes only `quantity <= 12` to `quantity < 12` in the staged implementation. It checks every expected verdict and restores the staged source. It exits 0 when the experiment matches, including the deliberate failures. An unexpected result exits 2. Use the normal runner below for a CI gate.

### What the live run showed

The requirement predicts eight units left and a ten percent discount. The mutated library refused the order. The table records case outcomes from WSL using existing Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`.

| Phase | Target results for seeds 11, 12, 13 | Cases that failed |
| --- | --- | --- |
| Control | Pass, pass, pass | None |
| Defect | Fail, fail, fail | `order_limit` and `inventory_balance` on all three attempts. `seeded_sale` only on 12 |
| Repair | Pass, pass, pass | None |

The first failing **target** used seed 11. Automatic replay repeated 11 once and confirmed both failures. The seeded case exposed the boundary only on 12. To investigate that input directly, repeat it with `--seed 12 --fixed-seed` on the defective revision. A mixed case across different inputs does not establish flakiness.

```bash
python3 flake_analysis.py "$LAB/investigation/defect/candidate.json"
python3 compare_reports.py "$LAB/investigation/defect/candidate.json" "$LAB/investigation/repair/candidate.json"
```

The analyzer has only one observation per seed and excludes replay. The comparison shows a drop from 3/3 unsuccessful attempts to 0/3. For practice, write a defect report with the revision, stock, quantity, expected result, actual result, affected cases and repair check. Keep source paths and raw logs private.

## Run a regression suite

Stage [the parity package](../even/README.md) once if needed. Install inventory in the same disposable module. Stop if a destination already exists. The inventory test requires a seed.

```bash
mkdir "$RATTLE_DIR/examples/inventory" && cp -R examples/inventory/. "$RATTLE_DIR/examples/inventory/"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/inventory/suite.json \
  --seed 11 --replay-failure --output "$LAB/shop"
```

The [suite](suite.json) checks both manifests. The healthy live run passed three times per target. Inspect `dashboard.html` for target counts, `target-inventory-v1/dashboard.html` for cases and `junit.xml` for the consolidated test report. Expect exit 0 for healthy targets, 1 for completed test failures or timeouts and 2 for an incomplete run.

## Use the same plan in CI

The following step belongs in a trusted Linux job that has checked out Testkit, prepared the module and staged both examples as above. Supply the inner module as the job environment variable `RATTLE_DIR`. Choose a fresh output directory for each invocation.

```yaml
- name: Verify shop rules
  uses: ./
  with:
    workspace: ${{ env.RATTLE_DIR }}
    suite: examples/inventory/suite.json
    seed: '11'
    replay-failure: 'true'
    diagnose: 'true'
    output: ${{ runner.temp }}/shop-${{ github.run_id }}-${{ github.run_attempt }}
```

Keep the action's exit status. Use the [suite reporting guide](../suites/README.md) to consume artifacts. For suspected timing or contamination problems, follow [the isolation controls](../isolation/README.md) and [deadline diagnostics](../../RATTLE_CI.md#bazel-client-deadlines). Do not execute untrusted pull request code on a host with access to credentials.
