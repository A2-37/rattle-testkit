"""Validate complete compiler lab collections before comparing or rendering."""
import compatibility as env
import diagnostic_testing as diag
import differential as diff
import metamorphic as meta
import proof_regression as proof

LABS = ("diagnostics", "proofs", "differential", "relations")
FILES = ("environment",) + LABS


def require(condition):
    if not condition:
        raise ValueError("invalid compiler report")


def exact(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys))


def number(value, limit):
    return type(value) is int and 0 <= value <= limit


def validate_relations(data):
    count, seed = data["count"], data["seed"]
    require(number(count, 256) and count > 0)
    require(data["mutant"] is None or data["mutant"] in meta.MUTANTS)
    if seed is None:
        require(count == 1 and isinstance(data["replay"], list) and meta.valid(data["replay"]))
        inputs = [tuple(data["replay"])]
    else:
        require(number(seed, meta.MAX_SEED) and data["replay"] is None)
        inputs = meta.generate(seed, count)
    failures = data["failures"]
    exact(failures, meta.RELATIONS)
    require(all(number(v, count) for v in failures.values()))
    witness = data["witness"]
    if not any(failures.values()):
        require(witness is None)
        return
    exact(witness, ("original", "reduced", "index", "violations", "trials"))
    index = witness["index"]
    require(number(index, count - 1) and number(witness["trials"], 768))
    original, reduced = witness["original"], witness["reduced"]
    require(isinstance(original, list) and meta.valid(original) and tuple(original) == inputs[index])
    require(isinstance(reduced, list) and meta.valid(reduced))
    require(all(a <= b for a, b in zip(reduced, original)))
    signature = witness["violations"]
    require(isinstance(signature, list) and signature
            and signature == [k for k in meta.RELATIONS if k in signature])
    for key, total in failures.items():
        require(int(key in signature) <= total <= count - index - int(key not in signature))


def validate_modes(data):
    require(type(data["mutant"]) is bool)
    rows = data["cases"]
    require(isinstance(rows, list))
    keys = [(name, mode) for name in diff.PROGRAMS for mode in diff.MODES]
    require(len(rows) == len(keys))
    for row, (name, mode) in zip(rows, keys):
        exact(row, ("case", "mode", "expected", "actual", "outcome"))
        require((row["case"], row["mode"]) == (name, mode))
        target, value, status = row["expected"], row["actual"], row["outcome"]
        require(number(target, 255) and target == diff.PROGRAMS[name][1] and status in diff.OUTCOMES)
        if value is None:
            require(status in ("timeout", "unobserved", "unavailable", "unsupported", "inconsistent"))
        else:
            require(number(value, 255))
            require(status in (("match", "test_error", "output_mismatch") if value == target
                               else ("status_mismatch", "inconsistent")))


def validate(data):
    exact(data, FILES)
    identity = env.snapshot(data["environment"])["compiler_sha256"]
    require(identity is not None)
    for name in LABS:
        report = data[name]
        fields = {"schema", "compiler_sha256"}
        if name == "relations":
            fields.update(("seed", "count", "mutant", "replay", "failures", "witness"))
        else:
            fields.add("cases")
            if name == "differential":
                fields.add("mutant")
        exact(report, fields)
        require(report["schema"] == "rattle-" + name + "/1" and report["compiler_sha256"] == identity)
    for name, cases, allowed in [
            ("diagnostics", diag.CASES, dict.fromkeys(("control", "invalid", "repair"), diag.OUTCOMES)),
            ("proofs", proof.SCENARIOS, {"proof": proof.PROOFS, "runtime": proof.TESTS})]:
        rows = data[name]["cases"]
        require(isinstance(rows, list) and len(rows) == len(cases))
        for row, key in zip(rows, cases):
            exact(row, {"case", *allowed})
            require(row["case"] == key and all(row[k] in v for k, v in allowed.items()))
    validate_modes(data["differential"])
    validate_relations(data["relations"])
    return data


def read(folder):
    return validate({name: env.load_report(folder / (name + ".json")) for name in FILES})


def changes(before, after):
    """Compare observations only where the two runs used the same inputs."""
    result = {}
    for name in LABS:
        old, new = before[name], after[name]
        if name == "relations":
            fields = ("count", "seed", "replay", "mutant")
            if any(old[key] != new[key] for key in fields):
                result[name] = None
            else:
                result[name] = [k for k in meta.RELATIONS if old["failures"][k] != new["failures"][k]]
        elif old.get("mutant") != new.get("mutant"):
            result[name] = None
        else:
            result[name] = [a["case"] + (" / " + a["mode"] if "mode" in a else "")
                            for a, b in zip(old["cases"], new["cases"]) if a != b]
    return result


def synthetic():
    """An intentionally broken teaching example kept separate from live JSON."""
    identity = "a" * 64

    def report(name, **values):
        return dict(schema="rattle-" + name + "/1", compiler_sha256=identity, **values)

    return {
        "environment": dict(schema="rattle-environment/1", revision="b"*40,
                            compiler_sha256=identity, bazel="9.3.1", os="linux", arch="x86_64",
                            target="//projects/packing:packing_test", dialect="rt",
                            verification="proved", mode="default", steps=list(env.STEPS)),
        "diagnostics": report("diagnostics", cases=[
            dict(case=k, control="accepted", invalid="expected_error", repair="accepted")
            for k in diag.CASES]),
        "proofs": report("proofs", cases=[
            dict(case=k, proof=v[-1], runtime=proof.RUNTIME.get(k, "not_requested"))
            for k, v in proof.SCENARIOS.items()]),
        "differential": report("differential", mutant=True, cases=[
            dict(case=k, mode=m, expected=v[1], actual=23 if k == "packing" else v[1],
                 outcome="status_mismatch" if k == "packing" else "match")
            for k, v in diff.PROGRAMS.items() for m in diff.MODES]),
        "relations": report("relations", seed=None, count=1, replay=[143, 101], mutant="packing",
                            failures={k: int(k == "another_box") for k in meta.RELATIONS},
                            witness=dict(index=0, original=[143, 101], reduced=[0, 0],
                                         violations=["another_box"], trials=2)),
    }
