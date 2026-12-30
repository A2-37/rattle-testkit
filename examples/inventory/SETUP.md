# Find a prepared Rattle workspace

## Python-only path

For the [recorded exercise](../../docs/community/README.md), use Python 3.8+ from the Testkit root. In Windows PowerShell run `py check_contributors.py`. In a Linux shell use `python3 check_contributors.py`. The live test is intentionally skipped. Open `docs/community/index.html` locally to explore the guide. No WSL or compiler is required for this path.

## Live checks from Windows

Use a prepared WSL2 distribution. List its name and version in PowerShell, then enter that distribution. Replace Ubuntu if needed.

```powershell
wsl.exe --list --verbose
wsl.exe --distribution Ubuntu
```

Continue in Bash inside WSL. Native Linux users start here. Use the **Linux** filesystem for the Rattle checkout, compiler, working copy and test output. A Windows drive mount can have different case sensitivity, permissions and symlink behavior. Avoid passing a Linux path to Windows Python.

## Check the tools before running tests

Replace these example paths with the actual Testkit and outer Rattle checkouts. Quote paths, including paths with spaces. Run the following from Bash.

```bash
export KIT="$HOME/source/rattle-testkit"
export UPSTREAM="$HOME/source/Rattle checkout"
cd "$KIT" || exit 2
type -a python3 bazel
python3 -c 'import sys; print(sys.executable)'
test -f "$UPSTREAM/rattle/MODULE.bazel" && echo "Inner module located"
python3 check_setup.py --workspace "$UPSTREAM/rattle"
```

The first Linux `python3` on PATH launches Testkit. Its child launches `bazel` from the same environment. The setup check inspects files and permissions without executing the compiler. Keep machine-specific paths private.

| Observation | Check | Next step |
| --- | --- | --- |
| Outer checkout detected | `test -f "$UPSTREAM/rattle/MODULE.bazel"` | Select the inner `rattle` folder, one level below the clone |
| Missing compiler | `test -f "$UPSTREAM/rattle/build/rattle"` | Locate the matching existing build. Stop if it is unavailable |
| Compiler present but not executable | `test -x "$UPSTREAM/rattle/build/rattle"` | Inspect Linux permissions and mount options. Use a trusted executable on the Linux filesystem |
| Bazel missing | `command -v bazel` and `command -v bazelisk` | Ensure the Linux Bazelisk executable is available as `bazel` in this shell |
| Windows interpreter selected | Inspect the path printed by Python | Return to the WSL shell and select the Linux interpreter |

## Prepare the disposable module

Use the current [pinned prerequisites](../projects/README.md#prepare-a-disposable-workspace), including the existing compiler from the same upstream revision. From the Testkit root run the following once per new lab.

```bash
export LAB="$(mktemp -d)"
bash examples/projects/prepare.sh "$UPSTREAM" "$LAB/source"
export RATTLE_DIR="$LAB/source/rattle"
python3 check_setup.py --workspace "$RATTLE_DIR"
```

Only proceed when preparation and setup succeed. Preparation exports the pinned sources, copies the existing compiler and installs the six original examples. It leaves the upstream checkout alone. Bazel can still build libraries and harnesses. Keep the lab outside Git. Continue to [the parity example](../even/README.md) or [the inventory lab](README.md).
