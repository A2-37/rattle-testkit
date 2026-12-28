# Test a Rattle library with Testkit

Start with **[admission](admission/src/lib.rt)** to catch a boundary bug at runtime. Choose **[packing](packing/src/lib.rt)** to see how a contract can reject a build before tests run. Each library has its own Bazel package, tests and public case list. Both use the same runner.

The [six testing techniques](../../docs/community/TECHNIQUES.md) use these two projects plus fares, orders, gate passes and pagination. After setup, `cookbook.py` stages its own copies from Testkit and checks each deliberate change and repair automatically.

## Prepare a disposable workspace

Use a trusted Linux or WSL2 development machine with Python 3.8+, Git, Bash, tar, Bazelisk available as `bazel` and the existing compiler for [Rattle 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). Use trusted code only. Rattle is a research preview. See [upstream limitations](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md#security-considerations).

Run from the Testkit root. Replace the first path with the **outer** clone. The script requires the pinned commit in Git and a matching executable at `rattle/build/rattle`. Confirm the compiler's origin yourself. The script checks presence and permissions only.

```bash
export UPSTREAM=/path/to/rattle-clone
export LAB="$(mktemp -d)"
bash examples/projects/prepare.sh "$UPSTREAM" "$LAB/source"
export RATTLE_DIR="$LAB/source/rattle"
```

[Preparation](prepare.sh) exports a fresh source snapshot, copies the executable and stages all six packages for the [test suites](../suites/README.md). It refuses an existing destination. Work on the disposable copies below. Bazel may download dependencies and build or verify libraries and harnesses. A cold cache can take considerable time and memory. No bootstrap command is needed. Keep the entire lab private.

## How do I catch an off-by-one error?

An event admits a guest when occupancy is **below** capacity. The three tests cover one place left, exactly full and already over capacity. Keep the same tests throughout.

```bash
check_admission() {
  python3 rattle_ci.py --workspace "$RATTLE_DIR" \
    --project examples/projects/admission/testkit.json "$@"
}
check_admission --output "$LAB/before"
```

In `$RATTLE_DIR/projects/admission/src/lib.rt`, change just `inside < capacity` to `inside <= capacity`. Run the next command separately. It should exit **1**.

```bash
check_admission --baseline "$LAB/before/candidate.json" --output "$LAB/changed"
```

Open `changed/dashboard.html` under the lab folder. Look for the first red row in **Project case history**. A green target without case evidence cannot confirm the controls. Restore the original comparison and run the following.

```bash
check_admission --baseline "$LAB/changed/candidate.json" --output "$LAB/restored"
python3 dashboard.py "$LAB/before/candidate.json" "$LAB/changed/candidate.json" \
  "$LAB/restored/candidate.json" -o "$LAB/history.html"
```

| Expected across three attempts per phase | Original | Changed | Restored |
| --- | --- | --- | --- |
| Last place | 3 pass | 3 pass | 3 pass |
| At capacity | 3 pass | 3 fail | 3 pass |
| Over capacity | 3 pass | 3 pass | 3 pass |

## What does a rejected contract look like?

The packing library counts full boxes of ten. Its postcondition specifies division by ten for every byte-sized order. The runtime tests sample 9, 10 and 255 items. Read [the function and its tests](packing/src/lib.rt) side by side.

```bash
check_packing() {
  python3 rattle_ci.py --workspace "$RATTLE_DIR" \
    --project examples/projects/packing/testkit.json "$@"
}
check_packing --output "$LAB/packing"
```

Edit **only the function body** in `$RATTLE_DIR/projects/packing/src/lib.rt` to divide by 11. Leave the contract unchanged. For 10 items the new code yields zero boxes while the contract requires one.

```bash
check_packing --output "$LAB/rejected"
```

Expect exit **2** and no completed sample. Inspect the local compiler diagnostic for the unsatisfied return obligation. A missing dependency can also give exit 2. Check the diagnostic before calling this a contract rejection. Restore division by ten and run `check_packing --output "$LAB/packing-restored"`. A Testkit pass records Bazel's verdict. Testkit does not independently certify proofs.

## How do I use my own tests?

1. Start from either package's `BUILD.bazel`, `proofs/` and `src/`. Use a new package name in your own prepared workspace. These examples load the rules from the inner Rattle module. A standalone external Bazel module needs its own dependency setup and rule labels.
2. Copy [a project file](admission/testkit.json). Choose a public case ID, one explicit local Bazel test target and the complete set of public names from your trusted runner. Keep names stable across revisions. Change the ID when the behavior under comparison changes.
3. Run `python3 rattle_ci.py --workspace "$RATTLE_DIR" --project path/to/testkit.json --output new-results`. Use a fresh directory. Add `--baseline path/to/candidate.json` for a comparison. No Python changes are needed.

```json
{
  "case_id": "admission-v1",
  "target": "//projects/admission:admission_test",
  "case_names": ["admission::last_place", "admission::at_capacity", "admission::over_capacity"]
}
```

Only these three fields are accepted. Use 1–64 ASCII characters for the ID, starting with a letter or digit and continuing with letters, digits, dots, underscores or hyphens. Use a local `//package:test` label up to 256 characters with letters, digits, underscores and hyphens in each component. List 1–128 unique names up to 160 characters each, made of ASCII identifiers separated by `::`. Maximum file size is 32 KiB. Names, target and ID are public. Never put secrets in them.

## How do I tell which stage failed?

Add `--diagnose` to `check_admission` or `check_packing` when running the exercises above. Use a new output directory. The changed boundary produces `runtime_failure` with case evidence. The failed packing theorem produces `verification_failure` with no completed sample. See [diagnostic categories and limits](../../RATTLE_CI.md#identify-the-failing-stage).

## What does the report prove?

- **0** means all three uncached target attempts passed. **1** means completed evidence includes a target failure or timeout. **2** means setup, evidence or reporting failed. Check stderr and local Bazel diagnostics.
- The candidate JSON records each verified target verdict. Project `case_results` values are `pass`, `fail`, `ignored` or `timeout`. A runner's explicit timed-out case can sit inside a failed target. A Bazel target timeout has no verified case list. A collector timeout produces no completed sample.
- The parser requires the pinned runner format, a fresh matching local log up to 64 KiB, exact names and consistent totals. Extra output, missing cases or stale logs give `null` and **N/A**. No case result is inferred. This leaves the target verdict intact. Review availability before claiming case coverage.
- `junit.xml` has one suite per candidate attempt. Ignored cases are skipped. When details are absent, only the target appears. Use the HTML and Markdown for comparison. JSON comparisons require the same ID, target and case set, irrespective of list order. Prior stack and memory reports still work in their original modes.
- Local Bazel output can contain sensitive material. Share reviewed report fields only. Do not upload the source snapshot, compiler, raw logs or build events.

## How do I run this in CI?

The [composite action](../../action.yml) uses the same command on a prepared Linux host. Pin a reviewed Testkit commit. The action suppresses console diagnostics, writes the job summary and preserves the CLI exit status. Reproduce privately for raw diagnostics.

```yaml
- uses: karthik1219/rattle-testkit@REPLACE_WITH_REVIEWED_COMMIT_SHA
  with:
    diagnose: 'true'
    workspace: ${{ vars.RATTLE_DIR }}
    project: projects/admission/testkit.json
    output: ${{ runner.temp }}/report
```

For a complete reusable workflow, copy [check-project.yml](check-project.yml) to `.github/workflows/` in a trusted private project. It assumes a pinned public Testkit submodule at `testkit/`, a fresh prepared inner module outside the checkout at the repository variable `RATTLE_DIR`, and an isolated ephemeral Linux runner labeled `rattle`. The package must be absent in that module. The staging step creates it. Restrict access to reviewed code. Never run untrusted forks on this host. Testkit's own public checks do not register or trigger this runner.

```yaml
name: Check admission
on: workflow_dispatch
permissions:
  contents: read
jobs:
  admission:
    uses: ./.github/workflows/check-project.yml
    with:
      project: admission
      package: projects/admission
```

## Contribute a recipe

Include the Rattle revision, a small independent package, an explicit case list, a working control, one deliberate defect and the repair. State the expected build and runtime outcomes separately. Label simulations and record which checks ran live. See [contributing](../../CONTRIBUTING.md).
