# Investigate a Rattle test regression

## What runs on a pull request

Open **Checks → Rattle bootstrap memory test**. The [workflow](.github/workflows/rattle.yml)
runs a real Bazel target from the [pinned Rattle source](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/image/BUILD.bazel).
`//bootstrap/image:memory_test` tests the Rust memory routines used in Rattle's bootstrap.
It exercises the Testkit subprocess and reporting path without compiling the
Rattle language. Run the stack test below for language-level evidence.

1. Read the **Summary** for base and candidate failure rates. The candidate is
   GitHub's proposed merge. A main push can provide a saved report for that
   exact base commit. If none is available, the job runs the base copy of
   `testkit.py` on the same runner using the same Bazel adapter.
2. Follow the **Open Bazel job logs** link. In the comparison step, search for
   `Running candidate` and the failed attempt number, for example `Starting run 2/3`.
   Inspect the first Bazel error. A setup or build problem can prevent any test from running.
3. Under **Artifacts**, download `rattle-memory-v1` and open `dashboard.html`.
   Report 1 is the baseline when present. The last report is the candidate.
   The archive also contains the summary and matching JSON files. GitHub
   retains each archive for up to 30 days, including completed failing samples.
   For a longer history, download the reports and supply them to `dashboard.py`
   in chronological order. Keep the same target and conditions.

The workflow uses GitHub-hosted Linux and read-only permissions. It never
runs external pull requests on a contributor's laptop. Raw Bazel output can
appear in **public job logs**. The archive excludes console output, event
streams and filenames from the local workspace. Change the artifact version
when changing target, pinned revision or measurement policy.

## Use an existing Linux or WSL2 build

Inside Linux, from this Testkit checkout, point to a trusted inner Rattle
workspace with a working Bazel installation. If you followed the README:

```bash
export RATTLE_DIR="$HOME/rattle-check/rattle/rattle"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --output stack-before
```

This runs `//tests/runner/stack:stack_test` three times. It does not bootstrap
the compiler. Bazel may still rebuild dependencies. Open
`stack-before/dashboard.html` locally and keep `candidate.json` for comparison.
After your change, use a new output folder:

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --baseline stack-before/candidate.json --output stack-after
```

Use `--target memory` to reproduce the hosted target instead. Do not compare
different targets. Use `python3 verify_live.py` separately for the full release
suite. Do not attach private logs to an issue.

## Understand the result

- **0** means every candidate attempt passed.
- **1** means at least one candidate test failed or timed out. The job
  annotates any failure and highlights a higher observed failure rate. A
  three-attempt sample is a signal to investigate, not proof of a regression.
- **2** means the check could not verify a sample or save a report. Each
  attempt needs a matching, uncached Bazel test result and consistent exit
  code. Missing events, build failures, multiple results and cached results
  are excluded from the comparison. Check the logs before repeating the run.

Durations include the wrapper, Bazel startup and build work. A fresh base run
may warm the build cache for the candidate. Only failure rates affect the check.

## Find the failing stack case

For the pinned stack target, look under **Stack case history** in the
offline dashboard. Each row is one [upstream case](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/stack/report.txt).
Within a report, badges run from the first to the last attempt.
The Markdown summary lists failed cases for each candidate attempt.
[Try a recorded regression](examples/stack-history/README.md) on any supported OS.

The adapter checks Bazel's [build events](https://bazel.build/remote/bep)
first. Before the next attempt, it checks the local log against the pinned
[runner format](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bazel/run_tests.sh).
Only the four known names and pass/fail labels enter each run's
`stack_cases` field. Raw failure messages and paths stay out of the report.

**N/A** means the case evidence is unavailable. Examples include an ignored
case, a timeout, stale or incomplete output, a missing local log, or a
different set of names. The JSON field is then `null`. Investigate the
runner output before claiming individual passes. A confirmed Bazel target
verdict still controls the exit code. Cached and ambiguous Bazel outcomes
remain invalid. Legacy stack reports without case data work alongside new
ones. Memory reports use the existing target-only format.
