# Rattle Testkit field guide

**Find the failing case. Decide what the evidence proves. Reproduce it for a teammate.**

This independent community guide pairs [Rattle Testkit](https://github.com/karthik1219/rattle-testkit) with [Anthropic’s Rattle research preview](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md). Open `docs/community/index.html` from your checkout to answer the first question and search the cookbook offline. To regenerate the dashboard yourself, use Python 3.8+ on Windows, macOS or Linux. Both paths work without a compiler.

## Start with your task

| I want to… | Where to begin | What I need |
| --- | --- | --- |
| Start on Windows or Linux | [Check paths and prerequisites](../../examples/inventory/SETUP.md) | Choose Python-only practice or an existing Linux compiler |
| Write a first Rattle test | [Is zero even?](../../examples/even/README.md) | Three cases and a first Bazel target |
| Take a requirement from design to CI | [Inventory project](../../examples/inventory/README.md) | Trace eight requirements and investigate a deliberate defect |
| Practice six test design techniques | [Six worked recipes](TECHNIQUES.md) | Predict results offline or check them with a prepared compiler |
| Check a compiler change | [Twelve compiler recipes](COMPATIBILITY.md) | Start with the synthetic packing exercise or compare two prepared environments |
| Test concurrent orders and recovery | [Twelve reliability recipes](RELIABILITY.md) | Start with an offline simulation, then run the Rattle drivers |
| Measure speed and memory | [Twelve performance recipes](PERFORMANCE.md) | Investigate a Python delay or run a checked Rattle workload |
| Start as a QA engineer | [Testing cookbook](COOKBOOK.md) | Try an offline recording, then the admission boundary exercise |
| Start as a developer | [Contracts and proofs](RESEARCH.md) | Read the worked example, then try the packing library |
| Reproduce an input or investigate flaky behavior | [Seeds, replay and intermittent results](COOKBOOK.md) | Try Python first or analyze saved Rattle evidence |
| Measure test sensitivity | [Property and mutation lab](../../examples/properties/README.md) | Compare nine changes across three libraries |
| Check multiple projects together | [Suite walkthrough](COOKBOOK.md) | Preview the plan, compare targets and inspect a dependency |
| Set up project reporting | [CI path](COOKBOOK.md) | Existing Linux or WSL2 build for live checks |
| Understand a missing result | [Troubleshooting](TROUBLESHOOTING.md) | A summary or report |
| Contribute a reproducible check | [Recipe template](RECIPE.md) | A question, control and expected observation |
| Choose a first contribution | [Community roadmap](../../ROADMAP.md) | A starter issue or an idea to discuss |
| Ask a question | [GitHub Discussions](https://github.com/karthik1219/rattle-testkit/discussions) | A public example and the result you expected |
| Diagnose a regression | Follow the exercise below | Testkit checkout and Python 3.8+ |
| Decide whether a timeout belongs to the test or the runner | [Evidence lab](LABS.md) | Read the examples offline |
| Learn Rattle from a concrete function | [Contracts and the arithmetic example](RESEARCH.md) | A browser for the source links |
| Find a word or a test idea | [Keyword guide](KEYWORDS.md) | 56 entries with suggested checks |
| Choose a first contribution | [Upstream test map](SUITES.md) | 23 areas with links to code |
| Design a reliable CI check | [QA and developer labs](LABS.md) | Use a prepared trusted host for live work only |

## First investigation • Which case broke?

A developer changed one line in a separate checkout. You have six recorded attempts. Which behavior changed? Did the other cases stay healthy? Did restoring the line help?

Run from the **Testkit repository root**. On Windows substitute `py` for `python3`. Choose a fresh output filename.

```sh
python3 dashboard.py examples/stack-history/baseline.json examples/stack-history/regression.json examples/stack-history/recovery.json -o stack-review.html
```

Open `stack-review.html`. Read each **Stack case history** row across the three reports. Each pair of badges is one phase. Before reading the answer, name one changed behavior and one stable control.

<details>
<summary>Reveal the diagnosis</summary>

Only `calls_both_impls_through_dyn` failed. It passed twice before the change, failed twice with the seeded defect and passed twice after restoration. The three control cases stayed green for all 18 observations.

A push had increased the length by two instead of one. The nested test expects the weight of a one-item stack to be one. The matching [test source](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/stack/src/tests.rt) explains the symptom. The [recording notes](../../examples/stack-history/README.md) document the deliberate edit. The chart alone cannot establish causation.

</details>

## Second investigation • Same rate, different result

Three test failures and three target timeouts both produce a 100% failure rate. They suggest different first actions. For an ordinary failure, isolate the failing case. For a target timeout, inspect the duration limit and whether case results are complete. If the outer process expires without confirming an event, exclude the sample.

The [CI reporting guide](../../RATTLE_CI.md#try-a-timeout-report-offline) includes an offline comparison of legacy and synthetic reports. Follow the [evidence lab](LABS.md) to see how exit 3 can have different meanings.

## Third investigation • Did the tests run?

The [admission and packing examples](COOKBOOK.md) use the same project runner. One deliberate change fails a single case at runtime. The other violates a contract during the build. Use these examples to decide when to look for a case result and when to look for a diagnostic.

## Verify the guide locally

Run these commands from the Testkit root. The first checks the catalog and recording. The optional second command also reads a trusted **outer** Rattle clone containing the pinned revision. Replace the example path. Neither command launches Bazel or a compiler.

```sh
python3 docs/community/check_reference.py --testkit .
python3 docs/community/check_reference.py --testkit . --rattle /path/to/rattle
```

With both inputs, the checker compares the lexer table with its AnTT specification, recounts the upstream test areas, checks two expected runner fixtures and verifies the six archived stack attempts. Omit both flags to check only the internal catalog counts. A failed check exits 2. The checker does not certify syntax support or prove a program.

## Read the evidence labels

| Label | What the reader can conclude |
| --- | --- |
| Recorded | An earlier execution was saved. The stack regression was deliberately introduced. |
| Synthetic | A stand-in or mock generated the input. Useful for testing the reporting path. |
| Upstream fixture | An expected result tracked in source. It describes how a check is intended to work. |
| Source-reviewed | A rule or contract was examined. Live execution is unconfirmed. |
| Live | A specific command ran on a described revision and host. Scope stays with that target and run. |
| Proposed | A design or exercise waiting for implementation or validation. |

## Help another contributor reproduce a result

Before opening an issue, check [the Testkit issue list](https://github.com/karthik1219/rattle-testkit/issues). Include the target, revision, evidence label, expected result, observed result, control and smallest trusted reproduction. Note any missing evidence. Share sanitized summaries only. Leave personal paths, environment values, raw logs, caches and binaries on the machine.

Anthropic describes this release as unmaintained and unsuitable for production or untrusted workloads. Direct Testkit contributions to the independent project. See the [upstream limits](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md#security-considerations) and the [contributor guide](../../CONTRIBUTING.md).
