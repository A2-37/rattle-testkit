"""Compare example tests with seeded, model-based Rattle checks on byte inputs."""
import argparse
import json
import os
from pathlib import Path
import random
import shutil
import sys
import tempfile

from cookbook import Change, inject
from project_cases import read_project
from rattle_ci import ATTEMPTS, measure, save_sample
from testkit import MAX_SEED, publish_text


ROOT = Path(__file__).resolve().parent
EDGES = (0, 1, 5, 6, 9, 10, 11, 12, 13, 17, 18, 255)
# Function, examples from the project, independent model, single-site edits.
MODELS = {
    "orders": ("accepts", [0, 6, 13], lambda x: x in range(1, 13), [
        ("empty", "count > 0 && count <= 12", "count <= 12"),
        ("limit", "count <= 12", "count < 12"),
        ("either", "&&", "||"),
    ]),
    "fares": ("price", [3, 12, 40], lambda x: 5 if x >= 18 else 2 if x >= 6 else 0, [
        ("free", "age < 6", "age <= 6"),
        ("adult", "age < 18", "age <= 18"),
        ("youth", "        2\n", "        5\n"),
    ]),
    "pages": ("page_count", [0, 20, 21], lambda x: (x + 9) // 10, [
        ("round", "rows / 10 + 1", "rows / 10"),
        ("exact", "rows % 10 == 0", "rows % 10 != 0"),
        ("special", "rows % 10 == 0", "rows == 201 || rows % 10 == 0"),
    ]),
}


def generate(seed, size):
    if type(seed) is not int or not 0 <= seed <= MAX_SEED or not len(EDGES) <= size <= 256:
        raise ValueError("invalid generation plan")
    rest = [x for x in range(256) if x not in EDGES]
    random.Random(seed).shuffle(rest)
    return list(EDGES) + rest[:size - len(EDGES)]


def stage_tests(stage, inputs):
    template = ROOT / "examples/seeded"
    build = (template / "BUILD.bazel").read_text(encoding="utf-8")
    (stage / "BUILD.bazel").write_text(build.replace("seeded", "probes"), encoding="utf-8")
    shutil.copytree(template / "proofs", stage / "proofs")
    source = []
    names = []
    for project, (symbol, examples, model, edits) in MODELS.items():
        original = (ROOT / "examples/projects" / project / "src/lib.rt").read_text(encoding="utf-8")
        variants = {"control": original}
        for name, old, new in edits:
            variants[name] = inject(original, Change(name, old, new, ()))
        for variant, code in variants.items():
            function = f"{project}_{variant}"
            body = code.split("#[test]")[0]
            if body.count(f"fn {symbol}(") != 1:
                raise ValueError("unexpected implementation")
            source.append(body.replace(f"fn {symbol}(", f"fn {function}("))
        for suite, values in (("examples", examples), ("properties", inputs)):
            table = f"{project}_{suite}"
            kind = "bool" if project == "orders" else "u8"
            pairs = ", ".join(f"({x}, {str(model(x)).lower()})" for x in values)
            source.append(f"fn {table}() -> [(u8, {kind}); {len(values)}] {{ [{pairs}] }}\n")
            for variant in variants:
                function = f"{project}_{variant}"
                name = f"{function}_{suite}"
                names.append(f"probes::{name}")
                source.append(f"""
#[test]
fn {name}() {{
    for (input, expected) in {table}() {{
        assert_eq!({function}(input), expected);
    }}
}}
""")
    (stage / "src").mkdir()
    (stage / "src/lib.rt").write_text("\n".join(source), encoding="utf-8")
    manifest = stage / "testkit.json"
    manifest.write_text(json.dumps({"target": f"//{stage.name}:probes_test",
                                    "case_id": "properties-v1", "case_names": names}), encoding="utf-8")
    return read_project(manifest)


def score(report, project):
    """A kill needs three consistent runtime failures and green controls."""
    runs = report["runs"]
    if len(runs) != ATTEMPTS or any(report.get(k) != v for k, v in project.items()):
        raise ValueError("wrong sample")
    cases = runs[0].get("case_results")
    if (not cases or set(cases) != set(project["case_names"])
            or set(cases.values()) - {"pass", "fail"}):
        raise ValueError("incomplete case evidence")
    failed = "fail" in cases.values()
    for run in runs:
        if (run.get("outcome") != ("fail" if failed else "pass")
                or run["exit_code"] != (3 if failed else 0) or run.get("case_results") != cases):
            raise ValueError("unconfirmed or inconsistent results")
    results = {}
    for suite in ("examples", "properties"):
        mutants = {}
        for name, (_, _, _, edits) in MODELS.items():
            if cases[f"probes::{name}_control_{suite}"] != "pass":
                raise ValueError("control failed")
            for edit, *_ in edits:
                key = f"{name}_{edit}"
                detected = cases[f"probes::{key}_{suite}"] == "fail"
                mutants[key] = "killed" if detected else "survived"
        results[suite] = {"killed": list(mutants.values()).count("killed"),
                          "total": len(mutants), "mutants": mutants}
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--size", type=int, default=32, help="unique inputs per property, 12 to 256")
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        inputs = generate(args.seed, args.size)
        workspace = args.workspace.resolve()
        if (not (workspace / "MODULE.bazel").is_file()
                or not os.access(workspace / "build/rattle", os.X_OK)
                or any((p / ".git").exists() for p in (workspace, *workspace.parents))):
            parser.error("use a prepared source snapshot outside Git with an existing compiler")
        args.output.mkdir(mode=0o700)
        stage = Path(tempfile.mkdtemp(prefix="property_", dir=workspace))
        project = stage_tests(stage, inputs)
        diagnostics = {}
        report = measure(workspace, project["target"], ROOT / "testkit.py", "candidate",
                         project, diagnostics)
        save_sample(args.output / "sample", report, None, project, diagnostics, "properties")
        results = score(report, project)
        summary = {"schema": 1, "seed": args.seed, "inputs": inputs, "results": results}
        publish_text(args.output / "mutation.json", json.dumps(summary, indent=2) + "\n")
    except (OSError, ValueError, KeyError, TypeError):
        print("Lab incomplete. Check the plan, prepared module, local evidence and new output path.",
              file=sys.stderr)
        return 2
    for suite, row in results.items():
        survivors = [k for k, v in row["mutants"].items() if v == "survived"]
        print(f"{suite} killed {row['killed']}/{row['total']}. Survived: {', '.join(survivors) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
