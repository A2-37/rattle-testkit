"""Control, injected delay and extra allocation for the Python-only exercise."""
import argparse
import time


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=("control", "delay", "allocate"))
    args = parser.parse_args(argv)
    if args.variant == "delay":
        time.sleep(0.080)
    if args.variant == "allocate":
        # Touch every page so a lazy allocation does real work.
        scratch = bytearray(16 * 1024 * 1024)
        for offset in range(0, len(scratch), 4096):
            scratch[offset] = 1
    if sum(range(10000)) != 49995000:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
