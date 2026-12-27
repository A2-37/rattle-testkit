# Which stack case broke?

Open the dashboard with Python 3.8 or newer. From the Testkit root, run

```sh
python3 dashboard.py examples/stack-history/baseline.json examples/stack-history/regression.json examples/stack-history/recovery.json -o history.html
```

Open `history.html`. Each report contains two uncached runs of the same Bazel target.
The columns follow the order of the input files. Read each row from left to right.

| Case | Baseline | Deliberate regression | Restored |
| --- | --- | --- | --- |
| Thread join | Pass twice | Pass twice | Pass twice |
| Empty stack | Pass twice | Pass twice | Pass twice |
| Private fields | Pass twice | Pass twice | Pass twice |
| Dynamic dispatch | Pass twice | **Fail twice** | Pass twice |

## Why the last row changed

In an isolated checkout, one push increased the recorded length by two.
The [nested test](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/stack/src/tests.rt)
checks that the weight of a single-item stack is one. Both regression runs
reported a panic in `calls_both_impls_through_dyn`. The source explains why.
The three other cases kept passing. Restoring the original code restored both
target passes. This was a controlled fault, with no change to the tests.

## Where the data came from

These files summarize six recorded Linux WSL2 runs of
`//tests/runner/stack:stack_test` on [Rattle's initial release](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56)
using [this Testkit revision](https://github.com/karthik1219/rattle-testkit/tree/3c04e118f3ef395361d9d58a21d7d7d09a21e35c).
Only the regression phase changed upstream source. The JSON was converted
from archived exit codes, wall times and runner logs to the current per-case
format. A command exit of 3 indicates a confirmed Bazel test failure in
this sample. Times include build work. These two-attempt examples illustrate
the reader and are separate from today's three-attempt CI collection policy.

For a fresh sample on your own prepared machine, follow the
[stack instructions](../../RATTLE_CI.md#use-an-existing-linux-or-wsl2-build).
