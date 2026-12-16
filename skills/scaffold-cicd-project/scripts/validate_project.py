"""Validate a generated project before anything is published. Local only: no network, no credentials.

    validate_project.py --dir PROJECT --platform {snowflake,databricks,dbt,generic}
    validate_project.py --platform P --preflight      # list required tools and what is missing; changes nothing

Runs structural, credential and workflow checks plus the project's own lint, tests and static
validators, prints a report and writes it to PROJECT/.scaffold-validation.json together with a hash of
the validated files (algorithm `sha256-tree-v1`, see scaffold_lib.tree_hash) and a SHA-256 per file, so the
report names the exact tree that was tested. Each check is `passed`, `failed` or `not_run` (a required tool is missing; nothing is
installed). Overall: `passed` only if every check passed; any failure gives `failed`; otherwise `incomplete`.
publish_repo.py refuses to proceed unless the report is `passed` and still matches the files on disk.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from scaffold_lib import HASH_ALGORITHM, REPORT_NAME, file_hashes, is_text, list_files, load_manifest, tree_hash

CREDENTIAL_PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "GitHub token": r"\bgh[pousr]_[A-Za-z0-9]{36,}\b",
    "Databricks token": r"\bdapi[0-9a-f]{32}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b",
    "hardcoded password or secret": r"(?i)\b(password|passwd|client_secret|secret_key)\s*[:=]\s*['\"]?[A-Za-z0-9/+_-]{8,}",
}
CREDENTIAL_FILES = {".env", ".databrickscfg", "config.toml", "credentials", "id_rsa", "id_ed25519"}
CREDENTIAL_SUFFIXES = {".pem", ".p8", ".key", ".pfx", ".p12"}
# Platform identifiers that must never be hardcoded in a template-derived project.
HOSTED_PATTERNS = [r"\b[a-z0-9-]+\.snowflakecomputing\.com\b", r"\b[a-z0-9-]+\.cloud\.databricks\.com\b"]


# Things a local validation can never prove. Reported next to the result; they do not change `overall`
# because they cannot be run without credentials, but they must never be read as validated.
NOT_VALIDATED = {
    "dbt": ["dbt seed, dbt build, dbt test and the expected-results check (need Snowflake)"],
    "snowflake": ["Snowflake Scripting blocks (EXECUTE IMMEDIATE $$ ... $$) and all SQL semantics (need Snowflake)"],
    "databricks": ["databricks bundle validate and the job run (need a workspace)"],
    "generic": [],
}


# Python version the skill's own scripts need.
MIN_PYTHON = (3, 10)
# Tools each platform's validation needs: ("kind", name). A missing one makes the result `incomplete`,
# never `passed`. Nothing is installed by this script.
REQUIRED = {
    "generic": [("tool", "actionlint"), ("tool", "ruff"), ("module", "pytest")],
    "databricks": [("tool", "actionlint"), ("tool", "ruff"), ("module", "pytest"), ("module", "yaml")],
    "snowflake": [("tool", "actionlint"), ("tool", "ruff"), ("module", "yaml"), ("module", "sqlglot")],
    "dbt": [("tool", "actionlint"), ("tool", "ruff"), ("tool", "dbt"), ("module", "yaml"), ("module", "sqlglot")],
}
PIP_NAME = {"yaml": "pyyaml"}


def preflight(platform: str) -> list[dict]:
    """Status of every required tool for a platform, without running anything or installing anything."""
    rows = [
        {
            "tool": f"python>={MIN_PYTHON[0]}.{MIN_PYTHON[1]}",
            "found": sys.version_info >= MIN_PYTHON,
            "detail": sys.version.split()[0],
        }
    ]
    for kind, name in REQUIRED[platform]:
        found = (tool(name) is not None) if kind == "tool" else module_available(name)
        rows.append(
            {"tool": name, "found": found, "detail": "" if found else f"pip install {PIP_NAME.get(name, name)}"}
        )
    return rows


def tool(name: str) -> list[str] | None:
    """Command for a tool: on PATH, next to this interpreter, or as a Python module."""
    found = shutil.which(name) or shutil.which(name, path=str(Path(sys.executable).parent))
    if found:
        return [found]
    probe = subprocess.run([sys.executable, "-c", f"import {name}"], capture_output=True)
    return [sys.executable, "-m", name] if probe.returncode == 0 else None


def module_available(name: str) -> bool:
    return subprocess.run([sys.executable, "-c", f"import {name}"], capture_output=True).returncode == 0


def run(cmd: list[str], cwd: Path, env_extra: dict | None = None) -> tuple[bool, str]:
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **(env_extra or {})}
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env, timeout=300)
    except subprocess.TimeoutExpired:
        return False, f"timed out after 300 s: {' '.join(cmd[:3])}"
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()[-1500:]


class Report:
    def __init__(self) -> None:
        self.checks: list[dict] = []

    def add(self, name: str, status: str, detail: str = "") -> None:
        self.checks.append({"name": name, "status": status, "detail": detail})

    def result(self, name: str, ok: bool, detail: str = "") -> None:
        self.add(name, "passed" if ok else "failed", detail)

    @property
    def overall(self) -> str:
        statuses = {c["status"] for c in self.checks}
        return "failed" if "failed" in statuses else "incomplete" if "not_run" in statuses else "passed"


def check_structure(project: Path, template: dict, slug_hint: str | None, report: Report) -> None:
    problems = []
    produced = {p.as_posix() for p in list_files(project)}
    # A symlink is hashed by its target's content but published as a link: the report would not match.
    problems += [
        f"{p.relative_to(project).as_posix()}: symlinks are not allowed"
        for p in sorted(project.rglob("*"))
        if p.is_symlink()
    ]
    for required in ("README.md", "docs/NEXT-STEPS.md", ".gitignore", ".github/workflows/ci.yml"):
        if required not in produced:
            problems.append(f"missing {required}")
    for copy in template["copies"]:
        if copy["to"] not in (".",) and not any(
            p == copy["to"] or p.startswith(copy["to"].rstrip("/") + "/") for p in produced
        ):
            problems.append(f"nothing generated for {copy['to']}")
    for rel in sorted(produced):
        data = (project / rel).read_bytes()
        if not is_text(data):
            continue
        text = data.decode()
        if re.search(r"(?<!\$)\{\{[a-z0-9_]+\}\}", text):
            problems.append(f"{rel}: unresolved placeholder")
        for token in template["stale_tokens"]:
            if token in text:
                problems.append(f"{rel}: stale reference to {token!r}")
    report.result("structure", not problems, "; ".join(problems))


def check_credentials(project: Path, report: Report) -> None:
    problems = []
    for rel in list_files(project):
        if rel.name in CREDENTIAL_FILES or rel.suffix in CREDENTIAL_SUFFIXES:
            problems.append(f"{rel}: credential-like file")
            continue
        data = (project / rel).read_bytes()
        if not is_text(data):
            continue
        text = data.decode()
        for label, pattern in CREDENTIAL_PATTERNS.items():
            if re.search(pattern, text):
                problems.append(f"{rel}: looks like a {label}")
        for pattern in HOSTED_PATTERNS:
            if re.search(pattern, text, re.I):
                problems.append(f"{rel}: hardcoded platform host ({pattern})")
    report.result("no-credentials", not problems, "; ".join(problems))


def check_actionlint(project: Path, report: Report) -> None:
    cmd = tool("actionlint")
    if not cmd:
        report.add("actionlint", "not_run", "actionlint is not installed")
        return
    workflows = sorted(str(p) for p in (project / ".github" / "workflows").glob("*.y*ml"))
    # Explicit files: actionlint only auto-detects a project inside a git repository.
    ok, out = run([*cmd, *workflows], project)
    report.result("actionlint", ok, out)


def _python_checks(label: str, directory: Path, report: Report, env_extra: dict | None = None) -> None:
    ruff = tool("ruff")
    if ruff:
        ok, out = run([*ruff, "check", "--no-cache", "."], directory)
        report.result(f"{label}: ruff check", ok, out)
        ok, out = run([*ruff, "format", "--check", "--no-cache", "."], directory)
        report.result(f"{label}: ruff format", ok, out)
    else:
        report.add(f"{label}: ruff", "not_run", "ruff is not installed")
    if module_available("pytest"):
        ok, out = run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], directory, env_extra)
        report.result(f"{label}: pytest", ok, out)
    else:
        report.add(f"{label}: pytest", "not_run", "pytest is not installed")


def _lint_validator(project: Path, rel_dir: str, report: Report) -> None:
    """Lint only (not format) the project's ci/ script: unused imports, undefined names, syntax errors."""
    ruff = tool("ruff")
    if not ruff:
        report.add(f"{rel_dir}: ruff check", "not_run", "ruff is not installed")
        return
    # Isolated and fixed rules: these projects ship no ruff config, and a user-level one must not decide.
    ok, out = run([*ruff, "check", "--isolated", "--select", "E9,F", "--no-cache", "."], project / rel_dir)
    report.result(f"{rel_dir}: ruff check", ok, out)


def _own_validator(project: Path, rel: str, modules: list[str], report: Report) -> None:
    missing = [m for m in modules if not module_available(m)]
    if missing:
        report.add(f"{rel}", "not_run", f"missing Python module(s): {', '.join(missing)}")
        return
    ok, out = run([sys.executable, rel], project)
    report.result(rel, ok, out)


def check_dbt_parse(project: Path, report: Report) -> None:
    """`dbt parse` validates YAML, Jinja, refs and test definitions offline. It is not warehouse validation."""
    cmd = tool("dbt")
    if not cmd:
        report.add("dbt parse (offline)", "not_run", "dbt is not installed")
        return
    with tempfile.TemporaryDirectory() as scratch:
        env = {
            "DBT_TARGET_PATH": f"{scratch}/target",
            "DBT_LOG_PATH": f"{scratch}/logs",
            "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        }
        ok, out = run([*cmd, "parse"], project / "dbt", env)
    report.result("dbt parse (offline)", ok, out)


def validate(project: Path, platform: str) -> dict:
    manifest = load_manifest()
    template = manifest["templates"][platform]
    report = Report()
    check_structure(project, template, None, report)
    check_credentials(project, report)
    check_actionlint(project, report)
    if platform == "databricks":
        _python_checks("databricks", project / "databricks", report)
        _own_validator(project, "databricks/ci/validate.py", ["yaml"], report)
    elif platform == "dbt":
        _lint_validator(project, "dbt/ci", report)
        _own_validator(project, "dbt/ci/validate.py", ["yaml", "sqlglot"], report)
        check_dbt_parse(project, report)
    elif platform == "snowflake":
        _lint_validator(project, "snowflake/ci", report)
        _own_validator(project, "snowflake/ci/validate.py", ["yaml", "sqlglot"], report)
    else:
        _python_checks("generic", project, report, {"PYTHONPATH": str(project / "src")})
    return {
        "kit_version": manifest["kit_version"],
        "platform": platform,
        "tree_hash_algorithm": HASH_ALGORITHM,
        "tree_hash": tree_hash(project),
        "files": file_hashes(project),
        "overall": report.overall,
        # Labels as proven by this run. Whether the project's own GitHub CI ran, or it was deployed,
        # is never known here.
        "maturity": {
            "source_template_ci_validated": template["maturity"]["source_template_ci_validated"],
            "generated_project_locally_validated": report.overall == "passed",
            "generated_project_github_ci_validated": False,
            "deployment_tested": False,
        },
        "not_validated": NOT_VALIDATED[platform],
        "checks": report.checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", type=Path)
    parser.add_argument("--platform", required=True, choices=sorted(REQUIRED))
    parser.add_argument("--preflight", action="store_true", help="list required tools and exit; changes nothing")
    args = parser.parse_args()
    if args.preflight:
        rows = preflight(args.platform)
        for row in rows:
            print(f"[{'found' if row['found'] else 'MISSING':^7}] {row['tool']} {row['detail']}".rstrip())
        if not all(r["found"] for r in rows):
            print(
                "Missing tools make validation `incomplete`, never `passed`. Install only after the user authorizes it."
            )
        return 0 if all(r["found"] for r in rows) else 1
    if args.dir is None:
        parser.error("--dir is required unless --preflight is given")
    project = args.dir.resolve()
    if not project.is_dir():
        print(f"ERROR: {project} is not a directory", file=sys.stderr)
        return 2
    result = validate(project, args.platform)
    (project / REPORT_NAME).write_text(json.dumps(result, indent=2) + "\n")
    for check in result["checks"]:
        detail = f"  ({check['detail'][:200]})" if check["status"] != "passed" and check["detail"] else ""
        print(f"[{check['status']:^8}] {check['name']}{detail}")
    for item in result["not_validated"]:
        print(f"NOT VALIDATED (needs credentials): {item}")
    print(f"OVERALL: {result['overall']}")
    return 0 if result["overall"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
