# Investigate a Rattle test regression

## Track cases in your project

Use [the two example packages](examples/projects/README.md) to try a boundary regression and a rejected contract. For your own trusted runner target, provide the project file alongside the prepared module.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --project path/to/testkit.json --output project-results
```

The [GitHub action](action.yml) accepts the same workspace, project, output and optional baseline. Project reports include a public `case_id`, `target` and `case_names`. Every attempt has a verified target `outcome` and a `case_results` map or null. A case timeout can belong to a failed target. A target timeout has no case breakdown. A build failure without a verified test result cannot produce a sample.

Compare only like-for-like reports. A project baseline must match all three identity fields before any execution. The built-in stack and memory modes accept unlabeled baselines only. The [project guide](examples/projects/README.md#what-does-the-report-prove) explains the JUnit fallback and format limits.

## What runs on a pull request

Open **Checks → Rattle bootstrap memory test**. The [workflow](.github/workflows/rattle.yml)
runs a real Bazel target from the [pinned Rattle source](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/image/BUILD.bazel).
`//bootstrap/image:memory_test` tests the Rust memory routines used in Rattle's bootstrap.
It exercises the Testkit subprocess and reporting path without compiling the
Rattle language. Run the stack test below for language-level evidence.

1. Read the **Summary** for failure rates, test failure counts, timeout counts
   and the affected attempt numbers. The candidate is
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

## Read a verified attempt

`bazel_attempt.py` requires one matching, uncached Bazel `testResult`.
`rattle_ci.py` checks the verdict against the corresponding Testkit exit
code and saves it in `runs[].outcome` in `candidate.json` and fresh
`baseline.json` reports.

| Bazel status | Exit code | JSON outcome | Counts toward `failed` |
| --- | ---: | --- | --- |
| `PASSED` | 0 | `pass` | No |
| `FAILED` | 3 | `fail` | Yes |
| `TIMEOUT` | 3 | `timeout` | Yes |

The dashboard, CI summary and comparison derive separate test failure
and timeout counts from these fields. The failure rate, streaks, `result`
and exit behavior still use all nonzero exits. A later pass shows recovery
within the sample. It does not erase an earlier timeout.

A **test timeout** requires Bazel's `TIMEOUT` event and exit 3. If the
**Bazel process** exceeds the adapter's one-hour limit, the check exits 2
and saves no sample, even if a partial event file exists. Duration and
exit code alone cannot establish a timeout. Stack timeouts have
`stack_cases: null` because there is no verified list of completed cases.

Older saved reports with no outcomes still work as baselines. Their
breakdown is unavailable, shown as **N/A** in the summary. A missing
verdict on a fresh run, a partially labeled report, an invalid value,
an outcome without a target, a mismatched exit code or a timeout with
case results invalidates the sample. Only the three fixed outcome strings
are copied into public reports. Readers can check consistency but cannot
authenticate a saved report. Compare reports from trusted sources.

## Try a timeout report offline

From the Testkit root, use new filenames for this synthetic example.
It exercises the report readers with the CI schema. No Bazel command
or Rattle compiler runs. The `demo` flag is reserved for Testkit's built-in
simulation, so this example uses a synthetic target to keep it separate
from live results.

```bash
python3 - <<'PY'
import json
report = {
    "demo": False, "target": "//synthetic:example", "result": "MIXED",
    "passed": 1, "failed": 2,
    "runs": [
        {"run": 1, "exit_code": 3, "seconds": 0.5, "outcome": "fail"},
        {"run": 2, "exit_code": 3, "seconds": 5.0, "outcome": "timeout"},
        {"run": 3, "exit_code": 0, "seconds": 0.4, "outcome": "pass"},
    ],
}
with open("synthetic.json", "x", encoding="utf-8") as stream:
    json.dump(report, stream)
for run in report["runs"]:
    del run["outcome"]
with open("legacy.json", "x", encoding="utf-8") as stream:
    json.dump(report, stream)
PY
python3 compare_reports.py legacy.json synthetic.json
python3 dashboard.py legacy.json synthetic.json -o synthetic.html
```

Both samples have two nonzero exits in three attempts, so comparison
returns 0. Open `synthetic.html`. Only report 2 identifies one test
failure and one timeout. **Failures and timeouts** hides the pass on
attempt 3. To exercise the adapter's event checks, run
`python3 -m unittest -v test_rattle_ci`.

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
ones. Memory reports record target outcomes without stack cases.
