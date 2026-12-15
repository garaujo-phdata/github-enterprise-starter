"""Copy the source templates into this skill's assets, or check that the copies are in sync.

Run from anywhere inside the starter repository:

    python skills/scaffold-cicd-project/scripts/sync_bundle.py          # refresh the bundle
    python skills/scaffold-cicd-project/scripts/sync_bundle.py --check  # CI: fail on any drift

The bundle map is `bundle` in assets/manifest.json. Entries are single files, whole directories
(exclusive: the asset directory may hold nothing the source does not), or one job extracted from
a workflow file. This is a maintainer tool; it is not used when the skill generates a project.
"""

import argparse
import sys
from pathlib import Path

from scaffold_lib import SKILL_DIR, extract_job, is_ignored, load_manifest

REPO_ROOT = SKILL_DIR.parents[1]


def expected_files(entry: dict, repo: Path) -> dict[str, bytes]:
    """Map asset path (relative to the skill) to the bytes it must contain."""
    out: dict[str, bytes] = {}
    if "source_dir" in entry:
        src = repo / entry["source_dir"]
        exclude = set(entry.get("exclude", []))
        for path in sorted(src.rglob("*")):
            rel = path.relative_to(src)
            if path.is_file() and not is_ignored(rel) and rel.as_posix() not in exclude:
                out[f"{entry['asset_dir']}/{rel.as_posix()}"] = path.read_bytes()
    elif "job" in entry:
        text = (repo / entry["source"]).read_text()
        out[entry["asset"]] = extract_job(text, entry["job"]).encode()
    else:
        out[entry["asset"]] = (repo / entry["source"]).read_bytes()
    return out


def actual_dir_files(entry: dict) -> set[str]:
    base = SKILL_DIR / entry["asset_dir"]
    if not base.is_dir():
        return set()
    return {
        f"{entry['asset_dir']}/{p.relative_to(base).as_posix()}"
        for p in base.rglob("*")
        if p.is_file() and not is_ignored(p.relative_to(base))
    }


def check(repo: Path = REPO_ROOT) -> list[str]:
    problems = []
    for entry in load_manifest()["bundle"]:
        expected = expected_files(entry, repo)
        for asset, data in expected.items():
            path = SKILL_DIR / asset
            if not path.is_file():
                problems.append(f"missing: {asset}")
            elif path.read_bytes() != data:
                problems.append(f"drift: {asset} differs from its source")
        if "asset_dir" in entry:
            for extra in sorted(actual_dir_files(entry) - set(expected)):
                problems.append(f"unexpected file in synced directory: {extra}")
    return problems


def sync(repo: Path = REPO_ROOT) -> None:
    for entry in load_manifest()["bundle"]:
        expected = expected_files(entry, repo)
        for extra in actual_dir_files(entry) - set(expected) if "asset_dir" in entry else ():
            (SKILL_DIR / extra).unlink()
        for asset, data in expected.items():
            path = SKILL_DIR / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report drift and exit nonzero")
    args = parser.parse_args()
    if args.check:
        problems = check()
        for problem in problems:
            print(f"FAIL: {problem}")
        if problems:
            print("Bundle is out of sync. Run sync_bundle.py (without --check) and commit the result.")
            return 1
        print("bundle is in sync with the source templates")
        return 0
    sync()
    print("bundle refreshed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
