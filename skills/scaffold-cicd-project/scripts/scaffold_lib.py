"""Shared helpers for the scaffold-cicd-project scripts. Standard library only."""

import hashlib
import json
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
MANIFEST = SKILL_DIR / "assets" / "manifest.json"

# Never copied into the bundle, never part of a generated project's hash.
IGNORED_DIRS = {
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    ".git",
    ".databricks",
    "target",
    "dbt_packages",
    "logs",
}
IGNORED_SUFFIXES = {".pyc"}
IGNORED_FILES = {".user.yml"}  # written by dbt next to profiles.yml
REPORT_NAME = ".scaffold-validation.json"

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{1,38}[a-z0-9]$")


def load_manifest() -> dict:
    return json.loads(MANIFEST.read_text())


def is_ignored(path: Path) -> bool:
    parts = set(path.parts)
    return (
        bool(parts & IGNORED_DIRS)
        or path.suffix in IGNORED_SUFFIXES
        or path.name in IGNORED_FILES
        or any(p.endswith(".egg-info") for p in path.parts)
    )


def list_files(root: Path) -> list[Path]:
    """Relative paths of all non-ignored files under root, sorted."""
    return sorted(
        p.relative_to(root)
        for p in root.rglob("*")
        if p.is_file() and not is_ignored(p.relative_to(root)) and p.name != REPORT_NAME
    )


def tree_hash(root: Path) -> str:
    """Content hash of a project tree (paths and bytes), independent of caches and reports."""
    digest = hashlib.sha256()
    for rel in list_files(root):
        digest.update(rel.as_posix().encode() + b"\0")
        digest.update((root / rel).read_bytes() + b"\0")
    return digest.hexdigest()


def extract_job(workflow_text: str, job: str) -> str:
    """Return the text block of one job (with its leading comment lines) from a workflow.

    A job starts at `  <job>:` (two-space indent under `jobs:`) and ends at the first blank line
    or end of file. The CI workflows this is used on keep each job free of blank lines.
    """
    lines = workflow_text.splitlines()
    start = next((i for i, line in enumerate(lines) if line == f"  {job}:"), None)
    if start is None:
        raise ValueError(f"job {job!r} not found")
    first = start
    while first > 0 and lines[first - 1].startswith("  #"):
        first -= 1
    end = start + 1
    while end < len(lines) and lines[end].strip() != "":
        end += 1
    return "\n".join(lines[first:end]) + "\n"


def is_text(data: bytes) -> bool:
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return b"\0" not in data
