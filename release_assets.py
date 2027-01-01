"""Build or verify the public offline files for the checked-out Testkit version."""
import argparse
import hashlib
from pathlib import Path
import re
import sys

from compatibility_dashboard import render
from compatibility_reports import synthetic
from docs.community import build_guide

ROOT = Path(__file__).resolve().parent


def version():
    value = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    if not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", value):
        raise ValueError("invalid version")
    return value


def assets():
    """Only the checked-in guide and the built-in simulation are public assets."""
    prefix = "rattle-testkit-" + version()
    guide = (build_guide.HERE / "index.html").read_text(encoding="utf-8")
    if "Source digest " + build_guide.digest() not in guide:
        raise ValueError("stale guide")
    example, _ = render(synthetic(), demo=True)
    files = {prefix + "-guide.html": guide.encode("utf-8"),
             prefix + "-exercise.html": example.encode("utf-8")}
    checksums = "".join(hashlib.sha256(files[name]).hexdigest() + "  " + name + "\n"
                        for name in sorted(files))
    files["SHA256SUMS"] = checksums.encode("ascii")
    return files


def verify(folder, files):
    if {p.name for p in folder.iterdir()} != set(files):
        raise ValueError("unexpected asset list")
    for name, data in files.items():
        path = folder / name
        if (path.is_symlink() or not path.is_file() or path.stat().st_size != len(data)
                or path.read_bytes() != data):
            raise ValueError("unexpected file")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--output", type=Path, help="create a new asset directory")
    group.add_argument("--verify", type=Path, help="compare a download with this version")
    args = parser.parse_args(argv)
    try:
        files = assets()
        if args.output:
            args.output.mkdir()
            for name, data in files.items():
                with (args.output / name).open("xb") as handle:
                    handle.write(data)
        verify(args.output or args.verify, files)
    except (OSError, ValueError):
        print("Check the version, guide freshness and exact set of release files.", file=sys.stderr)
        return 2
    print("Verified the field guide, synthetic exercise and SHA256SUMS.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
