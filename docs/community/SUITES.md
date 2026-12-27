# Upstream test map

**23 top-level areas contain 762 tracked BUILD.bazel files** below the [upstream tests directory](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests). Counts include subdirectories and exclude the root file itself. This describes repository structure, not executable targets, verified tests or coverage percentages. A build file can generate multiple tests or define only a library.

Start with **runner** for case reporting, **programs** for contracts and **errors** for diagnostic expectations. Inspect the individual rule and its inputs before any execution. Some areas contain unproved programs, expensive workloads or special host requirements.

| Area | BUILD files | Topic | Question for a contributor |
| --- | ---: | --- | --- |
| [alignment](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/alignment) | 2 | Layout and alignment | What alignment does the calling code expect? |
| [arrays](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/arrays) | 14 | Array operations | Compare lengths, cloned values and borrowed slices. |
| [buffer_lists](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/buffer_lists) | 3 | Vectored input and output | Check empty buffers and the observed byte count. |
| [config](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/config) | 1 | Build settings and limits | Keep stack settings and expected exits with each observation. |
| [deep](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/deep) | 1 | Nested source generation | Record the selected depth and whether the expected limit was reached. |
| [dialect](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/dialect) | 157 | Rust-style syntax and behavior | Hold the example fixed and change only its documented dialect. |
| [errors](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/errors) | 1 | Compiler diagnostics | Pair a rejection with its expected diagnostic and a working control. |
| [expansion](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/expansion) | 1 | Macro expansion | Check stdout against an independent, pinned reference. |
| [ffi](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/ffi) | 31 | Foreign interfaces | Separate observed interoperation from imported assumptions. |
| [files](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/files) | 7 | Filesystem behavior | Compare the expected bytes and relevant file position. |
| [first_programs](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/first_programs) | 26 | Example applications | Check the documented output without regenerating it from the candidate. |
| [generate](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/generate) | 1 | Benchmark source generation | Report workload dimensions and distinguish cold and warm builds. |
| [language](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/language) | 183 | Language behavior | Identify the construct and whether the rule actually requests a proof. |
| [library](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/library) | 57 | Library operations | Pick a small property with an independent expected value. |
| [main](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/main) | 1 | Entry point and return type | Interpret each exit using the wrapper’s declared expectation. |
| [outside](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/outside) | 1 | External Bazel module | Check whether the consumer can resolve the intended dependency. |
| [panic](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/panic) | 1 | Expected process termination | Confirm the wrapper expects this termination before labeling the result. |
| [programs](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs) | 172 | Contracts and behavior | Match a valid control with an intended rejection or expected return. |
| [prover](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/prover) | 88 | Proof obligations | Separate a specific rejected goal from an unavailable proof tool. |
| [random](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/random) | 2 | Generated programs | Keep the input and known expectation fixed across revisions. |
| [rules](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/rules) | 1 | Build rule behavior | Check which artifacts and prerequisites the rule actually uses. |
| [runner](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner) | 8 | Individual test execution | Separate ignored cases, case failures, target status and process expiry. |
| [unproved](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/unproved) | 3 | Builds without proof evidence | Keep the unproved label visible even when execution succeeds. |

## Pick the correct kind of evidence

- [Runner](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/README.md) describes individual cases and their relationship to proved or unproved builds. The included lab guides you through two expected-output fixtures.
- [Program variants](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/programs/README.md) can require a specific rejection and a harmless edit that still proves. Do not classify every failing subprocess as a product failure.
- [Language tests](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/language/README.md) include programs built without a proof verdict. Inspect the rule and retain that fact.
- [First programs](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/first_programs/README.md) and [generated programs](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/random/README.md) illustrate why an expected result needs an independent source.
- The [syntax test rules](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/syntax/tests/BUILD.bazel) live outside this directory. One runtime suite explicitly disables proofs. A separate manual theorem check serves a different purpose.

Review [the runner and diagnostics exercises](LABS.md) before choosing a live target. The catalog makes no blanket recommendation to execute the entire upstream tree.
