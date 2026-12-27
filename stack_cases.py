"""Bounded case evidence for the pinned upstream stack runner."""
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import url2pathname


TARGET = "//tests/runner/stack:stack_test"
CASES = (
    "stack::joins_threads",
    "stack::tests::starts_empty",
    "stack::tests::reads_private_fields",
    "stack::tests::nested::calls_both_impls_through_dyn",
)


def validate(cases, code):
    """A complete case list must agree with the Bazel target verdict."""
    if (not isinstance(cases, dict) or set(cases) != set(CASES)
            or any(value not in ("pass", "fail") for value in cases.values())
            or code != (3 if "fail" in cases.values() else 0)):
        raise ValueError("inconsistent stack cases")


def parse(lines, code):
    if len(lines) != len(CASES) + 1:
        raise ValueError("incomplete stack output")
    cases = {}
    for line in lines[:-1]:
        match = re.fullmatch(r"(ok|FAILED) +([a-z_0-9:]+)(: .+)?", line)
        if not match or (match[1] == "FAILED") != bool(match[3]):
            raise ValueError("unexpected stack output")
        cases[match[2]] = "pass" if match[1] == "ok" else "fail"
    validate(cases, code)
    failed = list(cases.values()).count("fail")
    if lines[-1] != f"{len(CASES) - failed} passed, {failed} failed":
        raise ValueError("inconsistent stack totals")
    return cases


def collect(workspace, result, code, started_ns):
    """Read only the known local path if this invocation identifies a fresh log."""
    try:
        logs = [f["uri"] for f in result["testActionOutput"] if f.get("name") == "test.log"]
        if len(logs) != 1:
            return None
        uri = urlsplit(logs[0])
        log = Path(workspace) / "bazel-testlogs/tests/runner/stack/stack_test/test.log"
        if (uri.scheme != "file" or uri.netloc or uri.query or uri.fragment
                or url2pathname(uri.path) != str(log.resolve())
                or not log.is_file() or log.stat().st_mtime_ns < started_ns):
            return None
        with log.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            return None
        lines = raw.decode("utf-8").splitlines()
        banner = "Executing tests from " + TARGET
        if lines.count(banner) != 1:
            return None
        tail = lines[lines.index(banner) + 1:]
        if not tail or not re.fullmatch("-+", tail[0]):
            return None
        return parse(tail[1:], code)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return None
