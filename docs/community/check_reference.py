"""Read-only reference checks. Requires Python 3.8+ and optionally local Git."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

PIN = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
ROOT = Path(__file__).resolve().parent


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def read_data(path):
    def unique(pairs):
        fields = dict(pairs)
        require(len(fields) == len(pairs), "duplicate field")
        return fields
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def check_catalog(data):
    require(data["revision"] == PIN, "revision mismatch")
    keys, families = data["keywords"], data["families"]
    require(len(keys) == len({w["word"] for w in keys}) == 56, "keyword inventory")
    require(sum(w["token"] == "Reserved" for w in keys) == 12, "reserved count")
    require({w["word"] for w in keys if w["dialect"]} ==
            {"requires", "ensures", "ghost", "gen"}, "dialect exceptions")
    require(all(w["meaning"] and w["exercise"] for w in keys), "missing exercise")
    require(len(families) == len({s["name"] for s in families}) == 23, "test families")
    require(sum(s["files"] for s in families) == 762, "build file inventory")
    print("Catalog checks passed. 56 entries, 12 reserved, 4 dialect exceptions, 23 families.")


def check_upstream(root, data):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args],
                                       stderr=subprocess.DEVNULL, timeout=30).decode("utf-8")

    def read(path):
        return git("show", PIN + ":rattle/" + path)

    source = read("compiler/syntax/src/keyword.rt")
    spec = read("compiler/syntax/specs/Internal/Keywords.antt")
    entries = []
    for line, text in enumerate(source.splitlines(), 1):
        match = re.search(r'\("([A-Za-z_]+)", TokenKind::(\w+)\)', text)
        if match:
            entries.append((*match.groups(), line))
    formal = [(bytes(map(int, numbers.split(","))).decode("ascii"), token)
              for numbers, token in re.findall(r"\(\[ ([0-9, ]+) \], TokenKind\.(\w+)\)", spec)]
    expected = [(e["word"], e["token"], e["line"]) for e in data["keywords"]]
    require(sorted(entries) == sorted(expected), "lexer source differs from catalog")
    require([(w, k) for w, k, _ in entries] == formal, "lexer and specification differ")
    paths = git("ls-tree", "-r", "--name-only", PIN, "--", "rattle/tests").splitlines()
    counts = Counter(s.split("/")[2] for s in paths
                     if s.endswith("/BUILD.bazel") and len(s.split("/")) > 3)
    require(dict(counts) == {s["name"]: s["files"] for s in data["families"]}, "family counts")
    print("Pinned Git source agrees with catalog and keyword specification.")
    for suite, expected_counts in (("endings", (2, 4, 0, 1)), ("expectations", (8, 4, 1, 0))):
        lines = read("tests/runner/" + suite + "/report.txt").splitlines()
        cases = [re.fullmatch(r"(ok|FAILED|ignored) +([a-z0-9_:]+)(?:: (.+))?", s)
                 for s in lines[:-1]]
        require(all(cases) and len({m[2] for m in cases}) == len(cases), "invalid fixture rows")
        require(all((m[1] == "FAILED") == bool(m[3]) for m in cases), "invalid fixture reason")
        totals = Counter(m[1] for m in cases)
        summary = (totals["ok"], totals["FAILED"], totals["ignored"],
                   sum(m[3] == "timed out" for m in cases))
        require(summary == expected_counts, "unexpected fixture totals")
        require(lines[-1] == "%d passed, %d failed" % summary[:2], "fixture footer mismatch")
        print("Expected fixture %s | %d pass, %d fail, %d ignored, %d case timeout(s)" %
              (suite, *summary))
    print("Read upstream source and expected fixtures only. No tests or proofs executed.")


def check_recording(root):
    phases = ("baseline", "regression", "recovery")
    names = {"stack::joins_threads", "stack::tests::starts_empty",
             "stack::tests::reads_private_fields",
             "stack::tests::nested::calls_both_impls_through_dyn"}
    changed = "stack::tests::nested::calls_both_impls_through_dyn"
    for phase in phases:
        data = read_data(root / "examples/stack-history" / (phase + ".json"))
        regression = phase == "regression"
        require(data["demo"] is False and data["target"] == "//tests/runner/stack:stack_test",
                "unexpected recording")
        require(len(data["runs"]) == 2 and data["passed"] == (0 if regression else 2)
                and data["failed"] == (2 if regression else 0)
                and data["result"] == ("ALL FAIL" if regression else "ALL PASS"), "phase totals")
        for index, run in enumerate(data["runs"], 1):
            require(run["run"] == index and run["exit_code"] == (3 if regression else 0),
                    "unexpected attempt")
            expected = {name: "fail" if regression and name == changed else "pass" for name in names}
            require(run["stack_cases"] == expected, "case history differs")
    print("Recorded stack example checked. Dynamic dispatch passed twice, failed twice, passed twice.")
    print("The three control cases passed all 18 observations. No live compiler execution.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rattle", type=Path, help="trusted outer Git clone containing the pinned commit")
    parser.add_argument("--testkit", type=Path, help="trusted Testkit root with examples/stack-history")
    args = parser.parse_args()
    try:
        data = read_data(ROOT / "catalog.json")
        check_catalog(data)
        if args.rattle:
            check_upstream(args.rattle, data)
        if args.testkit:
            check_recording(args.testkit)
    except (ValueError, OSError, KeyError, TypeError, IndexError, subprocess.SubprocessError):
        print("Reference check failed. Check the input roots, revision and expected data.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
