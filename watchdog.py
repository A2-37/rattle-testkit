"""Watch two cooperating workers. Require explicit wait edges for a cycle."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from testkit import deadline, publish_text


SCENARIOS = ("healthy", "cycle", "one-way", "idle", "failure")


class Progress:
    def __init__(self):
        self.counts = [0, 0]
        self.last = [0.0, 0.0]
        self.waiting = {}
        self.done = set()
        self.failed = set()
        self.events = []

    def record(self, raw, now):
        match = re.fullmatch(rb"(progress|wait|resume|fail|done) ([01])(?: ([0-9]{1,9}))?", raw)
        if not match or len(self.events) >= 1000:
            raise ValueError("invalid event")
        kind = match[1].decode("ascii")
        worker = int(match[2])
        value = int(match[3]) if match[3] else None
        if worker in self.done or worker in self.failed:
            raise ValueError("terminal worker")
        if (kind in ("progress", "wait")) != (value is not None):
            raise ValueError("invalid fields")
        if kind == "fail":
            self.failed.add(worker)
            self.waiting.pop(worker, None)
        elif kind == "resume":
            if worker not in self.waiting:
                raise ValueError("no pending wait")
            del self.waiting[worker]
        elif worker in self.waiting:
            raise ValueError("resume first")
        elif kind == "progress":
            if value <= self.counts[worker]:
                raise ValueError("progress must increase")
            self.counts[worker] = value
            self.last[worker] = now
        elif kind == "wait":
            if value != 1 - worker or value in self.done or value in self.failed:
                raise ValueError("invalid wait edge")
            self.waiting[worker] = value
        else:
            if not self.counts[worker]:
                raise ValueError("missing progress")
            self.done.add(worker)
            self.last[worker] = now
        self.events.append(dict(at_s=now, event=kind, worker=worker, value=value))

    def outcome(self, now, code, idle, worker_limit, timeout):
        if self.failed:
            return "worker_failure"
        if code is not None:
            if code:
                return "driver_failure"
            return "pass" if len(self.done) == 2 else "incomplete"
        if now >= timeout:
            return "process_timeout"
        if len(self.done) < 2 and now - max(self.last) >= idle:
            if self.waiting == {0: 1, 1: 0}:
                return "circular_wait"
            if any(owner not in self.done for owner in self.waiting.values()):
                return "suspected_deadlock"
            return "no_progress"
        if any(now - self.last[i] >= worker_limit for i in range(2) if i not in self.done):
            return "worker_deadline"
        return None


def watch(command, idle, worker_limit, timeout):
    """Poll a private event stream and always reap the direct child."""
    state = Progress()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "events"
        with path.open("wb") as out, path.open("rb") as stream:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out,
                                     stderr=subprocess.DEVNULL)
            start = time.monotonic()
            pending = b""
            try:
                while True:
                    code = child.poll()
                    now = time.monotonic() - start
                    block = pending + stream.read(65537)
                    if len(block) > 65536:
                        raise ValueError("excess output")
                    lines = block.split(b"\n")
                    pending = lines.pop()
                    if len(pending) > 64 or (pending and code == 0):
                        raise ValueError("invalid event")
                    for line in lines:
                        state.record(line[:-1] if line.endswith(b"\r") else line, now)
                    status = state.outcome(now, code, idle, worker_limit, timeout)
                    if status:
                        break
                    time.sleep(min(.01, timeout - now))
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait()
    return dict(status=status, exit_code=code, elapsed_s=now,
                counts=state.counts, events=state.events)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--driver", required=True, type=Path)
    parser.add_argument("--scenario", choices=SCENARIOS, default="healthy")
    parser.add_argument("--idle", type=deadline, default=2)
    parser.add_argument("--worker-timeout", type=deadline, default=5)
    parser.add_argument("--timeout", type=deadline, default=15)
    parser.add_argument("--json-report", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if (max(args.idle, args.worker_timeout, args.timeout) > 300
                or args.json_report.exists() or args.json_report.is_symlink()):
            raise ValueError("invalid plan or output")
        command = [str(args.driver.resolve(strict=True)), str(SCENARIOS.index(args.scenario))]
        result = watch(command, args.idle, args.worker_timeout, args.timeout)
        data = dict(schema="progress-v1", scenario=args.scenario, idle_s=args.idle,
                    worker_limit_s=args.worker_timeout, timeout_s=args.timeout, **result)
        publish_text(args.json_report, json.dumps(data, indent=2) + "\n")
    except (OSError, RuntimeError, ValueError):
        parser.error("check deadlines, driver protocol and output path")
    print(args.scenario, result["status"])
    return int(result["status"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
