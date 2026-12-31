"""Fresh Bazel evidence for the disposable compiler labs."""
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time

from project_cases import unique_fields


def events_for(events, kind, label):
    return [e for e in events if e["id"].get(kind, {}).get("label") == label]


def invoke(root, verb, targets):
    with TemporaryDirectory() as tmp:
        bep = Path(tmp) / "events.json"
        options = ["--nocache_test_results", "--flaky_test_attempts=1"] if verb == "test" else [
            "--build_event_publish_all_actions"]
        start = time.time_ns()
        try:
            code = subprocess.run(
                ["bazel", verb, "--jobs=2", "--keep_going", "--build_event_json_file=" + str(bep),
                 *options, *targets], cwd=root, timeout=1200, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired:
            return "timeout", [], start
        if not bep.is_file():
            return "unavailable", [], start
        with bep.open(encoding="utf-8") as handle:
            events = [json.loads(line, object_pairs_hook=unique_fields) for line in handle]
        finishes = [e["finished"]["exitCode"].get("code", 0) for e in events if "finished" in e]
        if finishes != [code] or code not in (0, 3 if verb == "test" else 1):
            return "inconsistent", [], start
        return code, events, start


def test_result(events, target):
    results = events_for(events, "testResult", target)
    summaries = events_for(events, "testSummary", target)
    if len(results) != 1 or len(summaries) != 1:
        return None
    result = results[0]["testResult"]
    summary = summaries[0]["testSummary"]
    config = results[0]["id"]["testResult"].get("configuration")
    if (not config or config != summaries[0]["id"]["testSummary"].get("configuration")
            or result.get("cachedLocally") or result.get("executionInfo", {}).get("cachedRemotely")
            or summary.get("totalRunCount") != 1
            or result.get("status") not in ("PASSED", "FAILED", "TIMEOUT")
            or result["status"] != summary.get("overallStatus")):
        return None
    return result


def test_batch(root, labels):
    code, events, start = invoke(root, "test", labels)
    if isinstance(code, str):
        return code, {}, start
    results = {label: test_result(events, label) for label in labels}
    if any(r is None for r in results.values()):
        return "unobserved", results, start
    failed = any(r["status"] != "PASSED" for r in results.values())
    if code != (3 if failed else 0):
        return "inconsistent", {}, start
    return "complete", results, start
