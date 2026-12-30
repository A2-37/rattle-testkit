# Is this test flaky?

A batch with passes and failures is a starting point. Check whether the **same input** passed and failed on the same revision under comparable conditions. A consistently broken input, a timeout, a repair and an intermittent result call for different next steps.

## Find the signal offline

Run from the Testkit root with a fresh output filename. Use chronological order.

```bash
python3 flake_analysis.py examples/stack-history/baseline.json \
  examples/stack-history/regression.json examples/stack-history/recovery.json \
  --json history-analysis.json
```

The [recorded stack experiment](../stack-history/README.md) has four passes and two nonzero exits. Three cases passed all six times. Only `calls_both_impls_through_dyn` switched twice and recovered once. The source was deliberately changed and repaired. This explains the intermittent pattern without establishing a flaky test. Run the command on the regression file alone and that case is consistently unsuccessful.

## Hold the seed fixed

This Python simulation deliberately fails the second invocation using a counter in a fresh temporary directory. The seed stays at seven. Run the commands separately in Bash. The first Testkit command exits 1.

```bash
demo="$(mktemp -d)"
python3 testkit.py --seed 7 --fixed-seed --runs 3 --case-id repeat-demo \
  --json-report "$demo/fixed.json" -- python3 -c '
from pathlib import Path
import os, sys
state = Path(sys.argv[1])
i = int(state.read_text()) if state.exists() else 0
state.write_text(str(i + 1))
sys.exit(1 if os.environ["TESTKIT_SEED"] == "7" and i == 1 else 0)
' "$demo/counter"
python3 flake_analysis.py "$demo/fixed.json"
```

Expect two passes, one nonzero exit, two switches and one recovery. The shared file explains the difference. Try `--attempt-dir` with a child that keeps its state in `TESTKIT_ATTEMPT_DIR` to isolate filesystem state. A fixed seed alone cannot reset external resources.

## Separate input selection from instability

Repeat the [seeded Rattle exercise](../seeded/README.md) twice on the same defective copy before repairing it, using `check_seed changed` and `check_seed again`. Then run the analysis.

```bash
python3 flake_analysis.py "$LAB/changed.json" "$LAB/again.json" --json "$LAB/analysis.json"
```

In the live WSL exercise on Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`, both batches were mixed. Seeds 11 and 13 passed twice each. Seed 12 exited nonzero twice. Two automatic replays stayed outside the sample. No seed changed verdict. A single sequence would have yielded insufficient evidence at every seed.

## Interpret results

- Give [the analyzer](../../flake_analysis.py) ordinary Testkit JSON or a project's `candidate.json`. It reads saved results without executing their commands. Use separate files for distinct samples. It rejects repeated paths but cannot detect copied runs. It exits 0 for a completed analysis and 2 on input or output errors. Keep the original CI gate.
- Across files, supply the same target or public case ID, case list and seed presence. Grouping by observed seed lets you follow a sequence with fixed-seed repetitions. Do not combine revisions, machines or setup changes when estimating reliability. Testkit cannot confirm equal environments or that a command used its seed.
- **Insufficient** means fewer than two observations. **Intermittent** means at least one success and one unsuccessful observation. **All passed** and **all unsuccessful** describe this sample only. A switch is a change between success and unsuccessful status in consecutive observations of one group. A recovery is the unsuccessful-to-success direction.
- **Nonzero** is an exit without a verified verdict. Timeouts and ordinary failures stay separate in the counts. A case timeout and a Bazel target timeout are different observations. Missing and ignored cases add no verdict and break switch counting. Early stops can bias the sample. Diagnostic-only runs and replay attempts do not extend it.
- The optional JSON contains numeric seeds, counts and public case names. Review those names before sharing. Keep the raw logs local. Follow up with a larger controlled run, then isolate shared state, ordering, load and dependencies.
