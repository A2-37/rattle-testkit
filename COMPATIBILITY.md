# Compare two prepared environments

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
