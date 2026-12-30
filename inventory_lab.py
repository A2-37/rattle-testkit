"""Run the inventory control, boundary mutation and repair in a fresh package."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from compare_reports import read_report
from cookbook import Change, inject
from dashboard import render
from project_cases import read_project
from testkit import publish_text


ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT / "examples/inventory"
LIMIT = Change("defect", "quantity <= 12", "quantity < 12", ("order_limit", "inventory_balance"))


def check_sample(data, project, defect):
    """Check identities, exact failed cases, input order and the independent replay."""
    if (any(data.get(k) != v for k, v in project.items()) or data.get("seed_mode") != "sequence"
            or [r.get("seed") for r in data["runs"]] != [11, 12, 13]):
        raise ValueError("unexpected sample")
    for run in data["runs"]:
        failures = set(LIMIT.failures) if defect else set()
        if defect and run["seed"] == 12:
            failures.add("seeded_sale")
        cases = {name: "fail" if name.split("::")[-1] in failures else "pass"
                 for name in project["case_names"]}
        if (run.get("case_results") != cases or list(cases.values()).count("fail") != len(failures)
                or run.get("outcome") != ("fail" if defect else "pass")):
            raise ValueError("unexpected case results")
    first = data["runs"][0]
    expected = {key: first[key] for key in ("run", "seed", "exit_code", "outcome", "case_results")}
    if data.get("replay") != (expected if defect else None):
        raise ValueError("unexpected replay")


def exercise(workspace, output):
    stage = Path(tempfile.mkdtemp(prefix="warehouse_", dir=workspace))
    package = stage / "inventory"
    shutil.copytree(EXAMPLE, package)
    manifest = package / "testkit.json"
    project = read_project(manifest)
    project["target"] = f"//{stage.name}/inventory:inventory_test"
    manifest.write_text(json.dumps(project), encoding="utf-8")
    source = package / "src/lib.rt"
    original = source.read_bytes()
    changed = inject(original.decode("utf-8").replace("\r\n", "\n"), LIMIT).encode("utf-8")
    history = []
    env = os.environ.copy()
    env.pop("GITHUB_STEP_SUMMARY", None)
    try:
        for phase in ("control", "defect", "repair"):
            print(f"Inventory / {phase}", flush=True)
            defect = phase == "defect"
            source.write_bytes(changed if defect else original)
            folder = output / phase
            command = [sys.executable, str(ROOT / "rattle_ci.py"), "--workspace", str(workspace),
                       "--project", str(manifest), "--output", str(folder), "--seed", "11",
                       "--diagnose", "--replay-failure"]
            if history:
                baseline = "control" if defect else "defect"
                command.extend(["--baseline", str(output / baseline / "candidate.json")])
            status = subprocess.run(command, stdout=subprocess.DEVNULL, env=env).returncode
            if status != int(defect):
                raise ValueError("unexpected CI status")
            data = read_report(folder / "candidate.json")
            check_sample(data, project, defect)
            history.append(data)
    finally:
        source.write_bytes(original)
    publish_text(output / "history.html", render(history))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        workspace = args.workspace.resolve()
        if (not (workspace / "MODULE.bazel").is_file()
                or not os.access(workspace / "build/rattle", os.X_OK)
                or any((p / ".git").exists() for p in (workspace, *workspace.parents))):
            parser.error("use a prepared source snapshot outside Git with the existing compiler")
        args.output.mkdir(mode=0o700)
        exercise(workspace, args.output)
    except (OSError, KeyError, TypeError, ValueError):
        print("Inventory exercise incomplete. Check local diagnostics and the output path.", file=sys.stderr)
        return 2
    print("Control, expected failures, replay and repair matched. Open history.html.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
