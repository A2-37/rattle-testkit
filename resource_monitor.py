"""Optional Linux wait4 accounting for one foreground child at a time."""
import math
import os
import select
import signal
import subprocess
import sys
import tempfile
import time


def method():
    return "linux-wait4" if sys.platform.startswith("linux") and hasattr(os, "wait4") else "unavailable"


def validate_usage(usage):
    if not isinstance(usage, dict) or set(usage) != {"user_s", "system_s", "peak_kib"}:
        raise ValueError("invalid resource fields")
    for key in ("user_s", "system_s"):
        value = usage[key]
        if type(value) not in (int, float) or not 0 <= value <= 10**10:
            raise ValueError("invalid CPU time")
    peak = usage["peak_kib"]
    if peak is not None and (type(peak) is not int or not 0 < peak < 2**63):
        raise ValueError("invalid peak RSS")


def reap(pid, timeout):
    """Wait for this PID only. An unreaped child keeps its PID until wait4."""
    end = time.monotonic() + timeout
    handle = None
    if hasattr(os, "pidfd_open"):
        try:
            handle = os.pidfd_open(pid)
        except OSError:
            pass
    try:
        while True:
            found, status, usage = os.wait4(pid, os.WNOHANG)
            if found:
                code = -os.WTERMSIG(status) if os.WIFSIGNALED(status) else os.WEXITSTATUS(status)
                return code, usage
            remaining = end - time.monotonic()
            if remaining <= 0:
                os.kill(pid, signal.SIGKILL)
                return None, os.wait4(pid, 0)[2]
            if handle is None:
                time.sleep(min(remaining, 0.001))
            else:
                poller = select.poll()
                poller.register(handle, select.POLLIN)
                poller.poll(math.ceil(remaining * 1000))
    finally:
        if handle is not None:
            os.close(handle)


def observe(command, timeout, *, response=False):
    """Return elapsed ns, actual exit or deadline, bounded driver response and usage."""
    with tempfile.TemporaryFile() as output:
        start = time.perf_counter_ns()
        child = subprocess.Popen(command, stdout=output if response else subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        try:
            code, usage = reap(child.pid, timeout)
            child.returncode = -signal.SIGKILL if code is None else code
        finally:
            if child.returncode is None:
                child.kill()
                child.wait()
        elapsed = time.perf_counter_ns() - start
        output.seek(0)
        return elapsed, code, output.read(64), {
            "user_s": usage.ru_utime, "system_s": usage.ru_stime,
            "peak_kib": usage.ru_maxrss or None,
        }


def summary(report):
    mode = report["plan"].get("resource_mode")
    if mode != "linux-wait4" or report["statistics"] is None:
        return None
    rows = report["samples"]
    cpu = sum(r["usage"]["user_s"] + r["usage"]["system_s"] for r in rows)
    wall = sum(r["elapsed_ns"] for r in rows) / 1e9
    peaks = [r["usage"]["peak_kib"] for r in rows]
    complete = None not in peaks
    return {"cpu_seconds": cpu, "cpu_percent": 100 * cpu / wall,
            "peak_kib": max(peaks) if complete else None,
            "peak_change_kib": peaks[-1] - peaks[0] if complete and len(rows) > 1 else None}


def describe(report):
    values = summary(report)
    if not values:
        return "Resource measurements unavailable"
    return " | ".join(f"{key} {value:.6g}" if value is not None else f"{key} unavailable"
                      for key, value in values.items())
