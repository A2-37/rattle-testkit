"""Repeat a trusted test command and report inconsistent exit statuses."""
import argparse
import json
import math
import os
import tempfile
from pathlib import Path
import re
import subprocess
import sys
import time


def publish_text(path, content):
    """Link a complete sibling into place exclusively. Never replace a winner."""
    temporary = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=str(path.parent), prefix=".testkit-", delete=False)
    try:
        with temporary:
            temporary.write(content)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.link(temporary.name, path)
    finally:
        Path(temporary.name).unlink(missing_ok=True)


MAX_SEED = 2**32 - 1


def deadline(value):
    seconds = float(value)
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("expected positive finite seconds")
    return seconds


def run_command(command, workspace, isolated, seed=None, *, bazel=False, timeout=None,
                logs=None, label=None, environment=None, isolated_cwd=False):
    options = {} if timeout is None else {"timeout": timeout}
    if environment is not None:
        options["env"] = environment
    if seed is not None:
        if bazel:
            command = [*command[:-1], f"--test_env=TESTKIT_SEED={seed}",
                       "--flaky_test_attempts=1", command[-1]]
        else:
            options["env"] = dict(options.get("env", os.environ), TESTKIT_SEED=str(seed))

    def invoke():
        if logs is not None:
            return logs.run(command, label, cwd=workspace, **options)
        return subprocess.run(command, cwd=workspace, **options).returncode

    if not isolated:
        return invoke()
    with tempfile.TemporaryDirectory(prefix="testkit-") as folder:
        env = dict(options.get("env", os.environ), TESTKIT_ATTEMPT_DIR=str(Path(folder).resolve()))
        options["env"] = env
        if isolated_cwd:
            workspace = folder
        return invoke()


def seed_scope(data):
    """Validate optional seed and replay evidence without accepting executable input."""
    runs = data["runs"]
    mode = data.get("seed_mode")
    if "seed_mode" not in data:
        if "replay" in data or any("seed" in run for run in runs):
            raise ValueError("incomplete seed evidence")
        return None
    if mode not in ("sequence", "fixed") or data["demo"]:
        raise ValueError("invalid seed mode")
    first = runs[0].get("seed")
    if type(first) is not int or not 0 <= first <= MAX_SEED:
        raise ValueError("invalid starting seed")
    requested = data.get("requested_runs", len(runs))
    if mode == "sequence" and first + requested - 1 > MAX_SEED:
        raise ValueError("seed overflow")
    for index, run in enumerate(runs):
        seed = run.get("seed")
        if type(seed) is not int or seed != (first + index if mode == "sequence" else first):
            raise ValueError("invalid seed sequence")
    if "replay" in data:
        replay = data["replay"]
        failed = next((r for r in runs if r["exit_code"] != 0), None)
        fields = {"run", "seed", "exit_code"}
        allowed = fields.copy()
        if "outcome" in runs[0]:
            allowed.add("outcome")
            allowed.update(k for k in ("case_results", "stack_cases") if k in runs[0])
        if isinstance(replay, dict) and replay.get("process_timeout") is True:
            if "timeout_seconds" not in data or "outcome" in allowed or replay.get("exit_code") is not None:
                raise ValueError("invalid replay deadline")
            allowed.add("process_timeout")
            fields.remove("exit_code")
        if (not failed or not isinstance(replay, dict) or set(replay) != allowed
                or any(type(replay[k]) is not int for k in fields)
                or replay["run"] != failed["run"] or replay["seed"] != failed["seed"]):
            raise ValueError("invalid replay")
    return mode, first, requested if mode == "sequence" else None


def valid_case_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value) is not None


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--dry-run", action="store_true", help="validate and preview locally without running")
    parser.add_argument("--clean-env", action="store_true", help="start with an empty child environment")
    parser.add_argument("--pass-env", action="append", default=[], metavar="NAME",
                        help="allow a named variable from the parent with --clean-env")
    parser.add_argument("--isolated-cwd", action="store_true", help="run custom commands in new scratch folders")
    parser.add_argument("--attempt-dir", action="store_true",
                        help="provide a new TESTKIT_ATTEMPT_DIR to each custom command")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--rattle-target", metavar="TARGET",
                        help="repeat a Bazel test without cached test results in the current workspace")
    parser.add_argument("--seed", type=int, help="initial public unsigned 32-bit TESTKIT_SEED")
    parser.add_argument("--fixed-seed", action="store_true", help="repeat the same seed each time")
    parser.add_argument("--replay-failure", action="store_true", help="retry the first failed seed once")
    parser.add_argument("--failure-logs", type=Path, help="new private folder for failed output")
    parser.add_argument("--log-bytes", type=int, help="maximum prefix per failure (default 65536)")
    parser.add_argument("--log-total-bytes", type=int, help="total capture budget (default 8388608)")
    parser.add_argument("--timeout", type=deadline, metavar="SECONDS", help="deadline per child process")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--fail-fast", action="store_true",
                        help="stop after the first nonzero exit from a real command")
    parser.add_argument("--rattle-dir", type=Path, metavar="DIR",
                        help="Bazel workspace for --rattle-target (defaults to current directory)")
    parser.add_argument("--json-report", type=Path, metavar="FILE",
                        help="save exit statuses to a new file without command or output")
    parser.add_argument("--case-id", metavar="ID",
                        help="store a non-sensitive label in JSON for matching real reports")
    parser.add_argument("--include-timings", action="store_true",
                        help="include elapsed seconds for each real run in --json-report")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.demo and args.timeout is not None:
        parser.error("--timeout requires a real command")
    if args.demo and (args.fail_fast or args.include_timings):
        parser.error("--fail-fast and --include-timings require a real command")
    if args.include_timings and not args.json_report:
        parser.error("--include-timings requires --json-report")
    if args.case_id is not None:
        if args.demo or not args.json_report:
            parser.error("--case-id requires a real command and --json-report")
        if not valid_case_id(args.case_id):
            parser.error("--case-id needs 1-64 ASCII letters, digits, dots, underscores or "
                         "hyphens, starting with a letter or digit")
    cmd = args.command
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    target = args.rattle_target
    if args.runs < 2 or sum((args.demo, target is not None, bool(cmd))) != 1:
        parser.error("choose --demo, --rattle-target TARGET or -- COMMAND and use at least two runs")
    if args.seed is None and (args.fixed_seed or args.replay_failure):
        parser.error("--fixed-seed and --replay-failure require --seed")
    if args.seed is not None:
        last = args.seed if args.fixed_seed else args.seed + args.runs - 1
        if args.demo or args.seed < 0 or last > MAX_SEED:
            parser.error("use a real command and seeds between 0 and 4294967295")
    if args.isolated_cwd:
        args.attempt_dir = True
    environment = None
    if args.pass_env and not args.clean_env:
        parser.error("--pass-env requires --clean-env")
    if args.clean_env:
        if args.demo:
            parser.error("--clean-env requires a real command")
        environment = {}
        for name in args.pass_env:
            if (not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", name) or name not in os.environ
                    or name.upper() in ("TESTKIT_SEED", "TESTKIT_ATTEMPT_DIR")):
                parser.error("allow only available variable names, excluding Testkit-managed inputs")
            environment[name] = os.environ[name]
    if args.attempt_dir and not cmd:
        parser.error("--attempt-dir requires a custom command")
    if args.dry_run and target is not None and args.rattle_dir is None:
        args.rattle_dir = Path.cwd()
    if args.rattle_dir is not None:
        if target is None:
            parser.error("--rattle-dir requires --rattle-target")
        if not any((args.rattle_dir / marker).is_file()
                   for marker in ("MODULE.bazel", "WORKSPACE.bazel", "WORKSPACE")):
            parser.error("--rattle-dir must point to a Bazel workspace root containing MODULE.bazel or WORKSPACE")
    if target is not None:
        if not target.strip() or target.lstrip().startswith("-"):
            parser.error("expected a Bazel target such as //tests/runner/stack:stack_test")
        cmd = ["bazel", "test", "--nocache_test_results", target]

    if args.json_report and (args.json_report.exists() or args.json_report.is_symlink()
                             or not args.json_report.parent.is_dir()):
        parser.error("--json-report needs a new file in an existing directory")

    logs = None
    if args.failure_logs is None:
        if args.log_bytes is not None or args.log_total_bytes is not None:
            parser.error("log limits require --failure-logs")
    else:
        folder = args.failure_logs
        if (args.demo or folder.exists() or folder.is_symlink() or not folder.parent.is_dir()
                or (args.json_report and folder.resolve() == args.json_report.resolve())):
            parser.error("use a real command and a separate new private log folder")
        limit = args.log_bytes if args.log_bytes is not None else 65536
        total = args.log_total_bytes if args.log_total_bytes is not None else 8388608
        if not 1 <= limit <= 1048576 or not 1 <= total <= 67108864:
            parser.error("use positive byte limits up to 1 MiB per file and 64 MiB total")
        if args.dry_run:
            print(f"Private failure logs | bytes per file {limit} | total {total}")
        else:
            from failure_logs import FailureLogs
            try:
                logs = FailureLogs(folder, limit, total)
            except OSError:
                parser.error("cannot create a new private log folder")

    if args.dry_run:
        if target is not None:
            if not re.fullmatch(r"//[a-zA-Z0-9_./-]*:[a-zA-Z0-9_.+-]+", target):
                parser.error("preview requires an explicit local //package:target")
            print(f"Workspace {args.rattle_dir.resolve()} | Target {target} | Test cache disabled")
        else:
            print("Demo" if args.demo else "Custom command (arguments hidden)")
        if args.clean_env:
            print(f"Parent variables selected {len(environment)} | Isolated working directory {args.isolated_cwd}")
        if args.timeout is not None:
            print(f"Process deadline {args.timeout} seconds")
        if args.seed is not None:
            print(f"Seeds {args.seed} to {last} | Replay first failure {args.replay_failure}")
        print(f"Runs {args.runs} | Fail fast {args.fail_fast} | Attempt directory {args.attempt_dir}")
        return 0

    controls = dict(bazel=target is not None, timeout=args.timeout, logs=logs,
                    environment=environment, isolated_cwd=args.isolated_cwd)
    first_failure = None
    replay = None
    statuses = []
    passed = 0
    for completed in range(1, args.runs + 1):
        elapsed = None
        seed = args.seed
        if seed is not None and not args.fixed_seed:
            seed += completed - 1
        if args.demo:
            status = (completed - 1) % 2
        else:
            context = f" (seed {seed})" if seed is not None else ""
            print(f"Starting run {completed}/{args.runs}{context}", flush=True)
            start = time.monotonic()
            try:
                status = run_command(cmd, args.rattle_dir, args.attempt_dir, seed,
                                     label=f"attempt-{completed:06d}", **controls)
            except subprocess.TimeoutExpired:
                status = None
            except FileNotFoundError as exc:
                if logs is not None:
                    print("Check the executable and private log folder.", file=sys.stderr)
                    return 2
                if target is not None:
                    print("Cannot start Bazel. Check the workspace and install Bazelisk as bazel on PATH.", file=sys.stderr)
                else:
                    print(f"Cannot start command: {exc}", file=sys.stderr)
                return 2
            except (OSError, OverflowError) as exc:
                if logs is not None:
                    print("Cannot run command or write private failure evidence.", file=sys.stderr)
                    return 2
                print(f"Cannot start command: {exc}", file=sys.stderr)
                return 2
            elapsed = time.monotonic() - start
        passed += status == 0
        if status != 0 and first_failure is None:
            first_failure = completed, seed
        if args.json_report:
            entry = {"run": completed, "exit_code": status}
            if status is None:
                entry["process_timeout"] = True
            if seed is not None:
                entry["seed"] = seed
            if args.include_timings:
                entry["seconds"] = elapsed
            statuses.append(entry)
        result = f"Run {completed}: {'PASS' if status == 0 else 'FAIL'} (exit {status})"
        if status is None:
            result = f"Run {completed}: PROCESS TIMEOUT (no exit code)"
        if elapsed is not None:
            result = f"{result} in {elapsed:.2f}s"
        print(result, flush=True)
        if args.fail_fast and status != 0 and completed < args.runs:
            print(f"Stopped after {completed} of {args.runs} requested runs.")
            break

    if args.replay_failure and first_failure:
        index, seed = first_failure
        print(f"Replaying run {index} with seed {seed}", flush=True)
        try:
            code = run_command(cmd, args.rattle_dir, args.attempt_dir, seed,
                               label=f"replay-{index:06d}", **controls)
        except subprocess.TimeoutExpired:
            code = None
        except (OSError, OverflowError):
            print("Cannot launch replay.", file=sys.stderr)
            return 2
        replay = {"run": index, "seed": seed, "exit_code": code}
        if code is None:
            replay["process_timeout"] = True
        print(("Replay process timeout" if code is None else f"Replay exit {code}") +
              " (excluded from the sample)")

    if logs is not None:
        print(logs.summary())
    label = "ALL PASS" if passed == completed else "ALL FAIL" if not passed else "MIXED"
    print(f"{label}: {passed}/{completed} passed")
    if args.json_report:
        report = {"demo": args.demo, "result": label, "passed": passed,
                  "failed": completed - passed, "runs": statuses}
        if args.timeout is not None:
            report["timeout_seconds"] = args.timeout
        if args.seed is not None:
            report["seed_mode"] = "fixed" if args.fixed_seed else "sequence"
        if replay:
            report["replay"] = replay
        if args.case_id is not None:
            report["case_id"] = args.case_id
        if args.fail_fast:
            report["requested_runs"] = args.runs
        try:
            publish_text(args.json_report, json.dumps(report, indent=2) + "\n")
        except OSError:
            print("Cannot save report. Use a new file on a writable volume with hard links.", file=sys.stderr)
            return 2
    return 0 if args.demo or passed == completed else 1


if __name__ == "__main__":
    sys.exit(main())
