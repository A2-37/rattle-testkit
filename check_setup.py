"""Inspect the local Rattle stack setup without running Bazel or the compiler."""
import argparse
import os
from pathlib import Path
import shutil
import sys


def is_file(path):
    try:
        return path.is_file()
    except OSError:
        return False


def checks(workspace):
    if shutil.which("bazel"):
        yield True, "Bazel found on PATH."
    elif shutil.which("bazelisk"):
        yield False, "Bazelisk found. Put it on PATH under the executable name bazel."
    else:
        yield False, "Bazel missing. Install Bazelisk as bazel on PATH in this shell."

    if not workspace:
        yield False, "Set RATTLE_DIR or pass --workspace pointing to the inner Rattle folder."
        return
    root = Path(workspace)
    if not is_file(root / "MODULE.bazel"):
        if is_file(root / "rattle/MODULE.bazel"):
            yield False, "Outer checkout detected. Select its rattle subfolder and retry."
        else:
            yield False, "Select a readable inner Rattle folder containing MODULE.bazel."
        return
    yield True, "Workspace marker MODULE.bazel found."
    if is_file(root / "tests/runner/stack/BUILD.bazel"):
        yield True, "Stack BUILD.bazel found."
    else:
        yield False, "Missing tests/runner/stack/BUILD.bazel. Check the upstream revision."

    compiler = root / "build/rattle"
    if not is_file(compiler):
        yield False, "Missing build/rattle. Select an existing built checkout or see the upstream build guide."
    elif not os.access(compiler, os.X_OK):
        yield False, "build/rattle is not executable. Check file permissions and mount options."
    else:
        yield True, "Executable build/rattle found."


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--workspace", default=os.environ.get("RATTLE_DIR"),
                        help="inner Rattle folder (defaults to RATTLE_DIR)")
    args = parser.parse_args()
    print("Setup check only. No live tests run.")
    ready = True
    for ok, message in checks(args.workspace):
        print("[OK]" if ok else "[FIX]", message)
        ready = ready and ok
    if ready:
        print("Prerequisites found. For live verification, set RATTLE_DIR to this folder and run python3 verify_live.py.")
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
