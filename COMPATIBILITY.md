# Compiler compatibility lab

Try an offline exercise with Python 3.8+ and the standard library.

```sh
python3 compatibility_lab.py --demo --output tour
```

Open `tour/index.html` and follow the five wrong packing results to a two-number replay. This intentionally broken simulation produces HTML only. The hosted [compiler smoke check](.github/workflows/compatibility.yml) exercises it in Chrome.

For live checks use a [prepared disposable module](examples/projects/README.md#prepare-a-disposable-workspace) on Linux or WSL2 with the existing compiler, a successful stack run and the pinned upstream test rules. Set `RATTLE_DIR` to the prepared inner module. Use a new output directory each time. Replace the revision with the actual source commit. Allow both Bazel disk space and time for fresh package actions.

```sh
python3 compatibility_lab.py --workspace "$RATTLE_DIR" \
  --revision 3237c1496bb7566637d2bacf51c67d8c984d4e56 --output first
python3 compatibility_lab.py --reports first --output offline
# After collecting a second run in candidate, compare with the same lab version.
python3 compatibility_lab.py --reports candidate --baseline first --output review
```

The [collector](compatibility_lab.py) records `environment.json`, `diagnostics.json`, `proofs.json`, `differential.json` and `relations.json` beside `index.html`. The reference settings describe the packing test. Individual labs exercise separate generated fixtures, including unproved programs. The offline reader checks the formats and requires the same compiler digest within each collection. Keep files together. A digest cannot authenticate the reports or detect every mix of runs on the same binary.

Review changed settings or observations before attributing a difference to the compiler. Different mutation or generator inputs make the corresponding group incomparable. The demo returns 0 after rendering. For collected reports 0 means complete matching expectations, 1 calls for review (including changed settings or missing declarations), and 2 means invalid inputs, collection or output errors. A stopped collection may leave partial JSON. Use a new folder to retry and keep personal paths, source trees and raw logs private.

## Compare two prepared environments

Run from Testkit with a trusted, prepared module and a new output location. Supply the revision of the Rattle source you used. The example uses the revision reviewed by the field guide.

```sh
python3 compatibility.py capture --workspace "$RATTLE_DIR" \
  --revision 3237c1496bb7566637d2bacf51c67d8c984d4e56 \
  --target //projects/packing:packing_test --dialect rt --verification proved \
  --mode default --output before.json
# Repeat on the candidate with its own revision and --output after.json.
python3 compatibility.py compare before.json after.json
```

The `rattle-environment/1` snapshot records a SHA-256 digest of `build/rattle`, Bazel version, OS, CPU architecture and known steps advertised by the compiler. Revision, public target, dialect, proof setting and execution mode are your declarations. Only supply public values. The command does not build, check the target exists, attest binary provenance or guarantee a step works.

A complete capture or matching comparison returns 0. Changes return 1. Missing observations or an omitted revision make comparisons inconclusive (2), even when both sides lack the same field. Known changes are still listed. Invalid inputs or an occupied output path also return 2. Keep both snapshots with the relevant test results. Matching fields say nothing about unrecorded flags or actual test outcomes. Existing CI JSON needs no migration.

## Test compiler diagnostics

Use the prepared module after a successful stack run has populated `bazel-bin/library/core/core.rti`.

```sh
python3 diagnostic_testing.py --workspace "$RATTLE_DIR" --output diagnostics.json
```

Each of the [20 cases](diagnostic_testing.py) builds a valid control, a broken version and a fresh repair with `rattle mir`. Try `fn a(x: &u8) { *x = 0; }`. Making the reference mutable repairs the write. Syntax, names, types, moves, borrows and integer bounds exercise different failure paths. This step checks MIR generation only. Contracts need a separate proof run.

Exit 0 requires the expected primary message at the example source, a single reported error and successful controls with nonempty artifacts. A different rejection, unexpected acceptance, crash, missing artifact or 30-second timeout is a mismatch (1). Setup or report errors return 2. The JSON contains case IDs and classifications. Review a changed message against the compiler before updating the expectation. Do not paste raw compiler logs in an issue.

## Check proof regressions

Use a trusted disposable module. The lab creates new temporary packages in it, invokes Bazel on those packages and removes only its temporary sources. Bazel can retain generated outputs. The existing compiler is required.

```sh
python3 proof_regression.py --workspace "$RATTLE_DIR" --output proofs.json
```

Review the [12 scenarios](proof_regression.py). The control divides by ten. Changing only the implementation to divide by eleven should leave a returns goal. Changing the specification too, or weakening it to a tautology, can let the proof through. The independent tests still require ten items per box. Check that 9 passes, 10 and 255 fail, then all three pass after repair. The examples for restricted domains and arithmetic bounds omit the packing tests because their inputs or requirements differ.

Acceptance requires fresh theorem and typing actions plus a successful target. An expected rejection requires a local, current action diagnostic naming the function, source and intended obligation. A rejection describes this tactic on this program. It cannot establish that a proposition is false. Missing or cached actions, timeouts, unexpected acceptances and resource limits cannot satisfy the expectation. A matched sequence exits 0, a mismatch exits 1 and invalid setup or input exits 2. Each Bazel invocation has a 20-minute limit.

## Compare execution modes

```sh
python3 differential.py --workspace "$RATTLE_DIR" --output modes.json
python3 differential.py --workspace "$RATTLE_DIR" --mutant --output defect.json
python3 differential.py --workspace "$RATTLE_DIR" --output restored.json
```

The [five small programs](differential.py) cover packing, stock changes, sorting two values, counting bytes and summing an array. For each program the upstream `program_test` rule checks the same numeric stdout and child exit status in the MIR interpreter, default native build, baseline generator, whole-program O3 and per-crate O3. Builds explicitly use `proved = False`. Use the separate proof lab for verification.

A successful comparison (0) requires fresh tests, matching summaries and the expected status in the correct test log. The middle command intentionally exits 1. All five modes return 23 for 255 items divided by eleven, while the independent model still expects 25. Even unanimous agreement can be wrong. Inspect individual rows for mismatches, timeouts and missing evidence. Missing upstream test rules show as unsupported. Invalid setup or report errors return 2.

## Shrink failures across related inputs

```sh
python3 metamorphic.py --workspace "$RATTLE_DIR" --seed 42 --count 32 --output clean.json
python3 metamorphic.py --workspace "$RATTLE_DIR" --seed 42 --mutant packing --output broken.json
python3 metamorphic.py --workspace "$RATTLE_DIR" --mutant packing --replay 0 0 --output replay.json
python3 metamorphic.py --workspace "$RATTLE_DIR" --replay 0 0 --output repaired.json
```

This [unproved Rattle driver](examples/relations/main.rt) is built in a temporary package. Test sorting twice, stock after a rejected order, ten additional items, reversing twice, division versus shifting and pushing then popping. Each relation can hold even for an incorrect implementation. Keep independent expected results too.

Supply a 32-bit unsigned seed and 1–256 pairs, or replay one pair with `0 ≤ A ≤ 245` and `0 ≤ B ≤ 255`. The bound leaves room for the extra ten. An intentional violation exits 1. Try `--mutant inventory` with `--replay 1 0` too. Drop the mutant to repair the driver and expect 0. A process failure, unstable replay, malformed output, timeout or incomplete reduction returns 2.

The [reducer](metamorphic.py) retries the first failure, then lowers each coordinate until no single coordinate can be reduced while preserving the exact set of violated relations. It checks the final pair again. This is a local minimum. It makes at most 768 candidate trials with a five-second timeout per driver invocation. Save the seed, original pair, reduced pair and mutant together.
