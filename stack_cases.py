"""Bounded Rattle runner evidence. The pinned stack is the legacy default."""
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


def validate(cases, code, names=None):
    """A complete case list must agree with the Bazel target verdict."""
    allowed = ("pass", "fail", "timeout", "ignored") if names else ("pass", "fail")
    if (not isinstance(cases, dict) or set(cases) != set(names or CASES)
            or any(value not in allowed for value in cases.values())
            or code != (3 if {"fail", "timeout"}.intersection(cases.values()) else 0)):
        raise ValueError("inconsistent runner cases")


def parse(lines, code, names=None):
    if len(lines) != len(names or CASES) + 1:
        raise ValueError("incomplete runner output")
    cases = {}
    for line in lines[:-1]:
        match = re.fullmatch(r"(ok|FAILED|ignored) +([A-Za-z_0-9:]+)(: .+)?", line)
        if not match or (match[1] == "FAILED") != bool(match[3]):
            raise ValueError("unexpected runner output")
        status = {"ok": "pass", "FAILED": "fail", "ignored": "ignored"}[match[1]]
        if names and match[3] == ": timed out":
            status = "timeout"
        cases[match[2]] = status
    validate(cases, code, names)
    failed = sum(v in ("fail", "timeout") for v in cases.values())
    passed = list(cases.values()).count("pass")
    if lines[-1] != f"{passed} passed, {failed} failed":
        raise ValueError("inconsistent runner totals")
    return cases


def collect(workspace, result, code, started_ns, target=TARGET, names=None):
    """Read only the known local path if this invocation identifies a fresh log."""
    try:
        logs = [f["uri"] for f in result["testActionOutput"] if f.get("name") == "test.log"]
        if len(logs) != 1:
            return None
        uri = urlsplit(logs[0])
        package, test = target[2:].split(":")
        root = (Path(workspace) / "bazel-testlogs").resolve()
        log = root / package / test / "test.log"
        if log.resolve() != log:
            return None
        if (uri.scheme != "file" or uri.netloc or uri.query or uri.fragment
                or url2pathname(uri.path) != str(log.resolve())
                or not log.is_file() or log.stat().st_mtime_ns < started_ns):
            return None
        with log.open("rb") as stream:
            raw = stream.read(65537)
        if len(raw) > 65536:
            return None
        lines = raw.decode("utf-8").splitlines()
        banner = "Executing tests from " + target
        if lines.count(banner) != 1:
            return None
        tail = lines[lines.index(banner) + 1:]
        if not tail or not re.fullmatch("-+", tail[0]):
            return None
        return parse(tail[1:], code, names)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError):
        return None
