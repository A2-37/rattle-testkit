"""Run, replay or simulate the compiler compatibility lab."""
import argparse
from pathlib import Path
import sys
from subprocess import TimeoutExpired

import compatibility as env
from compatibility_dashboard import render
import compatibility_reports as reports
import diagnostic_testing as diag
import differential as diff
import metamorphic as meta
import proof_regression as proof
from testkit import publish_text


def collect(root, revision, output):
    snapshot = env.observe(root, revision, "//projects/packing:packing_test",
                           "rt", "proved", "default")
    env.save_report(output / "environment.json", snapshot)
    for name, runner in [("diagnostics", diag.run), ("proofs", proof.run),
                         ("differential", diff.run),
                         ("relations", lambda path: meta.run(path, 42, 32, None, None))]:
        result = runner(root)
        env.save_report(output / (name + ".json"), result)
        print("Collected", name, flush=True)
    return reports.read(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--workspace", type=Path, help="trusted prepared disposable Rattle module")
    group.add_argument("--reports", type=Path, help="directory with all five JSON files")
    group.add_argument("--demo", action="store_true", help="offline synthetic example")
    parser.add_argument("--baseline", type=Path, help="earlier report directory")
    parser.add_argument("--revision", help="declared Rattle source commit for --workspace")
    parser.add_argument("--output", type=Path, required=True, help="new result directory")
    args = parser.parse_args(argv)
    if (args.revision and not args.workspace) or (args.baseline and args.demo):
        parser.error("Use --revision with --workspace and compare only collected reports.")
    try:
        before = reports.read(args.baseline) if args.baseline else None
        data = reports.read(args.reports) if args.reports else None
        args.output.mkdir()
        if args.workspace:
            data = collect(args.workspace.resolve(), args.revision, args.output)
        elif args.demo:
            data = reports.synthetic()
        page, ok = render(data, before, demo=args.demo)
        publish_text(args.output / "index.html", page)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError, TimeoutExpired):
        print("Check setup, complete matching reports and an unused output directory.",
              file=sys.stderr)
        return 2
    if args.demo:
        print("Synthetic demonstration only. No compiler was invoked.")
        return 0
    print("All expectations matched." if ok else "Review the compiler report.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
