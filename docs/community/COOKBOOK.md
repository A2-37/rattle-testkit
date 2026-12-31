# Testing cookbook

Choose a question, then check the expected observation before running the example. Run commands from the Testkit root and use a fresh output name each time. **Offline** recipes need Python 3.8+ and a checkout. **Live** recipes need a prepared Linux or WSL2 host. The [six worked recipes](TECHNIQUES.md) let you predict a result offline, then run the control, deliberate change and repair with a single command.

| How do I… | Start here | What to look for | Evidence |
| --- | --- | --- | --- |
| Check compiler compatibility or plan a version migration | [Environment and baseline](COMPATIBILITY.md) | Separate source declarations from binary identity | Saved JSON or live Rattle |
| Check negative compilation and diagnostic regressions | [Twenty invalid programs](COMPATIBILITY.md) | Require the intended error and a passing repair | Python fixtures or live Rattle |
| Detect proof regressions under stronger and weaker contracts | [Packing obligations](COMPATIBILITY.md) | Compare accepted proofs with boundary test failures | Synthetic tour or live Rattle |
| Compare interpreter, native code and optimization modes | [Differential testing](COMPATIBILITY.md) | Five agreeing modes can still miss the model | Synthetic tour or live Rattle |
| Reduce a metamorphic failure | [Automatic reduction and replay](COMPATIBILITY.md) | Preserve the exact violated relations | Python fixtures or live Rattle |
| Test concurrency and contention | [Synchronized Rattle threads](RELIABILITY.md) | Check work ownership across worker counts | Live · Rattle |
| Reproduce a logical race | [Reservation control, defect and repair](RELIABILITY.md) | Ten items cannot satisfy 100 customers | Python simulation or live Rattle |
| Identify a circular wait | [Progress and deadlock evidence](RELIABILITY.md) | A deadline alone cannot establish a cycle | Python simulation or live Rattle |
| Test a retry after a lost reply | [Reliability and fault injection](RELIABILITY.md) | One commit survives duplicate delivery | Python simulation or live Rattle |
| Check resource exhaustion and endurance | [Bounded permits and persistent workers](RELIABILITY.md) | Compare exact capacity and progress over time | Live · Rattle |
| Detect a performance regression | [Python timing and memory lab](PERFORMANCE.md) | Warm up, inject a delay, remove it and check variability | Python · offline |
| Measure end-to-end test time | [Benchmark a verified Bazel target](PERFORMANCE.md) | Compare two batches on the same host | Live · Rattle |
| Try microbenchmarking, load, stress, spike, endurance and volume tests | [Checked inventory batches](PERFORMANCE.md) | Measure a loop separately from process startup | Live · Rattle |
| Separate compiler and proof performance | [Inspect application build actions](PERFORMANCE.md) | Check which actions ran before interpreting missing durations | Live · Rattle |
| Investigate a stock reservation defect | [Inventory requirements and repair](../../examples/inventory/README.md) | Check the exact failed cases before accepting a repair | Live · Rattle |
| Replay a verified CI failure | [Project and suite seeds](../../RATTLE_CI.md#repeat-a-failing-input-in-ci) | Check replay separately from the three original attempts | Live · Rattle |
| Bound a hung command | [Client deadlines](../../README.md#bound-a-hung-command) | An expired child has no observed exit code | Python or live Rattle |
| Save a failed attempt locally | [Private logs](../../README.md#keep-only-unsuccessful-output) | Inspect one bounded file, keep it out of the report | Python · offline |
| Isolate shared files or environment | [State leak exercise](../../examples/isolation/README.md) | Compare fresh processes with fresh working folders | Python or live Rattle |
| Apply boundary-value analysis | [Admission](TECHNIQUES.md) · `--only boundary` | Check one below, exactly at and one above capacity | Live · Rattle |
| Use equivalence partitioning | [Fares](TECHNIQUES.md) · `--only partition` | Select one age from each fare band | Live · Rattle |
| Practice negative testing | [Orders](TECHNIQUES.md) · `--only negative` | Reject zero and oversized orders | Live · Rattle |
| Try contract testing | [Packing](TECHNIQUES.md) · `--only contract` | Identify a broken return obligation | Live · Rattle |
| Measure mutation testing results | [Gate passes](TECHNIQUES.md) · `--only mutation` | Find the credentials that kill each mutant | Live · Rattle |
| Automate regression testing | [Pagination](TECHNIQUES.md) · `--only regression` | Protect the first row of a new page | Live · Rattle |
| Repeat a randomized input | [Seed plans](../../examples/seeded/README.md) · `--seed 11 --runs 3` | Record 11, 12 and 13 beside their exit codes | Python or live Rattle |
| Reproduce a failure automatically | [Replay once](../../examples/seeded/README.md) · `--replay-failure` | Repeat only the first unsuccessful input outside the original totals | Python or live Rattle |
| Check a property over generated inputs | [Byte models](../../examples/properties/README.md) · `--size 256` | Check all possible byte values against independent specifications | Live · Rattle |
| Compare mutation scores | [Nine changes](../../examples/properties/README.md) | See why a 32-input sample can miss row 201 | Live · Rattle |
| Investigate a possible flaky test | [Intermittent results](../../examples/intermittent/README.md) | Compare repeated observations of the same seed and separate cases from target verdicts | Offline · saved JSON |
| Find the failing case | [Replay the six stack attempts](README.md) | Only dynamic dispatch fails in the middle pair | Recorded · offline |
| Reproduce a regression with a control | [Evidence lab 3](LABS.md) | The Python stack removes the wrong item. Both control and repair pass | Python · offline |
| Distinguish failure, timeout and recovery | [Try a timeout report](../../RATTLE_CI.md#try-a-timeout-report-offline) | Two reports have equal rates. Only one has a verified-outcome field on every run | Synthetic · offline |
| Read a legacy baseline | [Evidence lab 1](LABS.md) | Keep aggregate counts. Exit 3 alone gives no cause | Synthetic · offline |
| Interpret ignored cases and expected panics | [Evidence lab 2](LABS.md) | An expected panic can pass. An ignored test adds no executed pass | Upstream fixtures · offline |
| Catch a boundary defect | [Admission walkthrough](../../examples/projects/README.md#how-do-i-catch-an-off-by-one-error) | Exactly full is the only failing input | Live · Rattle |
| Investigate a rejected proof obligation | [Packing walkthrough](../../examples/projects/README.md#what-does-a-rejected-contract-look-like) | The altered function violates its return contract before tests run | Live · Rattle |
| Run a full regression suite | [Five suite profiles](../../examples/suites/README.md) | Review counts per target, then open the affected case history | Live · Rattle |
| Isolate a test-only dependency | [Halves and checked](../../examples/suites/README.md#how-do-i-isolate-a-test-only-dependency) | The consumer can fail while its dependency passes | Live · Rattle |
| Bring my own library | [Declare a project](../../examples/projects/README.md#how-do-i-use-my-own-tests) | Check one target and its entire public list of cases | Prepared host |
| Compare revisions | [Use a saved baseline](../../RATTLE_CI.md#use-an-existing-linux-or-wsl2-build) | Check identity first. Compare under the same conditions | Prepared host |
| Report to CI with JUnit | [Composite action and workflow](../../examples/projects/README.md#how-do-i-run-this-in-ci) | Each candidate attempt produces one suite. Missing detail falls back to the target | Prepared host |
| Distinguish setup, compilation, contract verification and runtime failure | [Evidence lab 5](LABS.md) | Enable `--diagnose` and compare structured evidence for each stage | Live · Rattle |
| Diagnose a missing result | [Troubleshooting](TROUBLESHOOTING.md) | Identify which layer produced evidence and where it stopped | Any host |

## A reservation fails on the last allowed unit

A shop accepts between one and twelve units when stock is available. A developer changes `quantity <= 12` to `quantity < 12`. Predict the result at stock 20 for orders 11, 12 and 13. Which rule still prevents subtracting more than the available stock?

| Check | Seed 11 | Seed 12 | Seed 13 |
| --- | --- | --- | --- |
| Order boundary | Fail | Fail | Fail |
| Stock balance over 60 pairs | Fail | Fail | Fail |
| One order chosen by seed | Pass | Fail | Pass |
| Ordinary sale, rejected orders, price bands and last unit | Pass | Pass | Pass |

These are [live results from the deliberate change](../../examples/inventory/README.md). The subtraction contract still holds. The boundary and balance checks always include twelve, so the whole target fails three times. The seeded test checks only one quantity at a time. Testkit replays the first failed target with seed 11. Use `--seed 12 --fixed-seed` to focus on the seeded case.

Run the [automated investigation](../../inventory_lab.py) in a [prepared workspace](../../examples/inventory/SETUP.md). Both control and repair must pass all three attempts. Each defect attempt must match the table.

```bash
python3 inventory_lab.py --workspace "$RATTLE_DIR" --output "$LAB/investigation"
```

## Is a mixed result a flaky test?

Start with the [recorded stack history](README.md). Run this from the repository root.

```bash
python3 flake_analysis.py examples/stack-history/baseline.json examples/stack-history/regression.json examples/stack-history/recovery.json
```

Only dynamic dispatch switched twice. The edit and repair explain that pattern. Now try the [ticket exercise](../../examples/seeded/README.md) twice with the same defect. Each batch passes twice and fails once. When you group by seed, twelve fails consistently and the other inputs always pass. Keep twelve as a regression test. For a seed that both passes and fails, hold the revision fixed and investigate shared state, timing and external dependencies.

The [property lab](../../examples/properties/README.md) asks a different question. Which inputs would have found the defect earlier? The order examples miss the upper limit. Generated checks include it every time. The pagination mutant at 201 rows survives one sample, illustrating why it helps to exhaust small domains.

## QA path • Find a defect without changing the tests

Start with the [stack recording](README.md). Then prepare a disposable workspace using the [starter guide](../../examples/projects/README.md#prepare-a-disposable-workspace). Keep the tests fixed as you change the admission rule. A venue with capacity ten should admit another guest at nine, refuse at ten and refuse at eleven. Change `inside < capacity` to `inside <= capacity` only in the disposable copy.

| Case | Original | Deliberate defect | Repair |
| --- | --- | --- | --- |
| `admission::last_place` | 3 pass | 3 pass | 3 pass |
| `admission::at_capacity` | 3 pass | 3 fail | 3 pass |
| `admission::over_capacity` | 3 pass | 3 pass | 3 pass |

These are observations from the [live starter verification](https://github.com/karthik1219/rattle-testkit/pull/45). Two stable controls show the defect is specific to the boundary. Three runs cannot establish long-term reliability. For a new investigation, keep the JSON files and compare the dashboard rows in chronological order.

## Developer path • Decide whether tests ran

Read the [packing source](../../examples/projects/packing/src/lib.rt). Ten items should fill one box. If the body divides by eleven, that example yields zero. The contract still requires division by ten. In the live exercise Rattle reported an unmet return obligation, Bazel produced no completed test result and Testkit returned 2. Restoring the implementation yielded three successful attempts. A setup error can also return 2, so use the actual diagnostic to distinguish the causes.

For a second contract, reason through the [arithmetic example](RESEARCH.md) before trying the [upstream experiments](LABS.md).

## CI path • Run a target you own

After [preparing the packages](../../examples/projects/README.md#prepare-a-disposable-workspace), run these commands in Bash. Set `RATTLE_DIR` to the new inner module and `LAB` to the private lab directory created during setup.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" \
  --project examples/projects/admission/testkit.json --output "$LAB/admission-check"
python3 rattle_ci.py --workspace "$RATTLE_DIR" \
  --project examples/projects/packing/testkit.json --output "$LAB/packing-check"
```

Open `dashboard.html` in each directory. Inspect `summary.md` for affected attempts and `candidate.json` for the exact target outcomes. In `junit.xml`, an ignored case becomes a skipped test. A missing case list produces one target record for that attempt. Count those separately from actual individual cases.

To use a different library, copy the [admission manifest](../../examples/projects/admission/testkit.json) and change its three public fields. The declared `case_id`, `target` and complete `case_names` set must match a saved baseline. Order may differ. Changing the scope requires a new ID and a fresh baseline. Built-in stack and memory modes use unlabeled baselines.

The [GitHub action](../../action.yml) runs on a prepared host. The [reusable workflow example](../../examples/projects/check-project.yml) assumes a trusted private repository and an isolated runner. Its shell step was tested locally. The public pull request checks run Python and a bootstrap memory target. They do not run the full Rattle libraries on a hosted machine.

## Suite path • Which package changed?

Run this from the Testkit root after [preparing a disposable module](../../examples/projects/README.md#prepare-a-disposable-workspace). Inspect the local plan before running. A preview checks configuration without starting Bazel.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/dependencies.json \
  --dry-run --output "$LAB/dependency-control"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/suites/dependencies.json \
  --output "$LAB/dependency-control"
```

Open `dependency-control/dashboard.html`. Each row describes one target. A red row reports unsuccessful attempts. Open **Case history** to see whether the same case failed each time. If verification failed before runtime, use **Diagnostics** and leave the test count unknown.

| Live observation on Rattle 3237c14 | Control | Deliberate change | Repair |
| --- | --- | --- | --- |
| `halves` | 3 passes | 3 passes | 3 passes |
| `checked` | 3 passes | 3 failures | 3 passes |

<details>
<summary>Which package would you investigate first?</summary>

Start with `checked`. Its test calls `halves`, but its normal library build has no such dependency. The controlled change made `quarter(8)` divide by five, leaving the dependency healthy. For an unknown failure, check the inputs and the failed stage before attributing cause. Repeat the [full experiment](../../examples/suites/README.md#how-do-i-isolate-a-test-only-dependency) with a saved baseline.

</details>

The [workflow template](../../examples/suites/rattle-suite.yml) runs a short pull request check and a scheduled full suite in a trusted private environment. Import the root JUnit file once. Keep the report tree together for working links. See [suite reporting](../../RATTLE_CI.md#suite-dashboard-and-ci-artifacts) for the distinction between target errors and failed cases.

## Add a recipe

Use the [recipe template](RECIPE.md). Include one known-good control, one deliberate change, the expected observation and a repair. Cross-link the relevant [keyword](KEYWORDS.md) or [test area](SUITES.md) when useful.
