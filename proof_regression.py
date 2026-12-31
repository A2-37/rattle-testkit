"""Compare theorem obligations, typing checks and independent packing tests."""
import argparse
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import url2pathname

from compatibility import digest, save_report
from compiler_lab import events_for, invoke, test_batch
import stack_cases

# Implementation, postcondition, optional precondition and required proof outcome.
SCENARIOS = {
    "control": ("items / 10", "result ≡ items / 10", "", "accepted"),
    "wrong_divisor": ("items / 11", "result ≡ items / 10", "", "returns"),
    "changed_rule": ("items / 11", "result ≡ items / 11", "", "accepted"),
    "weak": ("items / 11", "result ≡ result", "", "accepted"),
    "strong": ("items / 11", "result ≡ items / 10", "", "returns"),
    "restricted": ("0", "result ≡ items / 10", "items < 10", "accepted"),
    "relaxed": ("0", "result ≡ items / 10", "items < 11", "returns"),
    "bounded_add": ("items + 1", "result ≡ items + 1", "items < 255", "accepted"),
    "overflow": ("items + 1", "result ≡ items + 1", "", "overflow"),
    "bounded_sub": ("items - 1", "result ≡ items - 1", "0 < items", "accepted"),
    "underflow": ("items - 1", "result ≡ items - 1", "", "underflow"),
    "repair": ("items / 10", "result ≡ items / 10", "", "accepted"),
}
RUNTIME = {"control": "pass", "changed_rule": "boundary_failure",
           "weak": "boundary_failure", "repair": "pass"}
NAMES = ("packing::partial_box", "packing::exact_box", "packing::largest_order")
PACKING = Path(__file__).resolve().parent / "examples/projects/packing"
GOALS = {"returns": "returns", "overflow_add-result": "overflow", "overflow_sub-result": "underflow"}
PROOFS = ("accepted", "returns", "overflow", "underflow", "resource_limit", "timeout",
          "other_error", "unobserved", "inconsistent", "unavailable")
TESTS = ("pass", "boundary_failure", "other_failure", "timeout", "unobserved",
         "unavailable", "inconsistent", "not_requested")


def stage(folder, name):
    body, post, pre, _ = SCENARIOS[name]
    (folder / "src").mkdir(parents=True)
    shutil.copytree(PACKING / "proofs", folder / "proofs")
    shutil.copyfile(PACKING / "BUILD.bazel", folder / "BUILD.bazel")
    original = (PACKING / "src/lib.rt").read_text(encoding="utf-8")
    tests = original[original.index("#[test]"):] if name in RUNTIME else ""
    condition = "    requires { " + pre + " }\n" if pre else ""
    source = ("#[total]\npub fn boxes(items: u8) -> u8\n" + condition
              + "    ensures { " + post + " }\n{\n    " + body + "\n}\n\n" + tests)
    (folder / "src/lib.rt").write_text(source, encoding="utf-8")


def obligation(text, package):
    if re.search(r"out of memory|resource exhausted|out of fuel|memory limit", text, re.I):
        return "resource_limit"
    if re.search(r"timed out|deadline exceeded", text, re.I):
        return "timeout"
    errors = re.findall(r"^error: (.*)$", text, re.M)
    goals = re.findall(r"^    goal ([^,]+), line \d+ :", text, re.M)
    if (errors != ["`boxes` has goals that its tactic doesn't prove"]
            or not re.search(r"^ --> " + re.escape(package) + r"/src/lib\.rt:\d+:\d+$", text, re.M)
            or not text.rstrip().endswith("found 1 error") or len(goals) != 1):
        return "other_error"
    return GOALS.get(goals[0], "other_error")


def local_error(root, action, start):
    uri = urlsplit(action.get("stderr", {}).get("uri", ""))
    path = Path(url2pathname(uri.path))
    parent = (root / "bazel-out/_tmp/actions").resolve()
    if (uri.scheme != "file" or uri.netloc or uri.query or uri.fragment
            or path.parent != parent or not re.fullmatch(r"stderr-\d+", path.name)
            or path.is_symlink() or not path.is_file() or path.stat().st_mtime_ns < start):
        return ""
    with path.open("rb") as handle:
        raw = handle.read(65537)
    return raw.decode("utf-8") if len(raw) <= 65536 else ""


def observe(root, events, label, start):
    actions = events_for(events, "actionCompleted", label)
    targets = events_for(events, "targetCompleted", label)
    if len(targets) != 1:
        return "unobserved"
    target = targets[0]
    config = target["id"]["targetCompleted"].get("configuration")
    steps = {}
    for event in actions:
        action = event["action"]
        kind = action["type"]
        if kind not in ("RattleTheorem", "RattleTyping"):
            continue
        if (not config or action.get("configuration") != config or action.get("label") != label
                or event["id"]["actionCompleted"].get("configuration") != config or kind in steps):
            return "inconsistent"
        if not action.get("startTime") or not action.get("endTime"):
            return "unobserved"
        steps[kind] = action
    theorem = steps.get("RattleTheorem")
    typing = steps.get("RattleTyping")
    if not theorem:
        return "unobserved"
    built = target["completed"].get("success", False)
    if theorem.get("success") is True:
        if not typing:
            return "unobserved"
        if (built is True and typing.get("success") is True
                and not theorem.get("exitCode") and not typing.get("exitCode")):
            return "accepted"
        return "inconsistent"
    if built or typing or theorem.get("exitCode") != 1:
        return "inconsistent"
    message = local_error(root, theorem, start)
    return obligation(message, label[2:].split(":")[0]) if message else "unobserved"


def runtime(root, label, result, start):
    if not result:
        return "unobserved"
    if result["status"] == "TIMEOUT":
        return "timeout"
    code = 0 if result["status"] == "PASSED" else 3
    cases = stack_cases.collect(root, result, code, start, label, NAMES)
    if not cases:
        return "unobserved"
    pattern = [cases[key] for key in NAMES]
    if pattern == ["pass"] * 3:
        return "pass"
    if pattern == ["pass", "fail", "fail"]:
        return "boundary_failure"
    return "other_failure"


def matched(row):
    name = row["case"]
    return (row["proof"] == SCENARIOS[name][-1]
            and row["runtime"] == RUNTIME.get(name, "not_requested"))


def run(root):
    identity = digest(root / "build/rattle")
    with TemporaryDirectory(dir=root, prefix="proof_lab_") as tmp:
        folder = Path(tmp)
        labels = {name: f"//{folder.name}/{name}:packing" for name in SCENARIOS}
        for name in labels:
            stage(folder / name, name)
        code, events, start = invoke(root, "build", list(labels.values()))
        rows = []
        for name, label in labels.items():
            outcome = code if isinstance(code, str) else observe(root, events, label, start)
            rows.append({"case": name, "proof": outcome, "runtime": "not_requested"})
        if code == 0 and any(row["proof"] in GOALS.values() for row in rows):
            raise ValueError("contradictory build")
        status, results, start = test_batch(root, [labels[n] + "_test" for n in RUNTIME])
        for row in rows:
            if row["case"] in RUNTIME:
                label = labels[row["case"]] + "_test"
                row["runtime"] = (runtime(root, label, results.get(label), start)
                                  if results else status)
        return {"schema": "rattle-proofs/1", "compiler_sha256": identity, "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = run(args.workspace.resolve())
        save_report(args.output, report)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("Check the disposable module, Bazel events and unused output.", file=sys.stderr)
        return 2
    count = sum(map(matched, report["cases"]))
    print(f"{count}/{len(SCENARIOS)} proof scenarios matched")
    return int(count != len(SCENARIOS))


if __name__ == "__main__":
    sys.exit(main())
