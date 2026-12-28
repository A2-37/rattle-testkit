# Six ways to test a Rattle library

Pick a risk, predict which cases will catch the defect, then open the answer. You can do this part offline. With a prepared compiler, the [cookbook runner](../../cookbook.py) makes the edits in fresh packages, checks the evidence and restores the original code. The tests stay fixed.

| Risk | Technique | Run just this recipe |
| --- | --- | --- |
| One guest too many | Boundary-value analysis | `--only boundary` |
| An entire fare band is wrong | Equivalence partitioning | `--only partition` |
| An invalid order goes through | Negative testing | `--only negative` |
| An implementation breaks a promise | Contract testing | `--only contract` |
| Weak tests miss an operator change | Mutation testing | `--only mutation` |
| A fixed bug returns | Regression testing | `--only regression` |

## Run the cookbook

Start at the Testkit root on Linux or WSL2. Follow the [starter setup](../../examples/projects/README.md#prepare-a-disposable-workspace) first. It sets `LAB` and `RATTLE_DIR` and copies a trusted existing compiler into a disposable snapshot of [Rattle 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56). Keep the snapshot outside Git. Use trusted inputs only. Bazel may fetch dependencies, compile libraries and verify proofs. Allow time for cold builds.

```bash
# Start with one recipe.
python3 cookbook.py --workspace "$RATTLE_DIR" --only boundary --output "$LAB/first"

# Run all six with a fresh output directory.
python3 cookbook.py --workspace "$RATTLE_DIR" --output "$LAB/six"
```

Open `first/boundary/history.html` or `six/<recipe>/history.html` in your lab directory. Read left to right in execution order. Each phase has three uncached test attempts. The control establishes the initial behavior. The defect changes one expression. The repair restores the original bytes and runs the same tests again.

## 1. Boundary-value analysis

[Admission source and tests](../../examples/projects/admission/src/lib.rt) · `--only boundary`

The venue can hold ten people. To decide whether one more can enter, sample immediately below, at and above the cutoff. Change `inside < capacity` to `inside <= capacity`. Which assertion changes its verdict?

```rattle
assert!(can_enter(9, 10));
assert!(!can_enter(10, 10));
assert!(!can_enter(11, 10));
```

<details>
<summary>Check the boundary</summary>

Only `at_capacity` fails. At 10 the changed rule admits an eleventh guest. Both comparisons agree at 9 and 11, so testing only those values would miss the bug. Restore `<`. For a new requirement, try capacity zero and decide which neighbors can be represented by `u8`.

</details>

## 2. Equivalence partitioning

[Fares source and tests](../../examples/projects/fares/src/lib.rt) · `--only partition`

A fare depends on age in completed years. Split the byte domain into disjoint bands with one expected price per band. Choose an interior representative before testing the edges.

| Age band | Representative | Expected fare |
| --- | --- | --- |
| 0–5 | 3 | 0 |
| 6–17 | 12 | 2 |
| 18–255 | 40 | 5 |

Change the middle branch of `price` from `2` to `5`. Can the adult case still pass?

<details>
<summary>Check the fare bands</summary>

Yes. `youth` alone detects the overcharge. Restore 2 for the middle band. One passing representative cannot establish that the band starts and ends at the right ages. Add 5, 6, 17 and 18 to check the transitions separately.

</details>

## 3. Negative testing

[Order validation source and tests](../../examples/projects/orders/src/lib.rt) · `--only negative`

Orders must contain 1–12 tickets. A rejected order is a successful test when rejection is the required behavior. Remove the lower guard from `count > 0 && count <= 12`. Which invalid order slips through?

```rattle
assert!(!accepts(0));
assert!(accepts(6));
assert!(!accepts(13));
```

<details>
<summary>Check the rejection behavior</summary>

`empty_order` fails. Six still succeeds and thirteen is still refused. Restore the positive-count check. A negative integer cannot reach this `u8` function as a valid argument. Test malformed text at an input parser if the application has one.

</details>

## 4. Contract testing

[Packing source and tests](../../examples/projects/packing/src/lib.rt) · `--only contract`

Ten items fill a box. The contract and the implementation agree initially.

```rattle
#[total]
pub fn boxes(items: u8) -> u8
    ensures { result ≡ items / 10 }
{
    items / 10
}
```

Change only the body to `items / 11`. Work out the result for 10 items. Should the dashboard show a failed `exact_box` test?

<details>
<summary>Check the evidence before counting failures</summary>

No. Ten items produce 0 instead of the required 1. The verification stage fails before any runtime result exists. Read `contract/defect/diagnostics.json`. Expect `verification_failure` and no `candidate.json`. The history contains only control and repair. Restore division by 10. The stage alone cannot establish why a proof failed. In this example the input 10 independently demonstrates the mismatch.

</details>

For a second example, follow the [arithmetic exercise](RESEARCH.md). Check which inputs the caller must supply before deciding how to test a postcondition.

## 5. Mutation testing

[Gate pass source and tests](../../examples/projects/gatepass/src/lib.rt) · `--only mutation`

Entry requires a badge and a booking. Start from `badge && booking`. Substitute logical OR in one copy and equality in another. Each change starts from the original expression. A mutant is killed when the unchanged tests detect the changed behavior. Would checking only a guest with both credentials kill either mutant?

<details>
<summary>Compare both mutants with the original rule</summary>

| Credentials | Required | OR mutant | Equality mutant |
| --- | --- | --- | --- |
| Both | Admit | Admit | Admit |
| Badge only | Refuse | Admit | Refuse |
| Booking only | Refuse | Admit | Refuse |
| Neither | Refuse | Refuse | Admit |

The happy path misses both. `badge_only` and `booking_only` kill the OR mutant. `neither` kills the equality mutant. Restore `&&`. The score is 2/2 for these two selected mutants. Removing the neither case would let equality survive. This small experiment cannot establish general fault coverage.

</details>

<!-- mutation-exercise -->

## 6. Regression testing

[Pagination source and tests](../../examples/projects/pages/src/lib.rt) · `--only regression`

An index holds ten rows per page. Suppose a previous implementation dropped the final partial page. Preserve the smallest example after two full pages as a permanent test.

```rattle
assert_eq!(page_count(21), 3);
```

Reintroduce the defect by removing `+ 1` from the partial-page branch. Compare 0, 20 and 21 rows across the three phases. Which case should remain in the suite after the repair?

<details>
<summary>Read the case history</summary>

Keep `last_row_visible`. The defect returns two pages for 21 rows, hiding the last row. Zero and twenty stay correct. Restore the extra page for a nonzero remainder. Check that the failing row goes green again while both controls stay green. This regression is deliberately seeded.

</details>

After running all six, compare the saved reports without rerunning Bazel.

```bash
dir="$LAB/six/regression"
python3 compare_reports.py "$dir/control/candidate.json" "$dir/defect/candidate.json"
python3 compare_reports.py "$dir/defect/candidate.json" "$dir/repair/candidate.json"
```

Run these commands separately if your shell stops on errors. The first comparison exits **1** because the failure rate rises. The second exits **0** after the repair. Inspect `regression/history.html` to identify the affected case. Three repetitions per phase give a short history and cannot establish long-term reliability.

## How to judge a run

The cookbook returns **0** when all selected phases match, including the intentional failures. It returns **2** on an unexpected outcome, missing evidence or setup error. Check the last printed phase and its `summary.md` and `diagnostics.json` when available. A setup error, timeout or missing case list cannot count as a detected runtime defect. For stage-specific advice, see [troubleshooting](TROUBLESHOOTING.md).

The underlying [CI adapter](../../RATTLE_CI.md#identify-the-failing-stage) still returns **0** for green tests, **1** for a completed failing sample and **2** for incomplete evidence. Completed phases have JSON, HTML and JUnit output. Mutation history uses control, OR, equality, repair in that order. The contract defect has a diagnostic summary and no completed report.

Each invocation creates a fresh `cookbook_*` folder in the disposable module. It leaves staged source there for inspection. Target labels change between invocations, so compare reports within the same run. Use a fresh output directory each time. Keep build trees, paths and raw logs private.

## Live results

On WSL2 with the existing Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56` compiler and [Testkit b80b5f8](https://github.com/karthik1219/rattle-testkit/tree/b80b5f8ade8ff90e1ff46d8861a7fd78192fbff8), all 57 attempts matched the predictions. All 36 control and repair attempts passed. The deliberate changes produced 18 runtime failures and three verification failures.

| Recipe | Observed on every attempt with the change | Other cases |
| --- | --- | --- |
| Boundary | `at_capacity` failed | 2 passed |
| Partition | `youth` failed | 2 passed |
| Negative | `empty_order` failed | 2 passed |
| Contract | Verification failed | No runtime cases |
| Mutation with OR | `badge_only` and `booking_only` failed | 2 passed |
| Mutation with equality | `neither` failed | 3 passed |
| Regression | `last_row_visible` failed | 2 passed |

The runtime reports contained 153 passing and 21 failing case observations, with no skipped cases. A single target failure can contain multiple failed cases. The OR mutant accounts for the difference. The offline exercise in the HTML guide simulates case selection using the truth table.

## Adapt a recipe

Write down one rule and an expected value that you can calculate without calling the implementation. Choose a case that would fail if the rule changed and a control that would stay green. Put both in a [project of your own](../../examples/projects/README.md#how-do-i-use-my-own-tests). When the list of tests changes, give it a fresh baseline. Use the [recipe template](RECIPE.md) to share the evidence.
