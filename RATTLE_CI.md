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

## Run multiple targets

Use [suite mode](examples/suites/README.md) for a list of explicit projects. The adapter validates the entire plan, runs three uncached attempts per target in order and keeps each case history separate. Use `--dry-run` for a local preview or `--fail-fast` to stop between targets. A saved suite baseline is a directory. See the [test dependency example](examples/suites/README.md#how-do-i-isolate-a-test-only-dependency) for a control, failure and recovery.

## Suite dashboard and CI artifacts

Keep the root `dashboard.html` beside its `target-*` directories. Compare counts within a row, then open the linked history to find the affected case. The root `junit.xml` includes all completed candidate suites, target errors for incomplete samples and skips for unrun targets. Use only the root file when importing to avoid duplicates. The [suite guide](examples/suites/README.md#read-a-consolidated-report) explains the units and the [private workflow template](examples/suites/rattle-suite.yml) covers smoke checks, base comparisons and scheduled full regressions.

## Export a saved command report to JUnit

For one case per completed attempt, use the [exporter](junit.py) with a real command or candidate JSON. This conversion preserves failed attempts. It does not rerun tests or export individual Rattle cases.

```bash
python3 junit.py results/candidate.json -o attempts.xml
```

The exporter rejects demos, malformed reports and existing destinations. It saves durations only when available. Generic case names omit commands, paths, labels and output. Exit code 3 alone becomes a generic failure. A verified timeout is labeled separately. Exit 0 means successful conversion even for a failing input report. Preserve the original runner status in CI.

## Validate a plan locally

Append `--dry-run` to validate the workspace, project configuration, output location and any saved baseline without launching Bazel. A fresh base script is checked for presence only. The preview includes the local workspace path. Keep it out of public logs. No output folder or job summary is written.

Each report file uses [exclusive publication](README.md#report-safety). The adapter publishes `candidate.json` last, once the dashboard, summary and any JUnit and diagnostic files are complete. A failed write may leave a directory with some complete files. Ignore that directory as a baseline if the candidate is absent and choose a fresh output path to retry.

## Identify the failing stage

Use `--diagnose` with the CI adapter to answer two questions. Did the selected test target run? If the build stopped first, which stage failed? Start from the Testkit root with a prepared, trusted workspace and a fresh output directory.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --target stack --diagnose --output stack-diagnostics
```

For a project, follow the [starter setup](examples/projects/README.md#prepare-a-disposable-workspace), then run the following command. The [evidence lab](docs/community/LABS.md) explains how to introduce one defect at a time in disposable copies.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --diagnose \
  --project examples/projects/packing/testkit.json --output packing-diagnostics
```

Read `summary.md` or the GitHub job summary. The separate `diagnostics.json` contains a schema version and a list per measured sample. The following example shows one entry from `samples.candidate`.

```json
{"run": 1, "kind": "verification_failure", "bazel_exit_code": 1}
```

| Diagnostic kind | Required observation | Next step |
| --- | --- | --- |
| `setup_failure` | Missing workspace module, launch failure, or matching Bazel loading or analysis abort | Check the workspace, executable, package, target and dependencies. |
| `compilation_failure` | A linked Rattle compilation action failed | Check names, types and the first local compiler diagnostic. |
| `verification_failure` | Only linked Rattle theorem or verdict actions failed with ordinary tool errors | Inspect the failed obligation, proof and assumptions. A failed proof step alone cannot establish that the contract is false. |
| `build_failure` | The target failed to build but the stage is ambiguous or unsupported | Inspect the local build. Keep this result out of test counts. |
| `no_tests` | Bazel reported `NO_TESTS_FOUND` and exit 4 after a successful target build | Select a test target. |
| `runtime_failure` | One matching uncached `FAILED` result and exit 3 | Check the affected attempt and cases. This identifies the test phase, without attributing the failure to an assertion. |
| `test_timeout` | One matching uncached `TIMEOUT` result and exit 3 | Inspect the target deadline. A timed-out case can instead belong to a failed target. |
| `passed` | One matching uncached `PASSED` result and exit 0 | Check case availability separately. |
| `process_timeout` | The collector's Bazel deadline expired | No final Bazel exit was observed. A partial event file cannot establish a test result. |
| `unverified` | Missing, contradictory, malformed, cached or unsupported event evidence | Reproduce privately and inspect the toolchain and event format. |

**What gets saved.** A complete sample keeps the existing reports and exit codes 0 or 1. Any incomplete attempt invalidates the sample, even with a later pass. The check exits 2 and writes only the diagnostics and summary for the affected sample. No candidate, rate, comparison, dashboard or JUnit results are produced for it. A failed fresh baseline stops the candidate. A saved baseline has no new attempts. Never pass `diagnostics.json` to `--baseline` or the dashboard.

The raw Bazel exit is null for a process that never starts or exceeds the collector deadline. A missing workspace module produces a top-level `setup_failure` and an empty `samples.setup` list. Invalid arguments, invalid project files, bad saved baselines and output errors can prevent writing diagnostics entirely.

**How the stage is determined.** This mode reads the structured events from the same Bazel invocation. It checks the requested target pattern, target completion, final exit and end of the event stream. For builds it matches the target's failed action references by label, configuration and output. Rattle can check the same source in multiple actions. A compilation error in one crate can therefore also fail its theorem step. A direct compilation failure takes precedence within that crate. Conflicting stages in different crates fall back to a general build failure. A contracts-only action is ambiguous.

These rules follow the pinned [compile actions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bazel/rules.bzl) and [proof actions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bazel/proofs.bzl). They assume trusted projects. Other Bazel versions, wrappers or custom actions can provide insufficient evidence. No localized console text, arbitrary action names, paths or raw events are copied into diagnostics.

**CI and privacy.** Set `diagnose: 'true'` in the composite action's `with` block. The [example workflow](examples/projects/check-project.yml) enables it and retains the diagnostics file. This mode suppresses raw tool output. To investigate further, repeat the trusted Bazel command locally in private. Use a distinct output folder for any rerun. Existing CLI invocations without this flag keep their reporting behavior. The generic `testkit.py` still records command exits only.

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

## Repeat a failing input in CI

Prepare [the seeded package](examples/seeded/README.md) and the ordinary projects in a disposable workspace. From the Testkit root run the following with new output folders.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --project examples/seeded/testkit.json \
  --seed 11 --replay-failure --diagnose --output "$LAB/seed-check"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --suite examples/seeded/suite.json \
  --seed 11 --replay-failure --output "$LAB/seed-suite"
```

For the composite action add `seed: '11'` and `replay-failure: 'true'` under `with`. Each target starts at 11. Use `--fixed-seed` or `fixed-seed: 'true'` to repeat one input. Tests must actually consume `TESTKIT_SEED`. An ambient variable alone does not enable forwarding.

Use the [ticket defect](examples/seeded/README.md) to see seed 12 fail. Check the verified outcome and the order case in `candidate.json` and the target dashboard. The first unsuccessful test per complete sample gets one replay. An unverified attempt makes the sample incomplete. Replays stay outside the rate, case history totals, JUnit and original gate. Missing case details remain unavailable. Use the same starting seed, plan, target and case identity for saved baselines. Unseeded historical reports still work with unseeded runs.

## Bazel client deadlines

Use `--timeout 600` with `rattle_ci.py` or `timeout: '600'` with the action to bound each Bazel client wait in seconds. The adapter keeps its existing 3600-second default. Explicit deadlines enable diagnostics and must match saved baselines. The timer includes Bazel setup and build work. It cannot limit the lifetime of a shared server.

A client deadline produces `process_timeout` with no observed Bazel exit, an incomplete sample and exit 2. No partial candidate is published. Suite JUnit records an incomplete target as an error. A verified Bazel test timeout instead needs a matching event and exit 3. A runner case can also time out within a failed target. For ordinary commands, [the general runner](README.md#bound-a-hung-command) counts expired attempts separately.
