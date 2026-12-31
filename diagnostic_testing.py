"""Require each invalid Rattle program to fail for its intended reason."""
import argparse
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from compatibility import digest, save_report

# Invalid source, its passing control and the exact primary diagnostic.
CASES = {
    "unclosed": (
        "pub fn a() {",
        "pub fn a() {}",
        "this brace is never closed"),
    "bad_token": (
        "pub fn a( → u8 { 1 }",
        "pub fn a() -> u8 { 1 }",
        "no token starts with this character"),
    "separator": (
        "pub fn a(x: u8 y: u8) {}",
        "pub fn a(x: u8, y: u8) {}",
        "expected `)`"),
    "return_type": (
        "pub fn a() -> u8 { true }",
        "pub fn a() -> u8 { 1 }",
        "expected `u8`, found `bool`"),
    "condition": (
        "pub fn a() { if 1 {} }",
        "pub fn a() { if true {} }",
        "expected `bool`, found `i32`"),
    "argument": (
        "fn a(x: u8) {} pub fn b() { a(false); }",
        "fn a(x: u8) {} pub fn b() { a(1); }",
        "expected `u8`, found `bool`"),
    "arity": (
        "fn a(x: u8) {} pub fn b() { a(); }",
        "fn a(x: u8) {} pub fn b() { a(1); }",
        "this call takes 1 argument, but has 0"),
    "missing_value": (
        "pub fn a() -> u8 { missing }",
        "pub fn a() -> u8 { 0 }",
        "nothing named `missing` is in scope"),
    "missing_type": (
        "pub fn a(x: CrateCount) {}",
        "pub fn a(x: u8) {}",
        "nothing named `CrateCount` is in scope"),
    "duplicate": (
        "fn a() {} fn a() {}",
        "fn a() {} fn b() {}",
        "the name `a` is already taken"),
    "unknown_field": (
        "struct Boxed { x: u8 } pub fn a() { let b = Boxed { y: 1 }; }",
        "#[derive(Drop)] struct Boxed { x: u8 } pub fn a() { let b = Boxed { x: 1 }; }",
        "`Boxed` has no visible field `y`"),
    "immutable": (
        "pub fn a(x: u8) { x = 1; }",
        "pub fn a(mut x: u8) { x = 1; }",
        "a variable that isn't `mut` is assigned twice"),
    "move": (
        "#[derive(Drop)] struct Boxed { x: u8 } fn a(b: Boxed) { let c = b; let d = b; }",
        "#[derive(Drop)] struct Boxed { x: u8 } fn a(b: Boxed) { let c = b; let d = c; }",
        "this value may have been moved"),
    "borrow": (
        "fn a(x: &u8) { *x = 0; }",
        "fn a(x: &mut u8) { *x = 0; }",
        "this place isn't mutable"),
    "overlap": (
        "fn a(mut x: u8) { let b = &mut x; x = 1; *b = 2; }",
        "fn a(mut x: u8) { let b = &mut x; *b = 2; x = 1; }",
        "this is assigned while it is borrowed"),
    "add": (
        "fn a(x: u8) -> u8 { x + true }",
        "fn a(x: u8) -> u8 { x + 1 }",
        "expected `u8`, found `bool`"),
    "range": (
        "fn a() -> u8 { 256 }",
        "fn a() -> u8 { 255 }",
        "this number doesn't fit in `u8`"),
    "index": (
        "fn a() -> u8 { [1,2][false] }",
        "fn a() -> u8 { [1,2][0] }",
        "expected `usize`, found `bool`"),
    "missing_colon": (
        "fn a(x u8) {}",
        "fn a(x: u8) {}",
        "expected `)`"),
    "expression": (
        "fn a() { let x = ; }",
        "fn a() { let x = 1; }",
        "expected an expression"),
}
OUTCOMES = ("accepted", "expected_error", "other_error", "timeout", "crash",
            "unavailable", "inconsistent")


def classify(code, stderr, produced, expected):
    if code < 0 or re.search(r"internal compiler error|panicked at|segmentation fault",
                             stderr, re.I):
        return "crash"
    if code == 0:
        return "accepted" if produced and not stderr.strip() else "inconsistent"
    if code != 1 or produced:
        return "inconsistent"
    lines = stderr.strip().splitlines()
    if (lines[:1] == ["error: " + expected]
            and lines[-1:] == ["found 1 error"]
            and len(re.findall(r"^error:", stderr, re.M)) == 1
            and re.search(r"^ --> lib\.rt:1:\d+$", stderr, re.M)):
        return "expected_error"
    return "other_error"


def compile_case(root, source, expected):
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "lib.rt").write_text(source + "\n", encoding="utf-8")
        command = [root / "build/rattle", "mir", "--crate-name", "app",
                   "--output", "app.mir", "--interface",
                   root / "bazel-bin/library/core/core.rti", "lib.rt"]
        try:
            result = subprocess.run(command, cwd=work, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30)
        except subprocess.TimeoutExpired:
            return "timeout"
        except OSError:
            return "unavailable"
        output = work / "app.mir"
        return classify(result.returncode, result.stderr.decode("utf-8", "replace"),
                        output.is_file() and output.stat().st_size > 0, expected)


def matched(row):
    return (row["control"], row["invalid"], row["repair"]) == (
        "accepted", "expected_error", "accepted")


def run(root):
    root = root.resolve()
    identity = digest(root / "build/rattle")
    if not (root / "bazel-bin/library/core/core.rti").is_file():
        raise ValueError("missing core interface")
    rows = []
    for name, (invalid, valid, expected) in CASES.items():
        rows.append({"case": name, "control": compile_case(root, valid, expected),
                     "invalid": compile_case(root, invalid, expected),
                     "repair": compile_case(root, valid, expected)})
    return {"schema": "rattle-diagnostics/1", "compiler_sha256": identity, "cases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        report = run(args.workspace)
        save_report(args.output, report)
    except (ValueError, OSError):
        print("Check the prepared module, core interface and new output path.", file=sys.stderr)
        return 2
    count = sum(map(matched, report["cases"]))
    print(f"{count}/{len(CASES)} diagnostic scenarios matched")
    return int(count != len(CASES))


if __name__ == "__main__":
    sys.exit(main())
