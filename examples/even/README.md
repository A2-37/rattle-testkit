# Write your first Rattle test

Predict the answers for 0, 42 and 7, then read [the function and tests](src/lib.rt). A remainder of zero means the unsigned byte is even. The three `#[test]` functions check zero, a positive even value and an odd value. The [Bazel package](BUILD.bazel) declares the library and test target. [The public manifest](testkit.json) names every case that Testkit can put in a report.

Follow [Windows or Linux setup](../inventory/SETUP.md) first. From the **Testkit repository root** in Bash, stage the package in the new disposable module. Stop if the destination already exists.

```bash
export KIT="$PWD"
mkdir "$RATTLE_DIR/examples/even" && cp -R examples/even/. "$RATTLE_DIR/examples/even/"
```

Run from the **inner Rattle module**, where `MODULE.bazel` lives. The subshell returns to the Testkit root afterward.

```bash
(
  cd "$RATTLE_DIR" || exit 2
  bazel test --nocache_test_results //examples/even:even_test &&
  python3 "$KIT/testkit.py" --runs 2 -- bazel test --nocache_test_results //examples/even:even_test
)
```

On WSL using existing Rattle revision `3237c1496bb7566637d2bacf51c67d8c984d4e56`, the direct command passed and the repeated run printed `ALL PASS: 2/2 passed`. That summary counts two target invocations. Each exercised all three cases.

To practice, change only the disposable function's comparison to `!= 0`. Predict which cases will fail. Restore it before using [the inventory regression suite](../inventory/README.md). For individual case results, run this from the Testkit root with a new output path.

```bash
python3 rattle_ci.py --workspace "$RATTLE_DIR" --project examples/even/testkit.json \
  --output "$LAB/parity"
```
