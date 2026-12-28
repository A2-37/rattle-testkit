# Evidence lab

**Start by asking which process produced the number.** A program, its test harness, Bazel and Testkit can all report different outcomes for the same run.

## Lab 1 • What does exit 3 mean?

| Input evidence | Correct interpretation | Next check |
| --- | --- | --- |
| Quadratic program exits 3 and its output matches its declared expectation | The child met its expectation. The wrapper can pass. | Confirm the actual Bazel result before recording a target pass. |
| One uncached, matching Bazel FAILED event and exit 3 | Ordinary target failure | Identify the affected attempt and check for complete case evidence. |
| One uncached, matching Bazel TIMEOUT event and exit 3 | Bazel target timeout | Record the target timeout. Mark individual cases unavailable. |
| A runner case reports a timeout and the verified target event is FAILED | The case timed out. The target failed. | In project mode, look for `case_results` with `timeout` and a target `outcome` of `fail`. Built-in stack cases retain pass or fail only. |
| The adapter’s Bazel process reaches its own deadline | Collection was incomplete | Testkit CI exits 2 and saves no verified sample. A partial event file cannot rescue it. |
| A legacy report has only exit 3 | Nonzero attempt with no recorded target breakdown | Keep its aggregate rate. Do not assign a timeout or a specific test cause. |

The [quadratic rule](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/quadratic/BUILD.bazel) sets the expected program status. The [test wrapper](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/defs.bzl#L24-L41) checks the child’s output and status. At the next level [Testkit’s Bazel adapter](../../bazel_attempt.py) checks a matching uncached event. Finally [the CI reporting change](https://github.com/karthik1219/rattle-testkit/pull/44) retains that verdict. The quadratic example is source-reviewed. Timeout scenarios were synthetic.

**Try the reporting tests** from the repository root with Python alone.

```sh
python3 -m unittest -v test_rattle_ci test_dashboard test_compare_reports test_stack_cases test_project_cases
```

A follow-up pass shows recovery during the sample. It does not erase the prior nonzero exit. The CI adapter still returns 1 for a verified sample with a failed or timed-out attempt. The comparison command instead returns 1 for a higher aggregate rate. A shift from three failures to three timeouts leaves that rate unchanged.

## Lab 2 • Why can a suite pass when its children fail?

Read the two upstream **expected-output fixtures**. Count executed outcomes and keep ignored cases separate. A timeout is a subset of failed cases in these fixtures.

| Suite | Passed | Failed | Ignored | Case timeouts | Executed |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Endings](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/endings/report.txt) | 2 | 4 | 0 | 1 | 6 |
| [Expectations](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/expectations/report.txt) | 8 | 4 | 1 | 0 | 12 |

The [runner check](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/check.sh#L34-L58) expects nonzero results for these two suites and compares the observed outputs to the fixtures. The outer check can succeed because the runner handled a deliberate failure correctly. An ignored case contributes to neither executed count. The [underlying runner](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bazel/run_tests.sh#L40-L72) gives each case a separate process with a default limit of 60 seconds. This special check passes a two-second limit. The adapter’s one-hour process deadline is a third, independent limit.

**Offline task.** Run the guide checker with a trusted local Rattle Git clone. Confirm one child timeout in Endings and no child timeout in Expectations. It reads the upstream commit and expected files only. It cannot tell you whether today’s binaries produced those results.

**Project mode.** The [project runner](../../examples/projects/README.md#what-does-the-report-prove) distinguishes pass, fail, ignored and case timeout. Its exact log format and name checks prevent partial output from appearing complete. The upstream runner self-check includes unproved programs and requires a sandbox. The fixtures above are safe to inspect offline.

## Lab 3 • A control, a fault and a repair

Use a new output folder or fresh filenames in Testkit. This exercise runs a small Python stack example. It does not use Rattle. Execute the first command separately because **exit 1 is expected**.

```sh
python3 testkit.py --runs 3 --case-id python-stack --json-report bug.json -- python3 examples/stack_check.py broken
```

The broken version returns the oldest item first. Check for the intended LIFO error in all three attempts. A missing interpreter or unrelated error is a setup problem.

```sh
python3 testkit.py --runs 3 --case-id python-stack --json-report control.json -- python3 examples/stack_check.py control
python3 testkit.py --runs 3 --case-id python-stack --json-report fixed.json -- python3 examples/stack_check.py fixed
python3 compare_reports.py bug.json fixed.json
python3 dashboard.py bug.json control.json fixed.json -o stack-control.html
```

Expect three failures for the seeded defect and three passes each for the independent control and repair. Keep the [Python example](../../examples/stack_check.py) separate from the [recorded Rattle regression](../../examples/stack-history/README.md). The former tests removal order. The latter changes a length update observed through dynamic dispatch.

## Lab 4 • Graduate to a trusted host

For a live stack profile, use a prepared x86-64 Linux or WSL2 environment and a trusted inner workspace with `MODULE.bazel`, working Bazel and an existing compiler. Follow [the setup guide](../../RATTLE_CI.md) for prerequisites. Use fresh output folders. These commands are optional and Bazel may build dependencies.

```sh
python3 check_setup.py --workspace "$RATTLE_DIR"
python3 rattle_ci.py --workspace "$RATTLE_DIR" --target stack --output stack-check
```

The setup check inspects prerequisites only. The CI adapter collects three attempts. Inspect the target outcomes and all four cases. If evidence is missing, report that limitation even if the target passed. The separate live-enabled Python suite exercises the stack command twice. It does not establish full case coverage by itself.

## Lab 5 • Did the test run?

Start with the [two starter libraries](COOKBOOK.md) in a disposable workspace. Set `RATTLE_DIR` to its inner module. Work only in the disposable copies under `projects/`. Keep the original tests, contract and manifests unchanged.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --diagnose \
  --project examples/projects/packing/testkit.json --output packing-control
```

Check all three attempts in `diagnostics.json`. Use one change at a time and a different output directory on every run. Restore the source after each experiment. For admission, switch the project argument to `examples/projects/admission/testkit.json`.

| Change | Expected diagnostic | Bazel exit | CI exit |
| --- | --- | ---: | ---: |
| Original packing library | `passed` | 0 | 0 |
| Use a copy of the manifest naming a nonexistent package | `setup_failure` on a loading abort | 1 | 2 |
| Change the packing body to `missing_name / 10` | `compilation_failure` | 1 | 2 |
| Change only the packing body to `items / 11` | `verification_failure` | 1 | 2 |
| Change admission to `inside <= capacity` | `runtime_failure`, only the at-capacity test fails | 3 | 1 |

The same Bazel exit can occur at three different stages. The adapter uses structured action evidence. It cannot determine why a theorem failed. Check the diagnostic locally before claiming that an obligation is false. The diagnostic mode suppresses raw logs. A missing event or a process deadline produces no completed sample. A build failure of unknown origin stays a build failure.

Run `python3 -m unittest -v test_failure_stages` for synthetic event exercises without a compiler. These checks include target and process timeouts. Neither timeout is a live compiler observation.

## Developer experiments to review before running

The [arithmetic exercise](RESEARCH.md) has two live runs. The other entries below are source-reviewed experiments. The built-in target choices are stack and bootstrap memory. For compatible Rattle runner targets, use `--project` with an exact case list. The general CLI reports command exits. Keep unrelated targets separate.

| Area | Upstream entry | Acceptance criterion |
| --- | --- | --- |
| Arithmetic | [`//tests/runner/halves:halves_test`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/halves/src/lib.rt) | Three cases, including the 128-value loop, zero result and boxed value. |
| Dependency boundary | [`//tests/runner/checked:checked_test`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/checked/BUILD.bazel) | One test-only dependency and one equality check. Preserve a separate target history. |
| I/O and expected panic | [`//tests/runner/headers:headers_test`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/headers/src/lib.rt) | Three cases. A required panic that occurs is a successful case. |
| Diagnostics | [`//tests/errors:syntax_test`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/errors/BUILD.bazel) | Match the [two intended syntax errors](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/errors/syntax.stderr). Unrelated diagnostics or a crash fail the check. |
| Proof regression | [`//tests/programs:variants_test`](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/variants.sh#L179-L190) | A harmless alternative form should prove. A removed guard should fail for the intended obligation. A timeout is inconclusive. |
| Backend comparison | [Vector program](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/vec/app/BUILD.bazel) | Compare child status 33 and output across the [declared execution modes](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/defs.bzl#L117-L155). Preserve one row per mode. |

**Hand-off template.** Record the revision, target, evidence label, expected behavior, observation, control, first inconsistent layer and next discriminating check. Review artifacts for private content. A rerun cannot establish what happened during an earlier unrecorded attempt.
