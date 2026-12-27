"""Run the contributor suite without building Rattle, even on a configured host."""
import os
from pathlib import Path
import sys
import unittest

from verify_live import LIVE_TEST


def main():
    os.environ.pop("RATTLE_DIR", None)
    suite = unittest.TestLoader().discover(str(Path(__file__).resolve().parent))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    skipped = [case.id() for case, _ in result.skipped]
    if skipped != [LIVE_TEST] or result.testsRun < 2 or result.expectedFailures:
        print("Expected local checks and only the live Rattle stack test skipped.",
              file=sys.stderr)
        return 1
    if not result.wasSuccessful():
        return 1
    print(f"{result.testsRun - 1} local checks passed. Live Rattle verification skipped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
