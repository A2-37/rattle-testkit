"""One uncached Bazel invocation for the Rattle CI check. Called by Testkit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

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
    workspace, target, record, *names = sys.argv[1:]
    with tempfile.TemporaryDirectory() as folder:
        events = Path(folder).resolve() / "events.json"
        command = ["bazel", "test", "--nocache_test_results", "--flaky_test_attempts=1",
                   "--build_event_json_file=" + str(events), target]
        verdict = "Bazel did not start"
        code = 2
        details = {}
        started_ns = time.time_ns()
        try:
            # Bazel diagnostics stay in the job log. Never upload the event stream.
            code = subprocess.run(command, cwd=workspace, timeout=3600).returncode
            with events.open(encoding="utf-8") as stream:
                verdict = outcome((json.loads(line) for line in stream), target, code, details=details)
        except subprocess.TimeoutExpired:
            verdict = "Bazel command timed out"
        except (OSError, ValueError, KeyError, AttributeError, TypeError):
            verdict = "Bazel or event stream unavailable"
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
        stream.write(verdict + "\n")
    print(f"Bazel exit {code}, evidence: {verdict}", flush=True)
    if verdict in ("pass", "fail", "timeout"):
        return code
    return 2


if __name__ == "__main__":
    sys.exit(main())
