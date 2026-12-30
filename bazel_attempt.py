"""One uncached Bazel invocation for the Rattle CI check. Called by Testkit."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from failure_stages import Evidence, RUNTIME
from project_cases import unique_fields
from testkit import deadline
import stack_cases


def outcome(events, target, code, *, details=None):
    """A nonzero Bazel exit alone cannot establish a test failure."""
    results = []
    for event in events:
        identity = event.get("id", {}).get("testResult")
        if identity is not None:
            if identity.get("label") != target:
                return "wrong target"
            results.append(event["testResult"])
    if len(results) != 1:
        return "missing or multiple test results"
    result = results[0]
    if result.get("cachedLocally") or result.get("executionInfo", {}).get("cachedRemotely"):
        return "cached result"
    if details is not None:
        details["testActionOutput"] = result.get("testActionOutput", [])
    status = result.get("status")
    if code == 0 and status == "PASSED":
        return "pass"
    if code == 3 and status in ("FAILED", "TIMEOUT"):
        return "timeout" if status == "TIMEOUT" else "fail"
    return "unconfirmed test outcome"


def main():
    diagnose = sys.argv[1] == "--diagnose"
    args = sys.argv[2:] if diagnose else sys.argv[1:]
    seed = []
    if args[0] == "--forward-seed":
        args = args[1:]
        value = os.environ.get("TESTKIT_SEED", "")
        if not value.isascii() or not value.isdecimal() or len(value) > 10 or int(value) >= 2**32:
            return 2
        seed = ["--test_env=TESTKIT_SEED=" + value]
    timeout = 3600
    if args[0] == "--timeout":
        timeout = deadline(args[1])
        args = args[2:]
    workspace, target, record, *names = args
    with tempfile.TemporaryDirectory() as folder:
        events = Path(folder).resolve() / "events.json"
        command = ["bazel", "test", "--nocache_test_results", "--flaky_test_attempts=1",
                   "--build_event_json_file=" + str(events), *seed, target]
        verdict = "Bazel did not start"
        code = None
        kind = "setup_failure"
        details = {}
        started_ns = time.time_ns()
        try:
            # Keep compiler output and Bazel events out of public diagnostics.
            options = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL} if diagnose else {}
            code = subprocess.run(command, cwd=workspace, timeout=timeout, **options).returncode
            kind = "unverified"
            with events.open(encoding="utf-8") as stream:
                hook = unique_fields if diagnose else None
                rows = (json.loads(line, object_pairs_hook=hook) for line in stream)
                evidence = Evidence()
                verdict = outcome(evidence.observe(rows) if diagnose else rows, target, code, details=details)
                if diagnose:
                    kind = evidence.classify(target, code, verdict)
        except subprocess.TimeoutExpired:
            verdict = "Bazel command timed out"
            kind = "process_timeout"
        except (OSError, ValueError, KeyError, AttributeError, TypeError, RecursionError):
            verdict = "Bazel or event stream unavailable"
        if diagnose:
            verdict = RUNTIME.get(kind, kind)
        if (names or target == stack_cases.TARGET) and verdict in ("pass", "fail", "timeout"):
            cases = None
            if verdict != "timeout":
                cases = stack_cases.collect(workspace, details, code, started_ns,
                                            target, names or None)
            if cases is None:
                print("Warning: runner case evidence unavailable for this attempt.", flush=True)
            with Path(record).with_suffix(".cases").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(cases) + "\n")
    with Path(record).open("a", encoding="utf-8") as stream:
        value = json.dumps({"kind": kind, "bazel_exit_code": code}) if diagnose else verdict
        stream.write(value + "\n")
    print(f"Bazel exit {code}, evidence: {verdict}", flush=True)
    if verdict in ("pass", "fail", "timeout"):
        return code
    return 2


if __name__ == "__main__":
    sys.exit(main())
