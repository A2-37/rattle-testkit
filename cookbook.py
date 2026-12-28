"""Run the six testing recipes in a disposable, prepared Rattle workspace."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple, Tuple

from compare_reports import read_report
from dashboard import render
from project_cases import read_project
from rattle_ci import ATTEMPTS


ROOT = Path(__file__).resolve().parent


class Change(NamedTuple):
    phase: str
    old: str
    new: str
    failures: Tuple[str, ...]  # Empty only for a rejected proof.


RECIPES = {
    "boundary": ("admission", [
        Change("defect", "inside < capacity", "inside <= capacity", ("at_capacity",)),
    ]),
    "partition": ("fares", [
        Change("defect", "        2\n", "        5\n", ("youth",)),
    ]),
    "negative": ("orders", [
        Change("defect", "count > 0 && count <= 12", "count <= 12", ("empty_order",)),
    ]),
    "contract": ("packing", [
        Change("defect", "    items / 10\n", "    items / 11\n", ()),
    ]),
    "mutation": ("gatepass", [
        Change("or", "badge && booking", "badge || booking", ("badge_only", "booking_only")),
        Change("equal", "badge && booking", "badge == booking", ("neither",)),
    ]),
    "regression": ("pages", [
        Change("defect", "rows / 10 + 1", "rows / 10", ("last_row_visible",)),
    ]),
}


def inject(source, change):
    """Apply one edit to the original implementation. Keep all tests fixed."""
    body, marker, tests = source.partition("#[test]")
    if not marker or body.count(change.old) != 1 or change.new == change.old:
        raise ValueError("recipe no longer matches the source")
    return body.replace(change.old, change.new) + marker + tests


def verify(folder, project, code, change):
    """Reject unrelated build errors, missing controls and partial detections."""
    failures = change.failures if change else ()
    proof = change is not None and not failures
    if proof:
        kind, bazel, expected = "verification_failure", 1, 2
    elif failures:
        kind, bazel, expected = "runtime_failure", 3, 1
    else:
        kind, bazel, expected = "passed", 0, 0
    diagnostics = json.loads((folder / "diagnostics.json").read_text(encoding="utf-8"))
    rows = [{"run": i, "kind": kind, "bazel_exit_code": bazel} for i in range(1, ATTEMPTS + 1)]
    if code != expected or diagnostics != {"schema": 1, "samples": {"candidate": rows}}:
        raise ValueError("unexpected stage or status")
    path = folder / "candidate.json"
    if proof:
        if path.exists():
            raise ValueError("unexpected completed sample")
        return None
    report = read_report(path)
    if any(report.get(k) != v for k, v in project.items()) or len(report["runs"]) != ATTEMPTS:
        raise ValueError("unexpected scope")
    cases = {name: "fail" if name.split("::")[-1] in failures else "pass"
             for name in project["case_names"]}
    if list(cases.values()).count("fail") != len(failures):
        raise ValueError("unknown case")
    for run in report["runs"]:
        if (run.get("outcome") != ("fail" if failures else "pass")
                or run.get("case_results") != cases):
            raise ValueError("unexpected case results")
    return report


def exercise(name, workspace, stage, output):
    package, changes = RECIPES[name]
    dest = stage / package
    shutil.copytree(ROOT / "examples/projects" / package, dest)
    manifest = dest / "testkit.json"
    project = read_project(manifest)
    project["target"] = project["target"].replace("//projects/", f"//{stage.name}/")
    manifest.write_text(json.dumps(project, indent=2) + "\n", encoding="utf-8")
    path = dest / "src/lib.rt"
    original = path.read_bytes()
    output.mkdir()
    history = []
    phases = [("control", None)] + [(c.phase, c) for c in changes] + [("repair", None)]
    try:
        for phase, change in phases:
            print(f"{name} / {phase}", flush=True)
            if change:
                modified = inject(original.decode("utf-8").replace("\r\n", "\n"), change)
                path.write_bytes(modified.encode("utf-8"))
            else:
                path.write_bytes(original)
            folder = output / phase
            command = [sys.executable, str(ROOT / "rattle_ci.py"), "--diagnose",
                       "--workspace", str(workspace), "--project", str(manifest),
                       "--output", str(folder)]
            if change:
                command.extend(["--baseline", str(output / "control/candidate.json")])
            # Expected failures belong to this lab, not a parent job summary.
            env = os.environ.copy()
            env.pop("GITHUB_STEP_SUMMARY", None)
            code = subprocess.run(command, env=env, stdout=subprocess.DEVNULL).returncode
            report = verify(folder, project, code, change)
            if report is not None:
                history.append(report)
            result = "all passed" if not change else ", ".join(change.failures) or "verification stage failed"
            print(f"  Matched {ATTEMPTS} attempts - {result}", flush=True)
    finally:
        path.write_bytes(original)
    (output / "history.html").write_text(render(history), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True, help="disposable inner module")
    parser.add_argument("--output", type=Path, required=True, help="new results folder")
    parser.add_argument("--only", choices=RECIPES, help="run just one technique")
    args = parser.parse_args(argv)
    try:
        workspace = args.workspace.resolve()
        if (not (workspace / "MODULE.bazel").is_file()
                or not os.access(workspace / "build/rattle", os.X_OK)
                or any((p / ".git").exists() for p in (workspace, *workspace.parents))):
            parser.error("use a prepared source snapshot outside Git with an existing compiler")
        args.output.mkdir(mode=0o700)
        stage = Path(tempfile.mkdtemp(prefix="cookbook_", dir=workspace))
        print(f"Staging packages under {stage.name}")
        for name in ([args.only] if args.only else RECIPES):
            exercise(name, workspace, stage, args.output / name)
    except (OSError, ValueError, KeyError, TypeError):
        print("Recipe incomplete. Check the last phase, local diagnostics and output location.",
              file=sys.stderr)
        return 2
    print("All selected recipes matched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
