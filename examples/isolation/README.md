# Does a new process reset my test?

A fresh process starts with new in-memory state. Shared files, ports, service data and Bazel servers can outlive it. Choose a control that exposes the difference.

## Reproduce a file leak without a compiler

From the Testkit root in Bash, use a new working folder. The [probe](probe.py) creates a marker exclusively and fails if a previous attempt left one. The first batch intentionally exits 1.

```bash
kit="$PWD"
lab="$(mktemp -d)"
(cd "$lab" && python3 "$kit/testkit.py" --runs 3 -- python3 "$kit/examples/isolation/probe.py")
(cd "$lab" && python3 "$kit/testkit.py" --isolated-cwd --runs 3 -- python3 "$kit/examples/isolation/probe.py")
```

Expect exits 0, 1, 1 in the shared folder and 0, 0, 0 with individual working directories. Inspect the original marker. Isolation leaves it intact. An absolute path to shared data can still leak state.

- `--attempt-dir` provides a new `TESTKIT_ATTEMPT_DIR` for a cooperating command. Its current directory stays unchanged.
- `--isolated-cwd` also starts the command there. Use absolute paths for tools and inputs. Both options apply to custom commands, including replays. Temporary folders are removed on normal completion. Keep evidence elsewhere.
- Omit both options for a Bazel target. Bazel must find its prepared workspace.

## Choose the child environment

Commands inherit the parent environment by default. Use `--clean-env` to start with no inherited entries. Add `--pass-env NAME` once per needed parent variable. Unknown names fail before launch. Testkit controls its own seed and attempt directory. These settings also apply on replay. Reports omit the environment. A child can still print sensitive data in its own output.

```bash
python3 testkit.py --clean-env --pass-env PATH --seed 3 --runs 2 -- \
  python3 -c 'import os;print(os.environ["TESTKIT_SEED"])'
```

On Windows use `py` to start Testkit and an absolute interpreter path for the child. Include `--pass-env SystemRoot` for programs that require it. Some programs need temporary directory variables. Runtimes may create their own variables. Prefer explicit paths and try a harmless probe first.

An allowlist is **not a sandbox**. Run trusted commands only. Files, user permissions, network access, cached credentials and existing services remain available. The Bazel client can read configuration from HOME. Environment selection cannot reset a shared Bazel server or define which variables a Bazel rule passes to a test. Use explicit test environment flags where appropriate. Avoid exporting credentials into test environments.

## Inspect Rattle thread-local state

Read the [pinned exit-level fixture](https://github.com/anthropics/rattle/blob/3237c1496bb7566637d2bacf51c67d8c984d4e56/rattle/tests/runner/exit_level/src/lib.rt). Its test-only key holds a byte per thread. `starts_empty` replaces the value with one and expects the previous value to be absent. Calling the same replacement twice on that thread without clearing the key would observe the stored value on the second call. That last scenario is a prediction. The upstream test performs only one replacement.

In a [prepared Linux or WSL workspace](../projects/README.md#prepare-a-disposable-workspace), repeat the target from the Testkit root.

```bash
python3 testkit.py --rattle-dir "$RATTLE_DIR" --runs 3 \
  --rattle-target //tests/runner/exit_level:exit_level_test
python3 testkit.py --clean-env --pass-env PATH --pass-env HOME --pass-env USER \
  --rattle-dir "$RATTLE_DIR" --runs 2 --rattle-target //tests/runner/exit_level:exit_level_test
```

On the pinned WSL build the ordinary batch passed 3/3 and the allowlisted batch passed 2/2. The test cache was disabled. Each new test process starts without the previous process's thread-local value. These observations do not exercise two replacements on the same thread or establish that no external state persisted. Your host may require additional variables for its toolchain.
