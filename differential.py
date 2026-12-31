"""Compare five Rattle execution paths with independent expected results."""
import argparse
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

from compatibility import digest, save_report
from compiler_lab import test_batch

MODES = {"interpreter": "_interpreter_test", "default": "_test", "baseline": ".baseline_test",
         "o3": ".o3_test", "o3_crates": ".o3_crates_test"}
OUTCOMES = ("match", "status_mismatch", "output_mismatch", "timeout", "unobserved",
            "unavailable", "inconsistent", "unsupported", "test_error")
PROGRAMS = {
    "packing": ("let items = 255u8;\n    let score = items / 10;", 255 // 10),
    "inventory": ("""let mut score = 20u8;
    for n in [4u8, 21, 6] {
        if n <= score { score = score - n; }
    }""", 20 - 4 - 6),
    "sorted_pair": ("""let a = 9u8;
    let b = 2u8;
    let (low, high) = if a < b { (a, b) } else { (b, a) };
    let score = low * 10 + high;""", int("".join(map(str, sorted([9, 2]))))),
    "text": ("""let mut score = 0u8;
    for b in "rattle testkit".bytes() {
        if b == b't' { score = score + 1; }
    }""", "rattle testkit".count("t")),
    "collection": ("""let values = [2u8, 3, 5, 7];
    let mut score = 0u8;
    for i in 0..values.len() { score = score + values[i]; }""", sum([2, 3, 5, 7])),
}


def stage(folder, name, mutant):
    body, score = PROGRAMS[name]
    if mutant and name == "packing":
        body = body.replace("/ 10", "/ 11")
    (folder / "src").mkdir(parents=True)
    (folder / "src/main.rt").write_text(
        '#[unconfined]\nfn main() -> u8 {\n    ' + body
        + '\n    println!("{score}");\n    score\n}\n', encoding="utf-8")
    (folder / "answer").write_bytes(f"{score}\n".encode("ascii"))
    (folder / "BUILD.bazel").write_text(
        'load("//tests:defs.bzl", "program_test")\n'
        f'program_test(name = "score", status = {score}, output = "answer", '
        'optimize_too = True, proved = False, deps = ["//library/std"])\n', encoding="utf-8")


def classify(mode, expected, status, log):
    if status == "TIMEOUT":
        return "timeout", None
    word = "returned" if mode == "interpreter" else "exited with"
    values = re.findall("^" + word + r" ([0-9]{1,3})$", log, re.M)
    if len(values) != 1 or int(values[0]) > 255:
        return "unobserved", None
    value = int(values[0])
    if status == "PASSED":
        return ("match" if value == expected else "inconsistent"), value
    if status != "FAILED":
        return "inconsistent", value
    if value != expected:
        return "status_mismatch", value
    if re.search(r" differ: byte |^cmp: EOF on ", log, re.M):
        return "output_mismatch", value
    return "test_error", value


def observe(root, target, mode, expected, result, start):
    if not result:
        return "unobserved", None
    if result["status"] == "TIMEOUT":
        return "timeout", None
    package, name = target[2:].split(":")
    parent = (root / "bazel-testlogs").resolve()
    path = parent / package / name / "test.log"
    logs = [entry.get("uri") for entry in result.get("testActionOutput", [])
            if entry.get("name") == "test.log"]
    if (not path.is_file() or path.resolve() != path or logs != [path.as_uri()]
            or path.stat().st_mtime_ns < start):
        return "unobserved", None
    with path.open("rb") as stream:
        raw = stream.read(65537)
    log = raw.decode("utf-8", errors="replace")
    if len(raw) > 65536 or log.splitlines().count("Executing tests from " + target) != 1:
        return "unobserved", None
    return classify(mode, expected, result["status"], log)


def run(root, mutant=False):
    identity = digest(root / "build/rattle")
    targets = {}
    with TemporaryDirectory(dir=root, prefix="diff_lab_") as tmp:
        folder = Path(tmp)
        for program in PROGRAMS:
            stage(folder / program, program, mutant)
            for mode, suffix in MODES.items():
                targets[f"//{folder.name}/{program}:score{suffix}"] = program, mode
        if (root / "tests/defs.bzl").is_file():
            status, results, start = test_batch(root, list(targets))
        else:
            status, results, start = "unsupported", {}, 0
        rows = []
        for target, (name, mode) in targets.items():
            expected = PROGRAMS[name][1]
            outcome, actual = (observe(root, target, mode, expected, results.get(target), start)
                               if results else (status, None))
            rows.append({"case": name, "mode": mode, "expected": expected,
                         "actual": actual, "outcome": outcome})
        return {"schema": "rattle-differential/1", "compiler_sha256": identity,
                "mutant": mutant, "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--mutant", action="store_true",
                        help="introduce a packing defect and expect a nonzero result")
    args = parser.parse_args(argv)
    try:
        report = run(args.workspace.resolve(), args.mutant)
        save_report(args.output, report)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print("Check the prepared module, Bazel events and new output.", file=sys.stderr)
        return 2
    rows = report["cases"]
    count = sum(row["outcome"] == "match" for row in rows)
    print(f"{count}/{len(rows)} executions matched the model")
    return int(count != len(rows))


if __name__ == "__main__":
    sys.exit(main())
