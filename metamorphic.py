"""Exercise related inputs and shrink reproducible violations in the byte domain."""
import argparse
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory

from compatibility import digest, save_report
from compiler_lab import events_for, invoke

SOURCE = Path(__file__).resolve().parent / "examples/relations/main.rt"
RELATIONS = ("sort_twice", "rejected_order", "another_box", "reverse_twice",
             "halve", "push_pop")
MUTANTS = {"packing": ("a / 10", "a / 11"),
           "inventory": ("if b > a { a }", "if b > a { 0u8 }")}
MAX_SEED = 2**32 - 1


def valid(pair):
    return (len(pair) == 2 and all(type(x) is int for x in pair)
            and 0 <= pair[0] <= 245 and 0 <= pair[1] <= 255)


def generate(seed, count):
    if not 0 <= seed <= MAX_SEED or not 1 <= count <= 256:
        raise ValueError("bad generation settings")
    rng = random.Random(seed)
    return [(rng.randrange(246), rng.randrange(256)) for _ in range(count)]


def evaluate(run, pair):
    if not valid(pair):
        raise ValueError("outside domain")
    a, b = pair
    base = run(a, b)
    low, high, _, boxes, first, second, half, shifted, popped, remaining = base
    checks = (
        run(low, high)[:2] == (low, high),
        run(a, a + 1)[2] == run(a, 0)[2] == a,
        run(a + 10, b)[3] == boxes + 1,
        run(first, second)[4:6] == pair,
        half == shifted,
        (remaining, popped) == pair,
    )
    return tuple(name for name, ok in zip(RELATIONS, checks) if not ok)


def reduce_failure(pair, check, signature, budget=768):
    """Minimize one coordinate at a time, retaining the entire failed relation set."""
    if not valid(pair) or not signature or check(pair) != signature:
        raise ValueError("unreproducible failure")
    trials = 0
    current = pair
    while True:
        previous = current
        for index in range(2):
            for value in range(current[index]):
                if trials >= budget:
                    raise ValueError("incomplete reduction")
                candidate = list(current)
                candidate[index] = value
                trials += 1
                if check(tuple(candidate)) == signature:
                    current = tuple(candidate)
                    break
        if previous == current:
            break
    if check(current) != signature:
        raise ValueError("unstable reduction")
    return current, trials


def execute(binary, a, b):
    result = subprocess.run([binary, str(a), str(b)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
    parts = result.stdout.split()
    if (result.returncode or len(parts) != 10
            or any(len(v) > 3 or not v.isdigit() or int(v) > 255 for v in parts)):
        raise ValueError("invalid driver result")
    return tuple(map(int, parts))


def exercise(run, inputs):
    counts = dict.fromkeys(RELATIONS, 0)
    witness = None
    for index, pair in enumerate(inputs):
        signature = evaluate(run, pair)
        for name in signature:
            counts[name] += 1
        if signature and witness is None:
            reduced, trials = reduce_failure(pair, lambda p: evaluate(run, p), signature)
            witness = {"index": index, "original": list(pair), "reduced": list(reduced),
                       "violations": list(signature), "trials": trials}
    return {"failures": counts, "witness": witness}


def build(root, folder, mutant):
    source = SOURCE.read_text(encoding="utf-8")
    if mutant:
        old, new = MUTANTS[mutant]
        if source.count(old) != 1:
            raise ValueError("stale mutation")
        source = source.replace(old, new)
    (folder / "src").mkdir()
    (folder / "src/main.rt").write_text(source, encoding="utf-8")
    (folder / "BUILD.bazel").write_text(
        'load("//bazel:rules.bzl", "rattle_binary")\n'
        'rattle_binary(name = "relations", proved = False, deps = ["//library/std"])\n',
        encoding="utf-8")
    target = "//" + folder.name + ":relations"
    code, events, _ = invoke(root, "build", [target])
    done = events_for(events, "targetCompleted", target)
    binary = root / "bazel-bin" / folder.name / "relations"
    if (code != 0 or len(done) != 1 or done[0]["completed"].get("success") is not True
            or not binary.is_file()):
        raise ValueError("no executable")
    return binary


def run(root, seed, count, mutant, replay):
    inputs = generate(seed, count) if replay is None else [tuple(replay)]
    if not valid(inputs[0]):
        raise ValueError("invalid replay")
    identity = digest(root / "build/rattle")
    with TemporaryDirectory(dir=root, prefix="relations_") as tmp:
        binary = build(root, Path(tmp), mutant)
        data = exercise(lambda a, b: execute(binary, a, b), inputs)
    return {"schema": "rattle-relations/1", "compiler_sha256": identity,
            "seed": seed if replay is None else None, "count": len(inputs),
            "mutant": mutant, "replay": replay, **data}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--count", type=int, default=32)
    parser.add_argument("--mutant", choices=MUTANTS)
    parser.add_argument("--replay", nargs=2, type=int, metavar=("A", "B"),
                        help="use this pair instead of seed and count")
    args = parser.parse_args(argv)
    try:
        data = run(args.workspace.resolve(), args.seed, args.count, args.mutant, args.replay)
        save_report(args.output, data)
    except (ValueError, TypeError, OSError, KeyError, AttributeError, subprocess.TimeoutExpired):
        print("Check the prepared module, input bounds and reproducibility. No result saved.",
              file=sys.stderr)
        return 2
    print("Input pairs", data["count"], "Violations", sum(data["failures"].values()))
    if data["witness"]:
        print("Replay the reduced failure with the same mutant and --replay",
              *data["witness"]["reduced"])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
