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

## Read a consolidated report

Open the root `dashboard.html` with all the subdirectories in place. The cards count targets. Each row counts attempts and links to the matching target's history or build diagnostics. The comparison column shows unsuccessful attempts over completed attempts for that target in the baseline and current sample. A dash means unavailable. A case timeout inside a failed target is still a target failure. Open its case history to distinguish them.

For CI consumers, use the root `junit.xml` once. Importing the per-target files alongside it would double-count results. Each completed attempt retains its individual cases, ignored cases and target fallback when details are unavailable. An incomplete sample adds one target-level error. A target omitted by `--fail-fast` adds one skipped record. Neither record represents an executed Rattle case. The suite exit code remains authoritative.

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

## Run smoke tests before merge and schedule full regressions

The [workflow template](rattle-suite.yml) is for a trusted private GitHub repository. It is an example outside Testkit's active workflows. It runs the smoke suite for same-repository pull requests to `main` and pushes to `main`. A daily schedule at 04:23 UTC and manual dispatch select the complete suite.

1. Pin a reviewed Testkit revision as a public submodule at `testkit/`. Copy `examples/suites/smoke.json` and `complete.json` into your own `suites/` directory. Put the corresponding packages with manifests in `projects/`. Keep the relative paths or replace them with your own. For the supplied profiles, copy all six package directories.
2. Use a disposable Linux runner labeled `rattle` with Python, Bash, Bazelisk as `bazel`, GitHub CLI and a trusted existing Rattle compiler. Set the repository variable `RATTLE_DIR` to a fresh inner module outside the checkout. Provision the module without `projects/`. The workflow creates that directory. The local starter setup already populates it, so use a separate snapshot for CI.
3. Configure the `reviewed-rattle` environment with required review before running contributions and restrict runner access to trusted workflows and users. Review code, submodules and manifests before allowing a job. Never execute untrusted changes on a privileged host.
4. Copy the template to `.github/workflows/rattle-suite.yml` on the default branch. Keep the filename for baseline lookup. Run a manual check and inspect the `rattle-complete` artifact. Extract the entire artifact to follow relative links.

A PR uses a successful `main` smoke artifact for its **exact base SHA**. If no matching run exists, the check reports a first sample. If a matching run exists but its artifact is unavailable or incompatible, investigate and regenerate the trusted baseline. Artifacts expire after seven days. The comparison is per project. A failing candidate still blocks CI even when its rate improved.

For an existing workflow, use the [composite action](../../action.yml) after staging the reviewed packages. Supply exactly one of `project` and `suite`. Suite diagnostics are automatic.

```yaml
- uses: ./testkit
  with:
    workspace: ${{ vars.RATTLE_DIR }}
    suite: suites/smoke.json
    output: ${{ runner.temp }}/results
```
