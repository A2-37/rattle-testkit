"""Demonstrate a state leak in a caller-provided working directory."""
from pathlib import Path
import sys

try:
    Path("testkit-probe.marker").touch(exist_ok=False)
except FileExistsError:
    print("A previous invocation left its marker here.")
    sys.exit(1)
print("Started without a marker.")
