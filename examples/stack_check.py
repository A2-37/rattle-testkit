"""Small Python fixture for Testkit. No Rattle compiler or Bazel is involved."""
import argparse
import sys


class Stack:
    def __init__(self):
        self.items = []

    def push(self, item):
        self.items.append(item)

    def pop(self):
        return self.items.pop()


class BrokenStack(Stack):
    def pop(self):
        return self.items.pop(0)  # Deliberate defect: removes the oldest item.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=("broken", "control", "fixed"))
    args = parser.parse_args()
    stack = BrokenStack() if args.version == "broken" else Stack()
    for value in (1, 2, 3):
        stack.push(value)
    # A harmless change to the test should leave the expected order intact.
    expected = list(reversed([1, 2, 3])) if args.version == "control" else [3, 2, 1]
    actual = [stack.pop() for _ in range(3)]
    if actual != expected:
        print(f"LIFO violation: expected {expected}, got {actual}")
        return 1
    print("LIFO order verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
