# Compiler compatibility and regression testing

**What if every build agrees and the answer is still wrong?** A shop packs ten items per box. For 255 items the independent expectation is 25 full boxes, with five items left over. Changing the divisor to eleven produces 23. A proof against a changed rule can succeed, and five execution modes can agree, while the shop still loses two boxes.

## Start with the evidence you have

- **No compiler** — From the Testkit root, run `python3 compatibility_lab.py --demo --output tour` and open `tour/index.html`. Find five rows returning 23, then expand the environment details and inspect the reduced input. Everything in this exercise is synthetic.
- **Saved JSON** — Run `python3 compatibility_lab.py --reports first --output local-review`. Use all five files from one run. Preserve the original collection and open `local-review/index.html` offline.
- **Existing compiler** — Use a [prepared disposable module](../../examples/projects/README.md#prepare-a-disposable-workspace) on Linux or WSL2. Run the stack once to prepare the core interface. Set `RATTLE_DIR` to that inner module. The lab builds examples in temporary packages. Give every run a new output path.

```sh
python3 compatibility_lab.py --workspace "$RATTLE_DIR" \
  --revision 3237c1496bb7566637d2bacf51c67d8c984d4e56 --output first
```

The reference below uses that one Rattle revision. Supply your own source revision if different. The expected healthy summary is 20/20 diagnostics, 12/12 proof scenarios, 25/25 execution comparisons and 6/6 relations. A proof scenario counts as matched when its deliberate failure appears at the intended layer. The [command reference](../../COMPATIBILITY.md) explains the JSON, exit codes and limits.

## 1. Compiler compatibility

Record which binary ran before interpreting results. Compare the declared source commit, compiler SHA-256, Bazel version, host, declared target, dialect, verification setting, execution mode and advertised steps. Use `python3 compatibility.py compare first/environment.json first/environment.json` as a self-check. A complete file matches itself. Omit the revision on a separate capture to see an inconclusive comparison. Repeat with the actual revision to recover.

## 2. Version migration

Keep the same Testkit commit and inputs on two separately prepared modules. Collect the candidate as above with its own revision and `--output candidate`. Then run the following offline.

```sh
python3 compatibility_lab.py --reports candidate --baseline first --output migration
```

Look for changed environment fields and case names. A different compiler digest alone warrants review (exit 1). Check the original module again to rule out unstable evidence. Separate a new build setting from a compiler change by varying one at a time. This procedure describes a migration experiment. The reference run used a single compiler version.

## 3. Negative compilation

Run `python3 diagnostic_testing.py --workspace "$RATTLE_DIR" --output negatives.json`. Inspect the [borrow case](../../diagnostic_testing.py). A write through `&mut u8` compiles. Replacing it with `&u8` must trigger the specific mutability diagnostic. Restoring the mutable reference must produce a fresh MIR artifact. Test syntax, missing names, integer ranges and moves the same way.

## 4. Diagnostic regression

Run `python3 -m unittest test_diagnostic_testing` without a compiler. The examples feed an altered message, another source location and an extra error to the classifier. Each should be rejected as evidence for the expected failure. In a migration, inspect the first changed message privately. Update the expected text only after confirming the compiler still rejects the intended construct. A crash cannot satisfy a negative test.

## 5. Contract strengthening

Run `python3 proof_regression.py --workspace "$RATTLE_DIR" --output obligations.json` once for recipes 5–7. In [the proof fixtures](../../proof_regression.py), compare `weak` with `strong`. Keep the body dividing by eleven. Strengthen the tautology `result ≡ result` to the actual requirement `result ≡ items / 10`. Expect a returns goal. Change the implementation back to ten and check `repair`.

## 6. Contract weakening

Read the same comparison backwards. A tautology allows the wrong implementation through. Check `weak` and `changed_rule` against the [unchanged business tests](../../examples/projects/packing/src/lib.rt). Nine items still pass. Ten and 255 fail. Changing the divisor in both places substitutes a different requirement. It does not repair the original behavior.

## 7. Proof regression

Compare `bounded_add` with `overflow`. Removing `items < 255` leaves an addition obligation. Similarly, removing the positive lower bound makes subtraction unsafe at zero. Restore the bound and look for a successful theorem **and** typing action. If an expected rejection starts passing, investigate. A missing action, timeout or exhausted tactic budget cannot establish the property either way.

## 8. Interpreter versus native code

Run `python3 differential.py --workspace "$RATTLE_DIR" --output engines.json` for recipes 8–10. Compare the interpreter and default rows for `packing`. Both should print 25 and return 25. The harness test itself passes. A program return value and a Bazel test verdict have different meanings. A missing return record leaves an unobserved result.

## 9. Optimization consistency

Compare baseline, whole-program O3 and per-crate O3 for the same [five programs](../../differential.py). Check both printed output and child status. For `inventory`, start with 20, accept 4, reject 21 and accept 6. All modes should report 10. Investigate a single differing mode with the same input and compiler identity. These small programs run without proofs.

## 10. Differential testing

Run `python3 differential.py --workspace "$RATTLE_DIR" --mutant --output wrong.json`. Expect exit 1 with five packing status mismatches. All five modes agree on 23. The independent model expects 25. The other 20 executions still match. Rerun without `--mutant` into `fixed.json` and expect all 25 comparisons to match.

## 11. Metamorphic testing

Run `python3 metamorphic.py --workspace "$RATTLE_DIR" --seed 42 --count 32 --output pairs.json`. In the [Rattle driver](../../examples/relations/main.rt), ten more items should add one full box. Keep the first input at most 245 so adding ten fits in a byte. Also check sorting twice, a rejected order, reversing twice, halving by two equivalent operations and restoring the stack after a push and pop. Each relation checks a limited property.

## 12. Automatic reduction and replay

Run each command separately. The first two intentionally return 1.

```sh
python3 metamorphic.py --workspace "$RATTLE_DIR" --mutant packing --seed 42 --output smaller.json
python3 metamorphic.py --workspace "$RATTLE_DIR" --mutant packing --replay 0 0 --output replay.json
python3 metamorphic.py --workspace "$RATTLE_DIR" --replay 0 0 --output repaired.json
```

The first observed pair on the reference run was (143, 101). The [reducer](../../metamorphic.py) found (0, 0). Compare zero with ten items. Both produce zero under the defect. Removing the mutation restores one extra box. The reducer preserves the full set of failed relations and checks its final pair. A smaller input exhibiting a different failure is a different investigation. The minimum is local to one coordinate at a time.

## Contribute another example

Try the [recipe template](RECIPE.md) or [open a testing recipe issue](https://github.com/karthik1219/rattle-testkit/issues/new?template=testing-recipe.yml). A Python-only diagnostic fixture is a useful first contribution. A new live example should identify the compiler and include one unchanged control, a deliberate defect and a repair. Share only public inputs and bounded outcomes. Keep raw logs, binaries and private paths local.
