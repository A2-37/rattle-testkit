# Run a Rattle test suite

A suite lists project files in execution order. Pick a small check for a pull request or exercise the full cookbook. Use a trusted, disposable Linux or WSL2 workspace with an existing compiler. Follow [the setup instructions](../projects/README.md#prepare-a-disposable-workspace) first. Run from the Testkit root.

| Plan | Targets | Use it for |
| --- | --- | --- |
| [Smoke](smoke.json) | Admission and packing | Check a boundary and an arithmetic contract |
| [Regression](regression.json) | Pages and orders | Guard against a missing last row and invalid orders |
| [Contract](contract.json) | Packing and upstream halves | Exercise arithmetic in two libraries |
| [Complete](complete.json) | All six cookbook packages | Check healthy implementations without injecting defects |
| [Dependencies](dependencies.json) | Upstream halves and checked | Isolate a consumer from a test-only dependency |

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/complete.json \
  --dry-run --output "$LAB/before"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/complete.json \
  --output "$LAB/before"
```

Check `summary.md` and `suite.json` in the output directory. For each completed target open `target-<case_id>/dashboard.html`, `candidate.json`, `diagnostics.json` or `junit.xml`. The root index is published last. Discard a run missing its index for comparison purposes. Keep logs and build trees private.

## Bring your own projects

Create a JSON file with one field, such as the following file next to two [project manifests](../projects/README.md#how-do-i-use-my-own-tests).

```json
{"projects": ["cart.json", "delivery.json"]}
```

Use 1–64 relative JSON paths with forward slashes, resolved from the suite file. The suite file has a 32 KiB limit. Review all referenced files, including paths with `..`. Each manifest needs a unique explicit target, a unique public case ID (case insensitive) and the full case list for that target. One project runs at a time. Diagnostics are on automatically.

Use `--baseline "$LAB/before"` and a new output directory to compare the same projects. Both the suite index and every candidate are checked before execution. Order may change. Renamed IDs, changed targets or case sets, skipped targets and incomplete baselines require a new control. A completed sample with test failures can still be a baseline. The suite accepts saved results only. Single-target checks retain `--base-testkit`.

## Which result blocks CI?

- **0** means every target passed all three attempts.
- **1** means at least one completed target had a failure or timeout. Counts are separate per target. There is no cross-target failure rate.
- **2** takes priority when a sample is incomplete or setup, validation or reporting fails. For an incomplete build, read that target's diagnostic summary. A missing runtime sample has no rate or candidate.

By default a failed or incomplete test sample does not prevent later targets from running. Add `--fail-fast` to finish the current three attempts and mark later targets `not_run`. Configuration and output errors stop the batch. This differs from the general CLI's per-command early stop.

## How do I isolate a test-only dependency?

Read the [checked build rule](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/checked/BUILD.bazel). The normal library uses the standard library. The test build adds `halves` via `test_deps`. A successful library build alone cannot check the consumer's test dependency or the assertion that `quarter(8)` equals `halves::half(4)`.

```bash
(cd "$RATTLE_DIR" && bazel build //tests/runner/checked:checked)
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/dependencies.json \
  --output "$LAB/deps"
```

The suite runs `//tests/runner/halves:halves_test` followed by `//tests/runner/checked:checked_test`. Read `target-halves-v1/candidate.json` and `target-checked-v1/candidate.json` separately.

In **only the disposable copy** at `$RATTLE_DIR/tests/runner/checked/src/lib.rt`, change `number / 4` to `number / 5`. Leave the assertion and dependency alone. The wrong answer for eight is one. Run the next command separately and expect exit 1.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/dependencies.json \
  --baseline "$LAB/deps" --output "$LAB/changed"
```

Check that `halves` stayed green and `checked::is_two_halves` failed. A green dependency alone cannot identify the cause. Compare input assumptions and the expected result, check for missing test dependencies and distinguish runtime evidence from a failed build. Restore `number / 4` and repeat against the changed baseline.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/dependencies.json \
  --baseline "$LAB/changed" --output "$LAB/repaired"
```

**Observed on WSL2 with the existing Rattle compiler at `3237c1496bb7566637d2bacf51c67d8c984d4e56`.** The regular library build succeeded. Three attempts per phase produced the following results.

| Target | Original | Division by five | Repaired |
| --- | --- | --- | --- |
| `halves_test` | 3 passed | 3 passed | 3 passed |
| `checked_test` | 3 passed | 3 failed | 3 passed |

Only `checked::is_two_halves` failed during the change. Both other phases passed. This controlled change demonstrates a consumer defect with a healthy dependency.

## Could a retry hide an earlier failure?

The general command runner sees one exit per invocation. Bazel can retry a failed test within that invocation and report a successful exit with a `FLAKY` summary. Inspect the local Bazel summary for retries and cached results. The [Bazel flag reference](https://bazel.build/reference/command-line-reference#flag--flaky_test_attempts) explains the retry policy. In the prepared Rattle module pinned to Bazel 9.3.1, try one direct invocation.

```bash
(cd "$RATTLE_DIR" && bazel test --nocache_test_results --flaky_test_attempts=1 //tests/runner/checked:checked_test)
```

Disabling [test result caching](https://bazel.build/reference/command-line-reference#flag--cache_test_results) forces another test execution while allowing reusable compiler and build outputs. The suite uses these flags for each of three independent invocations per target. It requires one matching uncached result per invocation. Extra or conflicting results leave the sample unverified. See the [evidence rules](../../RATTLE_CI.md#read-a-verified-attempt).
