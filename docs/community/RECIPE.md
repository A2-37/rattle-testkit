# Contribute a testing recipe

Start from a concrete question a teammate would ask. Copy the template below into a Markdown file. Link it from the [cookbook](COOKBOOK.md) with an evidence label. For a runnable example, include the smallest trusted source, tests and manifest under `examples/projects/`. See the [contributor guide](../../CONTRIBUTING.md).

```markdown
# How do I …?

## Scope
Who needs this, and what behavior should hold?
Give the Testkit and Rattle revisions, host requirements, target and setup.
Label the evidence as recorded, synthetic, upstream fixture, source-reviewed or live.

## Control
Give the minimal command, expected result and independent check.
Name the case or input that must stay healthy.

## Deliberate change
Change one thing in a disposable workspace. State the expected exit,
target outcome and case result, or the expected build diagnostic.

## Observed result
Record what actually ran. Identify missing evidence and any skipped tests.
Explain which layer detected the change and which conclusions remain open.

## Repair
Restore the change. Repeat the same check and compare with the control.
```

## First contribution without a compiler

Try `python3 compatibility_lab.py --demo --output tour`. Explain the unexpected packing result using the [compiler recipes](COMPATIBILITY.md), or add a Python test for a missing diagnostic. [Submit a recipe idea](https://github.com/karthik1219/rattle-testkit/issues/new?template=testing-recipe.yml) with public placeholders. State whether the result was simulated, collected or reproduced live.

## Review checklist

- [ ] The instructions work from a fresh checkout with the stated prerequisites.
- [ ] Every link resolves and every command uses new output paths.
- [ ] The control, defect and repair keep the same test scope.
- [ ] The example distinguishes setup, proof, runtime and collection failures.
- [ ] The evidence labels match what ran. No private inputs, logs or builds are included.
- [ ] The community checker and contributor tests pass. Regenerate the offline guide after changing a guide page.
