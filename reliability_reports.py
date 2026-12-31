"""Validate the five reliability report formats before rendering or comparing."""
import json
import math

import concurrency
import endurance
import fault_injection as faults
from project_cases import unique_fields
import reliability
from watchdog import Progress, SCENARIOS


def require(condition):
    if not condition:
        raise ValueError("inconsistent reliability evidence")


def number(x, low=0, high=10**19):
    require(type(x) in (int, float) and low <= x <= high and math.isfinite(x))
    return x


def count(x, high, low=0):
    return concurrency.integer(x, low, high)


def keys(record, names):
    require(type(record) is dict and set(record) == set(names.split()))


def driver_error(row):
    count(row["elapsed_ns"], 2**63 - 1, 1)
    code = row["exit_code"]
    if row["status"] == "process_timeout":
        require(code is None)
        return True
    require(type(code) is int and (code != 0) == (row["status"] == "driver_failure"))
    return code != 0


def check_latency(stats, requests, elapsed, rate=False):
    keys(stats, "median_s p95_s p99_s" + (" requests_per_s" if rate else ""))
    low = number(stats["median_s"], 1e-9, elapsed / 1e9)
    for key, minimum in [("p95_s", 20), ("p99_s", 100)]:
        if requests < minimum:
            require(stats[key] is None)
        else:
            low = number(stats[key], low, elapsed / 1e9)
    if rate:
        require(math.isclose(number(stats["requests_per_s"]), requests * 1e9 / elapsed))


def workers(data):
    keys(data, "schema requests seed levels runs timeout_s batches")
    levels, requests, runs = data["levels"], data["requests"], data["runs"]
    require(type(levels) is list)
    concurrency.check_plan(levels, requests, data["seed"], runs, number(data["timeout_s"]))
    plan = [(w, i + 1) for w in levels for i in range(runs)]
    batches = data["batches"]
    require(type(batches) is list and 0 < len(batches) <= len(plan))
    for row, (size, trial) in zip(batches, plan):
        keys(row, "worker_count trial elapsed_ns exit_code status statistics workers")
        require(count(row["worker_count"], 100) == size and count(row["trial"], 100) == trial)
        stats = row["statistics"]
        if driver_error(row):
            require(row is batches[-1] and stats is None and row["workers"] is None)
            continue
        require(type(row["workers"]) is list and len(row["workers"]) == size)
        failures = 0
        for i, worker in enumerate(row["workers"]):
            keys(worker, "id completed failed")
            require(count(worker["id"], size) == i)
            assigned = len(range(i, requests, size))
            require(count(worker["completed"], requests) == assigned)
            failures += count(worker["failed"], assigned)
        require(row["status"] == ("wrong_answer" if failures else "pass"))
        if failures:
            require(row is batches[-1] and stats is None)
        elif stats is not None:
            check_latency(stats, requests, row["elapsed_ns"], True)
    require(len(batches) == len(plan) or batches[-1]["status"] != "pass")


def stages(data, plan):
    records = data["records"]
    require(type(data["lab"]) is bool and type(records) is list and records)
    if data["lab"]:
        require(len(records) <= len(plan))
    else:
        require(len(records) == 1)
    for pos, row in enumerate(records):
        require(not data["lab"] or row["scenario"] == plan[pos])
        require(type(row["matched"]) is bool)
        yield row


def shop(data):
    keys(data, "schema workers lab records")
    size = count(data["workers"], 100, 2 if data["lab"] else 1)
    records = data["records"]
    for r in stages(data, reliability.LAB):
        mode = r["scenario"]
        require(mode in reliability.MODES)
        common = "scenario elapsed_ns status exit_code matched"
        if driver_error(r):
            keys(r, common)
            require(r is records[-1] and not r["matched"])
            return
        keys(r, common + " accepted rejected remaining sold_counter distinct by_worker violations latency")
        accepted = count(r["accepted"], 100)
        require(accepted + count(r["rejected"], 100) == 100)
        grants = r["by_worker"]
        require(type(grants) is list and len(grants) == size)
        require(sum(count(n, len(range(i, 100, size))) for i, n in enumerate(grants)) == accepted)
        unique = 5 if mode in ("duplicate", "deduplicate") else 100
        distinct = count(r["distinct"], min(unique, accepted), int(accepted > 0))
        require(unique == 5 or distinct == accepted)
        issues = reliability.violations(accepted, distinct, count(r["remaining"], 10),
                                        count(r["sold_counter"], 100), unique)
        require(r["violations"] == issues and r["matched"] == (issues == reliability.EXPECTED[mode]))
        require(r["status"] == ("violation" if issues else "pass"))
        if r["latency"] is not None:
            require(not issues)
            check_latency(r["latency"], 100, r["elapsed_ns"])
    require(not data["lab"] or len(records) == len(reliability.LAB))


def fault_plan(data):
    keys(data, "schema attempts lab records")
    budget = count(data["attempts"], 5, 1)
    records = data["records"]
    for r in stages(data, faults.PLANS):
        keys(r, "scenario status matched events elapsed_ns exit_code")
        plan = r["scenario"]
        require(plan in faults.PLANS and (plan != "duplicate" or budget > 1))
        if driver_error(r):
            require(not r["matched"] and r["events"] == [] and r is records[-1])
            return
        require(type(r["events"]) is list and 1 <= len(r["events"]) <= budget)
        last = 0
        for attempt, item in enumerate(r["events"], 1):
            keys(item, "attempt event before after at_ns")
            require(count(item["attempt"], budget) == attempt and item["event"] in faults.EVENTS)
            count(item["before"], 255)
            count(item["after"], 255)
            last = count(item["at_ns"], r["elapsed_ns"], last)
        status = faults.evaluate(plan, budget, r["events"])
        require(status == r["status"] and r["matched"] == (status in faults.MATCHED))
        if not r["matched"]:
            require(r is records[-1])
            return
    require(not data["lab"] or len(records) == len(faults.PLANS))


def progress(data):
    keys(data, "schema scenario idle_s worker_limit_s timeout_s status exit_code elapsed_s counts events")
    require(data["scenario"] in SCENARIOS)
    state = Progress()
    end = number(data["elapsed_s"])
    when = 0
    require(type(data["events"]) is list)
    for row in data["events"]:
        keys(row, "event worker value at_s")
        when = number(row["at_s"], when, end)
        count(row["worker"], 1)
        text = f"{row['event']} {row['worker']}"
        if row["value"] is not None:
            text += f" {row['value']}"
        state.record(text.encode("ascii"), when)
    require(state.events == data["events"] and state.counts == data["counts"])
    require(all(type(c) is int for c in data["counts"]))
    require(data["exit_code"] is None or type(data["exit_code"]) is int)
    limits = [number(data[k], 0, 300) for k in ("idle_s", "worker_limit_s", "timeout_s")]
    require(min(limits) > 0)
    status = state.outcome(end, data["exit_code"], *limits)
    require(status and status == data["status"])


def soak(data):
    keys(data, "schema seconds status exit_code samples summary")
    require(count(data["seconds"], 7200) in endurance.PROFILES.values())
    samples, status = data["samples"], data["status"]
    require(type(samples) is list and len(samples) <= 1500)
    previous = [0] * 4
    when = errors = cpu = 0
    for s in samples:
        keys(s, "at_s interval_s cpu_s rss_kib workers requests_per_s errors")
        interval = number(s["interval_s"])
        require(interval > 0 and math.isclose(number(s["at_s"]) - when, interval))
        when = s["at_s"]
        if s["rss_kib"] is not None:
            count(s["rss_kib"], 2**53, 1)
            cpu = number(s["cpu_s"], cpu)
        else:
            require(s["cpu_s"] is None)
        counts = s["workers"]
        require(type(counts) is list and len(counts) == 4)
        for old, new in zip(previous, counts):
            require(count(new, 2**53, old) % 1000 == 0)
        completed = sum(counts) - sum(previous)
        errors = count(s["errors"], errors + completed, errors)
        require(math.isclose(number(s["requests_per_s"]), completed / interval))
        previous = counts
    code = data["exit_code"]
    require(status in ("pass", "wrong_answer", "incomplete", "driver_failure", "process_timeout"))
    if status == "process_timeout":
        require(code is None)
    else:
        require(type(code) is int and (code != 0) == (status == "driver_failure"))
    if status in ("pass", "wrong_answer"):
        require(min(previous) > 0 and when >= data["seconds"] and (errors == 0) == (status == "pass"))
    require(data["summary"] == (endurance.summarize(samples) if status == "pass" else None))


VALIDATORS = {"workers-v1": workers, "reservations-v1": shop, "faults-v1": fault_plan,
              "progress-v1": progress, "endurance-v1": soak}


def read(path):
    with path.open("rb") as source:
        raw = source.read(4_000_001)
    require(len(raw) <= 4_000_000)
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    require(type(data) is dict)
    demo = data.pop("simulation", False)
    require(type(demo) is bool)
    VALIDATORS[data["schema"]](data)
    return data, demo
