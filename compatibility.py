"""Compare bounded declarations and observations from two Rattle environments."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys

from project_cases import unique_fields
from testkit import publish_text

STEPS = ("mir", "theorem", "typing", "verdict", "interpret", "object", "link")
SETTINGS = {
    "dialect": ("rt", "rs"),
    "verification": ("proved", "unproved"),
    "mode": ("default", "baseline", "o3", "o3_crates", "interpreter"),
}
PATTERNS = {
    "revision": r"[0-9a-f]{40}",
    "compiler_sha256": r"[0-9a-f]{64}",
    "bazel": r"\d+\.\d+\.\d+",
    "target": r"//[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*:[A-Za-z0-9_-]+",
}
HOST = {"os": ("linux", "windows", "darwin"), "arch": ("x86_64", "arm64")}
FIELDS = tuple(PATTERNS) + tuple(HOST) + tuple(SETTINGS) + ("steps",)


def load_report(path):
    with path.open("rb") as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError("oversized report")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    except RecursionError as exc:
        raise ValueError("deep report") from exc


def save_report(path, data):
    publish_text(path, json.dumps(data, indent=2, allow_nan=False) + "\n")


def snapshot(data):
    if (not isinstance(data, dict) or set(data) != set(FIELDS) | {"schema"}
            or data["schema"] != "rattle-environment/1"):
        raise ValueError("unknown snapshot")
    for key, pattern in PATTERNS.items():
        value = data[key]
        if value is not None and (not isinstance(value, str) or len(value) > 160
                                  or not re.fullmatch(pattern, value, re.ASCII)):
            raise ValueError("invalid identity")
    for key, choices in {**HOST, **SETTINGS}.items():
        if data[key] is not None and data[key] not in choices:
            raise ValueError("invalid setting")
    steps = data["steps"]
    if steps is not None and (not isinstance(steps, list) or not steps
                              or steps != [s for s in STEPS if s in steps]):
        raise ValueError("invalid steps")
    return data


def compare(before, after):
    snapshot(before)
    snapshot(after)
    missing = [key for key in FIELDS if None in (before[key], after[key])]
    changed = [key for key in FIELDS if key not in missing and before[key] != after[key]]
    return {"status": "inconclusive" if missing else "changed" if changed else "match",
            "changed": changed, "missing": missing}


def probe(command, root):
    try:
        result = subprocess.run(command, cwd=root, timeout=15, stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            return result.stdout.decode("ascii", errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ""


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def observe(root, revision, target, dialect, verification, mode):
    compiler = root.resolve() / "build" / "rattle"
    identity = digest(compiler)
    help_text = probe([str(compiler), "--help"], root)
    steps = [s for s in STEPS if re.search(r"^  " + s + r"\s", help_text, re.M)]
    version = re.fullmatch(r"bazel ([0-9]+\.[0-9]+\.[0-9]+)",
                           probe(["bazel", "--version"], root).strip())
    host = platform.system().lower()
    cpu = platform.machine().lower()
    cpu = {"amd64": "x86_64", "aarch64": "arm64"}.get(cpu, cpu)
    return snapshot({
        "schema": "rattle-environment/1", "revision": revision,
        "compiler_sha256": identity, "bazel": version[1] if version else None,
        "os": host if host in HOST["os"] else None,
        "arch": cpu if cpu in HOST["arch"] else None,
        "steps": steps or None, "target": target, "dialect": dialect,
        "verification": verification, "mode": mode,
    })


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("capture", help="probe a trusted prepared module")
    capture.add_argument("--workspace", type=Path, required=True)
    capture.add_argument("--revision", help="declared 40-character source commit")
    capture.add_argument("--target", required=True, help="public Bazel label")
    for name, options in SETTINGS.items():
        capture.add_argument("--" + name, choices=options, required=True)
    capture.add_argument("--output", type=Path, required=True)
    diff = sub.add_parser("compare")
    diff.add_argument("before", type=Path)
    diff.add_argument("after", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "compare":
            result = compare(load_report(args.before), load_report(args.after))
        else:
            data = observe(args.workspace, args.revision, args.target, args.dialect,
                           args.verification, args.mode)
            save_report(args.output, data)
            result = compare(data, data)
        print(json.dumps(result))
        return {"match": 0, "changed": 1, "inconclusive": 2}[result["status"]]
    except (OSError, ValueError):
        print("Check the compiler, public fields, input format and unused output path.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
