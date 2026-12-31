# Rattle Testkit roadmap

Our goal is for a QA engineer or developer to reproduce a testing technique, understand the evidence and use it in a second project without help from a maintainer. This is an independent Testkit roadmap. Anthropic sets Rattle’s own release schedule.

[Find a first issue](https://github.com/karthik1219/rattle-testkit/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) · [Discuss priorities](https://github.com/karthik1219/rattle-testkit/discussions/categories/ideas) · [Share a result](https://github.com/karthik1219/rattle-testkit/discussions/categories/show-and-tell)

## Available today

| If you need to… | Try this | Evidence to expect |
| --- | --- | --- |
| Learn to diagnose a regression without a compiler | [Stack walkthrough](examples/stack-history/README.md) | Six recorded attempts and a repaired case |
| Bring a project to CI | [Project examples](examples/projects/README.md) and [suites](examples/suites/README.md) | Target and case histories, stage diagnostics and JUnit |
| Test boundaries and fault detection | [Six techniques](docs/community/TECHNIQUES.md) and [mutation lab](examples/properties/README.md) | A control, a deliberate change and a repair |
| Investigate throughput, contention and recovery | [Performance](docs/community/PERFORMANCE.md) and [reliability](docs/community/RELIABILITY.md) | Measured workloads or explicitly labeled simulations |
| Check a compiler change | [Compiler lab](COMPATIBILITY.md) | A snapshot, diagnostics, proofs, execution comparisons and reduced failures |
| Teach one technique | [Write a first recipe](CONTRIBUTING.md#practice-writing-a-recipe) | An editable Markdown draft and an offline outline check |

Live examples currently use [Rattle 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) on prepared x86-64 Linux. The Python contributor workflow also runs on Windows and both Mac architectures. Testing the viewer on a platform establishes only the viewer behavior there.

## Now — make the first contribution reproducible

The [starter queue](https://github.com/karthik1219/rattle-testkit/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) tracks the work. These are the launch examples. Check their current status before picking one.

| Track | First change | Acceptance check |
| --- | --- | --- |
| QA and accessibility | [Keyboard walkthrough](https://github.com/karthik1219/rattle-testkit/issues/79) | Another reader can filter to attempt 2 and restore the full view |
| Developer testing | [Unknown CPU](https://github.com/karthik1219/rattle-testkit/issues/78), [failed worker](https://github.com/karthik1219/rattle-testkit/issues/80) or [paired violations](https://github.com/karthik1219/rattle-testkit/issues/82) | A deterministic Python test captures the missing case without a live compiler |
| Documentation | [Protect earlier output](https://github.com/karthik1219/rattle-testkit/issues/81) | A clean retry leaves both dashboards readable |

The next milestone is a first-time contributor taking a public task from reproduction to a reviewed PR, with a second person able to repeat the check.

## Next — validate adoption outside the examples

These are proposed experiments. Choose one in [Ideas](https://github.com/karthik1219/rattle-testkit/discussions/categories/ideas) before investing in a large implementation.

| Experiment | What would count as success |
| --- | --- |
| Community recipe | A contributor supplies a public control, defect and repair. A second person reproduces it and records the Testkit version and evidence source. |
| External project walkthrough | An unrelated public library uses the existing manifest format without runner changes. A deliberate defect and repair are visible by case in both HTML and JUnit. |
| Accessibility across platforms | A keyboard walkthrough and a screen reader check identify the same failed case. Publish browser, assistive technology, observations and any gaps. |
| Compiler migration | When a second compatible build is available, run the same lab revision and inputs with both binaries. Publish sanitized differences and explain missing evidence before claiming support. |

## Later — follow demonstrated needs

- Add another CI provider when a contributor has a real project, a minimal workflow and a way to verify report parity.
- Add new language techniques when an upstream example can be independently reproduced with a pinned compiler. Include a negative control.
- Consider a stable 1.0 interface after documenting supported version ranges, migration examples and the compatibility policy for reports and command options.

## How priorities change

Start a discussion with a testing question, who needs it, a small public example and how success could be observed. Link an existing issue if one already describes the work. Maintainers can use the [triage guide](docs/TRIAGE.md) to split accepted ideas into small tasks. Favor reproducible reports, missing coverage and work that helps multiple teams.

When a change lands, update its example and the relevant row here. Link the merged PR or [release notes](https://github.com/karthik1219/rattle-testkit/releases) and distinguish verified results from proposed work. The roadmap is open to revision as evidence arrives.
