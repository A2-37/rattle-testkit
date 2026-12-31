# What Rattle verifies and where testing helps

**Rattle is a Rust-like systems language with dependent types.** Its functions can describe what callers must establish and what a return guarantees. AnTT is the language and proof assistant used to express those obligations. Compiler proofs connect an intermediate program representation to an executable under explicit assumptions. QA still has a job at each boundary. [Project overview](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/README.md) · [Rattle compiler](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/README.md) · [AnTT](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/README.md)

## A function you can test on paper

The [halves example](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/halves/src/lib.rt) takes an unsigned byte. The caller must establish that the input is even. On return, adding the result to itself must recover the original input. The supplied implementation divides by two.

| Input or property | Expected observation | Why it matters |
| --- | --- | --- |
| 0 | 0 | Smallest valid input |
| 8 | 4 | Clear ordinary example |
| 254 | 127 | Largest even byte |
| 255 | Caller cannot rely on this contract | It is odd. A runtime exception is not promised. |
| Double each integer from 0 through 127, then halve it | Original integer recovered | 128 values span all valid even bytes. 128 iterations belong to one test case. |

A tester who expects a runtime failure for 255 is testing a different requirement. Pair a valid caller with a deliberately invalid one and ask for evidence of the specific unmet obligation. Missing dependencies or a failed compiler launch tell you nothing about that obligation.

The nearby [checked library](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/checked/src/lib.rt) checks that the quarter of eight agrees with half of four. Its [build rule](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/checked/BUILD.bazel) declares the other library only for tests. This separates a dependency check from the arithmetic check. The [suite walkthrough](COOKBOOK.md) records a live control, a deliberate defect and its repair.

## Optional live arithmetic check

After [preparing a disposable workspace](../../examples/projects/README.md#prepare-a-disposable-workspace), run this from the Testkit root in Bash. Keep Bazel output private.

```bash
kit="$PWD"
(
  cd "$RATTLE_DIR" || exit 2
  python3 "$kit/testkit.py" --runs 2 -- bazel test --nocache_test_results \
    --flaky_test_attempts=1 --test_output=all //tests/runner/halves:halves_test
)
```

**Live on WSL2, Rattle `3237c1496bb7566637d2bacf51c67d8c984d4e56`.** Both uncached target runs passed. Each reported three passes and zero failures. `undoes_doubling` checked all 128 inputs in one case. `keeps_zero` returned zero and `halves_a_boxed_number` checked that the boxed half of eight was four. The existing compiler was used. The two successful executions describe runtime behavior. They do not independently verify proof terms or imply that Bazel repeated every build action. Compare this with the [packing contract exercise](TECHNIQUES.md), where verification prevents the test from running.

## Follow a claim through the system

| Boundary | What is established | What to check independently |
| --- | --- | --- |
| Requirement → contract | A human chooses a property and its assumptions. | Use boundary examples and a small, independently calculated oracle. A weak statement can still be proved. |
| Source → MIR | The front end translates source to the compiler’s intermediate representation. Correct translation is trusted. | Compare observable behavior across dialects and compilation modes. Avoid comparing MIR text for equality. |
| MIR → proof | The compiler turns contractual and safety conditions into obligations. AnTT checks proof terms. | Record the property, proof mode, assumptions and proof result separately from runtime output. |
| MIR → executable | The backend relates a proved program to execution on a specified machine model under its hypotheses. | Compare target results with an interpreter and a simple reference example. An agreement is empirical evidence. |
| Model → machine | The model describes x86 and Linux behavior subject to assumptions. | Record the host, target revision, resources and runtime outcome. Resource exhaustion or blocked I/O can still matter. |
| Build → report | Build rules, caches, the harness and Testkit transform evidence. | Require the expected target, a fresh event, valid counts and an explanation of what was excluded. |

Sources include the [front-end reference](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/reference/README.md), [backend refinement](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/compiler/backend/refinement/README.md), [model overview](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/x86-model/README.md), [Linux assumptions](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/x86-model/x86-user/docs/CLAIM.md) and [detailed threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL_DETAILS.md).

## Concepts to connect to a QA task

| Term | Meaning for an investigation |
| --- | --- |
| Dependent type | A type can depend on a value. Look for the invariant that relates the two. |
| Specification and oracle | The specification states intended behavior. A test oracle determines the expected observation for a particular case. Derive a control independently. |
| Precondition and postcondition | A valid caller supplies the first. A normal return supplies the second. An ordinary postcondition alone does not ensure termination. |
| Proof obligation | A particular statement the checker needs. An unresolved obligation may reflect missing reasoning, an unsupported feature or a genuine defect. |
| MIR | Mid-level intermediate representation. A source translation error could leave a valid proof about the wrong behavior. |
| Linear value and Drop | A linear value needs to be consumed unless the relevant drop behavior is available. Test early returns and pattern arms. |
| Borrowing and pinning | Borrowing limits access. Pinning constrains movement. Check references that survive a suspension point. |
| Totality and liveness | Check which call or poll must finish. Scheduling and I/O assumptions matter. A time budget is a separate runtime expectation. |
| Invariant and measure | One describes what persists between steps. The other can justify progress. Test zero, one and many iterations. |
| Ghost state | Logical information supports reasoning. Do not expect it to appear as runtime data. |
| Axiom and foreign interface | A foreign contract can be assumed. Record that dependency and avoid claiming a theorem for a linked foreign executable. |
| Dialect | A file’s rules can change treatment of contracts, integer operations, indexing and identifiers. Record the file mode with every expectation. |
| Baseline generator | An upstream code-generation mode. This differs from a Testkit baseline, which is an earlier report used for comparison. |
| Bootstrap | The compiler builds itself through stages. Matching stage outputs and a green application suite answer different questions. |
| Test-result caching | Reusing compiled dependencies can save work. A fresh target sample still requires execution of that test. |

[Guide](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/GUIDE.md) · [Language reference](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/REFERENCE.md) · [Proofs by hand](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/BY_HAND.md) · [AnTT primer](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/antt/docs/primer.md) · [Rust dialect](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/dialect/README.md) · [Bootstrap](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/bootstrap/README.md)

## Where a community test kit adds value

- **Requirement quality.** Start from the [expression compiler](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/examples/exprc/README.md). Hand-evaluate a tiny expression and compare its result with the example’s interpreter and executable on a prepared host.
- **Implementation equivalence.** The [zlib example](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/examples/zlib/README.md) offers multiple implementations. Propose a fixed corpus, round-trip checks and a cross-reader. A matching round trip alone can miss a defect shared by both directions.
- **Numerical behavior.** In the [ray tracer](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/examples/ray_tracer/README.md), record the scene and parameters, choose an image comparison metric in advance, and separate visual quality from throughput. These are proposed experiments.
- **Review of changing assumptions.** Pin source and fixtures. When a revision changes the lexer, suite membership, diagnostic format or theorem assumptions, require a review before reusing previous expectations.

## Research record

The [compiler lab](COMPATIBILITY.md) separates an accepted theorem from a correct requirement and compares the MIR interpreter with generated native code.

The [reliability lab](RELIABILITY.md) illustrates how a synchronization error can violate a shop requirement even when arithmetic obligations hold.

Use the [performance lab](PERFORMANCE.md) to separate theorem and verdict actions from application runtime.

This guide follows [Rattle 3237c14](https://github.com/anthropics/rattle/tree/3237c1496bb7566637d2bacf51c67d8c984d4e56) and [Testkit f4e934d](https://github.com/karthik1219/rattle-testkit/tree/f4e934dbe0d3e46e66b8a5912aa8f83ab3c663fd). Testkit includes [verified Bazel outcomes](https://github.com/karthik1219/rattle-testkit/pull/44) and [project case history](https://github.com/karthik1219/rattle-testkit/pull/45). Try the [testing cookbook](COOKBOOK.md) to connect these checks to the language.

The primary sources are the compiler, test fixtures, upstream documentation, [research bibliography](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/RELATED_WORK.md) and [threat model](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/docs/THREAT_MODEL.md). A dedicated Rattle paper could not be verified for this snapshot.

The bibliography links Rattle’s design to earlier work on Rust-style reasoning, verification of compiler transformations, type theory and processor modeling. This guide maps the pinned release and selected source examples. It makes no claim of a line-by-line review of every dependency, referenced paper or proof. The keyword inventory is exhaustive for the pinned compiler table. Exercises are proposed probes unless explicitly labeled otherwise.
