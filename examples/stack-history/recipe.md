# Which test catches an extra item on the stack?

## Scope
**Evidence** · recorded

A QA engineer can identify a regression in `//tests/runner/stack:stack_test` from three [recorded reports](README.md). The six original Linux runs used Rattle `3237c14` and Testkit `3c04e11`. Replaying these files requires Python 3.8+.

## Control
From the Testkit root, generate a local dashboard using an unused output filename.

```sh
python3 dashboard.py examples/stack-history/baseline.json examples/stack-history/regression.json examples/stack-history/recovery.json -o history.html
```

Open `history.html`. In the baseline column all four cases pass twice. Keep the empty-stack case as a control.

## Deliberate change
In the recorded defect, one push added two to the length. Predict which assertion would notice a single item being counted twice. The test inputs stayed the same.

## Observed result
The case ending in `calls_both_impls_through_dyn` failed twice. The empty-stack test and two other controls stayed green. The case history locates the failure. The [source explanation](README.md#why-the-last-row-changed) connects it to the extra increment.

## Repair
After the original increment was restored, all four cases passed twice. This replay checks our reading of the saved evidence. It gives no verdict about a new compiler build.
