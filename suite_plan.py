"""Plan a bounded list of trusted projects before the first Bazel invocation."""
import json
from pathlib import Path

from project_cases import read_project, unique_fields


def read_suite(path):
    with path.open("rb") as stream:
        raw = stream.read(32769)
    if len(raw) > 32768:
        raise ValueError("oversized suite")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or set(data) != {"projects"}:
        raise ValueError("invalid suite")
    files = data["projects"]
    if not isinstance(files, list) or not 1 <= len(files) <= 64:
        raise ValueError("invalid project count")
    projects = []
    for name in files:
        if (not isinstance(name, str) or not name.endswith(".json")
                or Path(name).anchor or "\\" in name or ":" in name):
            raise ValueError("expected a relative manifest path")
        projects.append(read_project(path.parent / name))
    if (len({p["case_id"].lower() for p in projects}) != len(projects)
            or len({p["target"] for p in projects}) != len(projects)):
        raise ValueError("duplicate project ID or target")
    return projects


def folder(root, project):
    return root / ("target-" + project["case_id"])


def check_scope(root, projects):
    """Require an explicitly completed index before consuming any candidates."""
    with (root / "suite.json").open(encoding="utf-8") as stream:
        data = json.load(stream, object_pairs_hook=unique_fields)
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("invalid suite baseline")
    rows = data.get("targets")
    if (not isinstance(rows, list) or len(rows) != len(projects)
            or any(not isinstance(row, dict) or row.get("status") != "complete" for row in rows)
            or {(r["case_id"], r["target"]) for r in rows}
            != {(p["case_id"], p["target"]) for p in projects}):
        raise ValueError("incompatible suite baseline")
