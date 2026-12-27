"""Derive bounded diagnostics from Bazel events, without parsing console text."""
from collections import defaultdict


# These are Rattle action mnemonics, not compiler diagnostic strings.
COMPILE = {"RattleBodies", "RattleInterface", "RattleMir", "RattleObject",
           "RattleTestList", "RattleShims"}
VERIFY = {"RattleTheorem", "RattleVerdict"}
RUNTIME = {"runtime_failure": "fail", "test_timeout": "timeout", "passed": "pass"}

LABELS = {
    "passed": "Test passed",
    "runtime_failure": "Runtime test failure",
    "test_timeout": "Bazel test timeout",
    "compilation_failure": "Compilation failure",
    "verification_failure": "Contract verification stage failed",
    "setup_failure": "Setup failure",
    "build_failure": "Build failure (stage unknown)",
    "no_tests": "No tests found",
    "process_timeout": "Bazel process timeout",
    "unverified": "Incomplete or conflicting evidence",
}


def action_key(identity):
    """Use the complete action identity, including the configuration."""
    key = (identity["label"], identity["configuration"]["id"], identity["primaryOutput"])
    if not all(isinstance(s, str) and s for s in key):
        raise ValueError("invalid action identity")
    return key


def build_stage(target_event, actions):
    """Only failed actions cited by the selected target can establish its stage."""
    linked = [action_key(c["actionCompleted"]) for c in target_event.get("children", [])
              if "actionCompleted" in c]
    if not linked:
        return "unverified" if actions else "build_failure"
    if len(linked) != len(set(linked)) or set(linked) != set(actions):
        return "unverified"
    by_crate = defaultdict(set)
    for key in linked:
        action = actions[key]
        if action.get("success") or action.get("label") != key[0]:
            return "unverified"
        spawn = action.get("failureDetail", {}).get("spawn", {})
        if (type(action.get("exitCode")) is not int or type(spawn.get("spawnExitCode")) is not int
                or action["exitCode"] != 1 or spawn.get("code") != "NON_ZERO_EXIT"
                or spawn.get("spawnExitCode") != 1):
            return "build_failure"
        by_crate[key[:2]].add(action.get("type"))
    stages = set()
    for kinds in by_crate.values():
        # A source error can also fail parallel contract/theorem actions for
        # the same crate. A proof action alone cannot override that evidence.
        if kinds & COMPILE and kinds <= COMPILE | VERIFY | {"RattleContracts"}:
            stages.add("compilation_failure")
        elif kinds <= VERIFY:
            stages.add("verification_failure")
        else:
            return "build_failure"
    return stages.pop() if len(stages) == 1 else "build_failure"


class Evidence:
    """Observe only structural data from the invocation used for the verdict."""

    def __init__(self):
        self.targets = []
        self.patterns = []
        self.actions = {}
        self.finished = []
        self.results = []
        self.summaries = []
        self.ended = False

    def observe(self, events):
        for event in events:
            if self.ended:
                raise ValueError("event after end of stream")
            self.ended = event.get("lastMessage") is True
            identity = event["id"]
            if not isinstance(identity, dict) or len(identity) != 1:
                raise ValueError("invalid event identity")
            if "pattern" in identity:
                self.patterns.append(event)
            if "targetCompleted" in identity:
                self.targets.append(event)
            if "actionCompleted" in identity and not event.get("action", {}).get("success"):
                key = action_key(identity["actionCompleted"])
                if key in self.actions:
                    raise ValueError("duplicate action")
                self.actions[key] = event["action"]
            if "buildFinished" in identity:
                self.finished.append(event["finished"]["exitCode"])
            if "testResult" in identity:
                self.results.append(identity["testResult"])
            if "testSummary" in identity:
                self.summaries.append((identity["testSummary"]["label"], event["testSummary"]["overallStatus"]))
            yield event

    def classify(self, target, code, verdict):
        if not self.ended or len(self.finished) != 1 or len(self.patterns) != 1:
            return "unverified"
        pattern = self.patterns[0]
        if pattern["id"]["pattern"]["pattern"] != [target]:
            return "unverified"
        finish = self.finished[0]
        if type(finish.get("code", 0)) is not int or finish.get("code", 0) != code:
            return "unverified"
        status = finish.get("name")
        if self.summaries and not self.results:
            return "unverified"
        if "aborted" in pattern and "expanded" in pattern:
            return "unverified"
        if "aborted" in pattern:
            if (not self.results and not self.targets and not self.actions
                    and (code, status) == (1, "BUILD_FAILURE")
                    and pattern["aborted"].get("reason") == "LOADING_FAILURE"):
                return "setup_failure"
            return "unverified"
        if ("expanded" not in pattern or len(self.targets) != 1
                or self.targets[0]["id"]["targetCompleted"]["label"] != target):
            return "unverified"
        event = self.targets[0]
        if "aborted" in event and "completed" in event:
            return "unverified"
        if "aborted" in event:
            if (not self.results and not self.actions and (code, status) == (1, "BUILD_FAILURE")
                    and event["aborted"].get("reason") in ("LOADING_FAILURE", "ANALYSIS_FAILURE")):
                return "setup_failure"
            return "unverified"
        completed = event["completed"]
        if type(completed.get("success", False)) is not bool:
            return "unverified"
        if self.results:
            expected = {"pass": "PASSED", "fail": "FAILED", "timeout": "TIMEOUT"}.get(verdict)
            if self.summaries and self.summaries != [(target, expected)]:
                return "unverified"
            if (len(self.results) != 1 or self.actions or completed.get("success") is not True
                    or "failureDetail" in completed
                    or self.results[0].get("configuration") != event["id"]["targetCompleted"].get("configuration")
                    or status != ("SUCCESS" if code == 0 else "TESTS_FAILED")):
                return "unverified"
            return {"pass": "passed", "fail": "runtime_failure",
                    "timeout": "test_timeout"}.get(verdict, "unverified")
        if ((code, status) == (4, "NO_TESTS_FOUND") and completed.get("success") is True
                and "failureDetail" not in completed and not self.actions):
            return "no_tests"
        if (code, status) == (1, "BUILD_FAILURE") and not completed.get("success"):
            return build_stage(event, self.actions)
        return "unverified"


class IncompleteSample(ValueError):
    """Carries only validated diagnostics, never a partial test report."""

    def __init__(self, rows):
        super().__init__("no complete test sample")
        self.rows = rows


def checked_attempt(value, run):
    """Validate the adapter boundary and project only public, typed fields."""
    if not isinstance(value, dict) or set(value) != {"kind", "bazel_exit_code"}:
        raise ValueError("unexpected diagnostic fields")
    kind = value["kind"]
    code = value["bazel_exit_code"]
    if not isinstance(kind, str) or kind not in LABELS or (code is not None and type(code) is not int):
        raise ValueError("invalid diagnostic")
    if kind in RUNTIME:
        expected = 0 if kind == "passed" else 3
        valid = code == expected
    else:
        expected = 2
        valid = (kind == "unverified"
                 or (kind == "setup_failure" and code in (1, None))
                 or (kind == "process_timeout" and code is None)
                 or (kind == "no_tests" and code == 4)
                 or (kind in ("compilation_failure", "verification_failure", "build_failure") and code == 1))
    if not valid or run["exit_code"] != expected:
        raise ValueError("inconsistent diagnostic")
    return {"run": run["run"], "kind": kind, "bazel_exit_code": code}


def describe(sample, rows):
    """An empty attempt list means that setup failed before launching Bazel."""
    lines = [f"### {sample.title()} diagnostics", ""]
    if not rows:
        lines.append("Setup failure before the first attempt.")
    for row in rows:
        code = row["bazel_exit_code"]
        status = f"Bazel exit {code}" if code is not None else "no Bazel exit"
        lines.append(f'- Attempt {row["run"]} — {LABELS[row["kind"]]} ({status})')
    if not rows or any(row["kind"] not in RUNTIME for row in rows):
        lines.extend(["", "No complete sample. No failure rate or comparison was produced."])
    if any(row["kind"] == "verification_failure" for row in rows):
        lines.append("Check the local proof diagnostic before concluding that a contract is false.")
    return "\n".join(lines) + "\n"
