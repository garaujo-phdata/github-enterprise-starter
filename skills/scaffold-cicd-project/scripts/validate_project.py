"""Validate a generated project before anything is published. Local only: no network, no credentials.

    validate_project.py --dir PROJECT --platform {snowflake,databricks,dbt,generic}

Runs structural, credential and workflow checks plus the project's own lint, tests and static
validators, prints a report and writes it to PROJECT/.scaffold-validation.json together with a hash of
the validated files. Each check is `passed`, `failed` or `not_run` (a required tool is missing; nothing is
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

from scaffold_lib import REPORT_NAME, is_text, list_files, load_manifest, tree_hash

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
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env, timeout=300)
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
        _own_validator(project, "dbt/ci/validate.py", ["yaml", "sqlglot"], report)
        check_dbt_parse(project, report)
    elif platform == "snowflake":
        _own_validator(project, "snowflake/ci/validate.py", ["yaml", "sqlglot"], report)
    else:
        _python_checks("generic", project, report, {"PYTHONPATH": str(project / "src")})
    return {
        "kit_version": manifest["kit_version"],
        "platform": platform,
        "tree_hash": tree_hash(project),
        "overall": report.overall,
        "not_validated": NOT_VALIDATED[platform],
        "checks": report.checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--platform", required=True)
    args = parser.parse_args()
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
