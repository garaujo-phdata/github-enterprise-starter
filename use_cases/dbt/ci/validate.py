"""Static checks for use_cases/dbt. Runs in CI without Snowflake access.

What this covers: project structure, YAML, dependency pins, SQL syntax (Jinja stubbed out), the expected
results recomputed from the seed, credential handling and the deploy workflow's security and gating.
What it does NOT cover: `dbt seed`, `dbt build` and `dbt test` execute in Snowflake, so they only run in
the deploy workflow (or a real PR build, see the README). `dbt parse` runs as a separate CI step.
"""

import csv
import re
import sys
from decimal import Decimal
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "use_cases" / "dbt"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-dbt.yml"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
errors: list[str] = []

# Models and tests are queries. Anything else, including sqlglot's generic Command node and stray
# expressions such as `THIS IS NOT SQL`, is rejected.
ALLOWED_STATEMENTS = (exp.Select, exp.SetOperation)


def check(ok: bool, message: str) -> None:
    if not ok:
        errors.append(message)


def load_yaml(path: Path):
    try:
        return yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        errors.append(f"{path.relative_to(ROOT)}: invalid YAML: {exc}")
        return None


def strip_jinja(text: str) -> str:
    """Replace dbt Jinja with plain SQL so a generic parser can read the model."""
    text = re.sub(r"\{#.*?#\}", "", text, flags=re.S)
    text = re.sub(r"\{\{\s*config\(.*?\)\s*\}\}", "", text, flags=re.S)
    text = re.sub(r"\{\{\s*(?:ref|source)\(\s*'(?:[^']*',\s*')?([^']+)'\s*\)\s*\}\}", r"\1", text)
    return text


def parse_sql(name: str, text: str) -> None:
    """Syntax check only. A statement the parser does not understand is an error, never a pass."""
    try:
        statements = [s for s in sqlglot.parse(text, read="snowflake") if s is not None]
    except sqlglot.errors.SqlglotError as exc:
        errors.append(f"{name}: SQL does not parse: {exc}")
        return
    check(bool(statements), f"{name}: no SQL statement found")
    for statement in statements:
        # sqlglot falls back to a generic Command node for syntax it cannot parse (for example a typo
        # such as CREATE TABEL), and parses prose as an expression. Only a query is valid here.
        check(
            isinstance(statement, ALLOWED_STATEMENTS),
            f"{name}: unsupported or invalid SQL ({type(statement).__name__}): {statement.sql()[:60]}",
        )
    check("{{" not in text and "{%" not in text, f"{name}: Jinja left after stubbing (unsupported construct)")


# Structure and YAML.
for required in (
    "dbt_project.yml", "profiles.yml", "requirements.txt", "README.md", "seeds/raw_sales.csv",
    "models/staging/stg_sales.sql", "models/marts/sales_by_unit.sql", "macros/cleanup.sql",
    "tests/assert_sales_by_unit_expected_results.sql",
):  # fmt: skip
    check((EXAMPLE / required).is_file(), f"{required} is missing")
for path in EXAMPLE.rglob("*.y*ml"):
    load_yaml(path)
project = load_yaml(EXAMPLE / "dbt_project.yml") or {}
profiles = load_yaml(EXAMPLE / "profiles.yml") or {}
check(project.get("profile") in profiles, "dbt_project.yml profile is not defined in profiles.yml")
check(project.get("config-version") == 2, "dbt_project.yml config-version must be 2")
check(len(list((EXAMPLE / "models").rglob("*.sql"))) >= 2, "expected a staging and a mart model")
check(list((EXAMPLE / "models/staging").glob("*.sql")), "no staging model")
check(list((EXAMPLE / "models/marts").glob("*.sql")), "no mart model")
check("data_tests" in (EXAMPLE / "models/marts/_marts.yml").read_text(), "mart model has no data tests")

# Dependencies and supported versions.
requirement = r"(dbt-core|dbt-snowflake)==\d+\.\d+\.\d+"
reqs = [
    line.strip() for line in (EXAMPLE / "requirements.txt").read_text().splitlines() if line.strip() and not line.startswith("#")
]
check(all(re.fullmatch(requirement, line) for line in reqs), "requirements.txt: every line must pin dbt-core or dbt-snowflake with ==")
check({re.split(r"[=<>~!]", line)[0] for line in reqs} == {"dbt-core", "dbt-snowflake"}, "requirements.txt must pin dbt-core and dbt-snowflake")
dbt_core = next((m.group(1) for line in reqs if (m := re.fullmatch(r"dbt-core==(\d+\.\d+\.\d+)", line))), "")
supported = project.get("require-dbt-version")
check(
    isinstance(supported, list) and len(supported) == 2 and supported[0].startswith(">=") and supported[1].startswith("<"),
    "dbt_project.yml require-dbt-version must give a lower and an upper bound",
)
if isinstance(supported, list) and len(supported) == 2 and dbt_core:
    low = tuple(int(x) for x in supported[0][2:].split("."))
    high = tuple(int(x) for x in supported[1][1:].split("."))
    version = tuple(int(x) for x in dbt_core.split("."))
    check(low <= version < high, f"pinned dbt-core {dbt_core} is outside require-dbt-version {supported}")
packages_file = EXAMPLE / "packages.yml"
if packages_file.exists():
    for package in (load_yaml(packages_file) or {}).get("packages", []):
        check(
            "git" not in package and re.fullmatch(r"\d+\.\d+\.\d+", str(package.get("version", ""))) is not None,
            f"packages.yml: {package} must use a registry package with an exact version",
        )

# Profile: nothing literal, no password or key, workload identity only.
for name, output in (profiles.get(project.get("profile"), {}) or {}).get("outputs", {}).items():
    check(output.get("type") == "snowflake", f"profile output {name}: type must be snowflake")
    check(output.get("authenticator") == "workload_identity", f"profile output {name}: authenticator must be workload_identity")
    for key in ("password", "private_key", "private_key_path", "private_key_passphrase", "client_secret"):
        check(key not in output, f"profile output {name}: must not define {key}")
    for key in ("account", "user", "role", "warehouse", "database", "schema", "token"):
        check("env_var(" in str(output.get(key, "")), f"profile output {name}: {key} must come from env_var")
    check("DBT_ENV_SECRET_" in str(output.get("token", "")), f"profile output {name}: token must use a DBT_ENV_SECRET_ variable so dbt scrubs it from logs")
    check(output.get("threads") == 1, f"profile output {name}: threads must be 1 (short-lived OIDC token, deterministic order)")
check(set((profiles.get(project.get("profile"), {}) or {}).get("outputs", {})) == {"demo"}, "profile must define only the demo output")

# SQL: models and tests parse; none of them changes objects or privileges.
for path in sorted([*(EXAMPLE / "models").rglob("*.sql"), *(EXAMPLE / "tests").rglob("*.sql")]):
    text = strip_jinja(path.read_text())
    name = str(path.relative_to(EXAMPLE))
    parse_sql(name, text)
    code = re.sub(r"'[^']*'", "''", re.sub(r"--.*", "", text))
    check(not re.search(r"\b(DROP|TRUNCATE|DELETE|GRANT|USE|ALTER|CREATE)\b", code, re.I), f"{name}: statement other than a query")
macro = (EXAMPLE / "macros/cleanup.sql").read_text()
check(not re.search(r"drop\s+(schema|database)|create\s+(schema|database|role|user)|\bgrant\b", macro, re.I), "cleanup macro touches a schema, database or privileges")
check("phdata-demo:dbt-cd" in macro, "cleanup macro does not check the ownership marker")
check("check_target_schema" in macro and "fullmatch" in macro, "macros must refuse foreign objects and non-identifier schema names")

# Expected results: recompute from the seed and compare with the verification test.
with (EXAMPLE / "seeds/raw_sales.csv").open() as handle:
    rows = list(csv.DictReader(handle))
check(0 < len(rows) <= 50, "seed must be a small synthetic file (1 to 50 rows)")
totals: dict[str, list[Decimal]] = {}
for row in rows:
    unit = totals.setdefault(row["business_unit"].strip(), [Decimal(0), Decimal(0)])
    unit[0] += int(row["transactions"])
    unit[1] += Decimal(row["revenue"])
test_sql = (EXAMPLE / "tests/assert_sales_by_unit_expected_results.sql").read_text()
declared = {
    unit: [Decimal(tx), Decimal(revenue)]
    for unit, tx, revenue in re.findall(r"\(\s*'([^']+)'\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)", test_sql)
}
check(declared == totals, f"expected results in the verification test {declared} differ from the seed totals {totals}")
check("verify" in test_sql.split("\n", 1)[0], "verification test must be tagged 'verify'")
check(not re.search(r"@|\bemail\b|\bssn\b", (EXAMPLE / "seeds/raw_sales.csv").read_text(), re.I), "seed looks like it holds personal data")

# Workflow policy: deploy workflow.
wf_text = WORKFLOW.read_text()
wf = load_yaml(WORKFLOW) or {}
if not wf.get("jobs", {}).get("run"):
    errors.append("deploy-dbt.yml: unreadable or has no `run` job; workflow checks skipped")
    print("\n".join(f"FAIL: {e}" for e in errors))
    sys.exit(1)
triggers = wf.get(True, wf.get("on"))  # PyYAML reads the key `on` as boolean True
check(set(triggers) == {"workflow_dispatch"}, "deploy workflow must trigger only on workflow_dispatch")
check(wf["permissions"] == {"contents": "read", "id-token": "write"}, "unexpected deploy workflow permissions")
check("concurrency" in wf and wf["concurrency"].get("cancel-in-progress") is False, "concurrency group missing")
job = wf["jobs"]["run"]
check("timeout-minutes" in job, "job has no timeout")
check("refs/heads/main" in job.get("if", ""), "job is not restricted to main")
check("dbt-demo-cleanup" in str(job.get("environment")) and "dbt-demo'" in str(job.get("environment")), "deploy and cleanup must use separate environments")
check("secrets." not in wf_text, "deploy workflow must not use secrets (OIDC needs none)")
check("use-oidc: true" in wf_text, "OIDC is not enabled")
check("pull_request_target" not in wf_text, "pull_request_target is not allowed")
for var in ("ACCOUNT", "USER", "ROLE", "WAREHOUSE", "DATABASE", "SCHEMA"):
    check(f"vars.SNOWFLAKE_{var}" in wf_text, f"SNOWFLAKE_{var} must come from an Environment variable")
steps = {step.get("name"): step for step in job["steps"]}
for step in job["steps"]:
    # User-controlled values (inputs, event data) must reach scripts through env, never through ${{ }}.
    check(not re.search(r"\$\{\{\s*(inputs|github\.event|github\.head_ref)", step.get("run", "")), f"{step.get('name')}: expression injected into a script")
names = list(steps)
check("Check target schema" in names and names.index("Check target schema") < names.index("Build and test"), "target schema must be checked before the build")
check("deploy" in steps.get("Check target schema", {}).get("if", ""), "schema check is not gated on the deploy action")
check("run-operation check_target_schema" in steps.get("Check target schema", {}).get("run", ""), "the target schema step must run check_target_schema")
check("DBT_ENV_SECRET_SNOWFLAKE_TOKEN" in wf_text, "OIDC token must be handed to dbt as DBT_ENV_SECRET_SNOWFLAKE_TOKEN")
check("echo $SNOWFLAKE_TOKEN" not in wf_text and 'echo "$SNOWFLAKE_TOKEN"' not in wf_text, "workflow must never print the OIDC token")
for name in ("Build and test", "Verify expected results"):
    check("deploy" in steps.get(name, {}).get("if", ""), f"{name} step is not gated on the deploy action")
check("cleanup" in steps.get("Cleanup", {}).get("if", ""), "cleanup step is not gated on the cleanup action")
for name, step in steps.items():
    if "cleanup_demo_objects" in step.get("run", ""):
        check(name == "Cleanup", f"cleanup macro called outside the Cleanup step ({name})")
check("--exclude tag:verify" in wf_text and "--select tag:verify" in wf_text, "verification must run as its own step")

# Actions are pinned to a full commit SHA in every workflow of the repository.
for path in (WORKFLOW, CI_WORKFLOW):
    for uses in re.findall(r"^\s*-?\s*uses:\s*(\S+)", path.read_text(), re.M):
        check(re.fullmatch(r".+@[0-9a-f]{40}", uses) is not None, f"{path.name}: action not pinned to a SHA: {uses}")
ci = load_yaml(CI_WORKFLOW) or {}
check(ci.get("permissions") == {"contents": "read"}, "ci.yml must have read-only permissions")
check("dbt-use-case-checks" in (ci.get("jobs") or {}), "ci.yml has no dbt-use-case-checks job")
check("pull_request_target" not in CI_WORKFLOW.read_text(), "ci.yml must not use pull_request_target")

# No credentials committed, and nothing account-specific hardcoded.
secret_patterns = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"SNOWFLAKE_PASSWORD",
    r"SNOWFLAKE_PRIVATE_KEY",
    r"\bpassword\s*[:=]\s*\S+",
    r"\b[a-z0-9-]+\.snowflakecomputing\.com\b",
    r"app\.snowflake\.com/[a-z0-9-]+/",
]
for path in [WORKFLOW, *EXAMPLE.rglob("*")]:
    if path.is_file() and path.suffix in {".sql", ".yml", ".yaml", ".md", ".toml", ".py", ".txt", ".csv"} and path.name != "validate.py":
        for pattern in secret_patterns:
            if re.search(pattern, path.read_text(), re.I):
                errors.append(f"{path.relative_to(ROOT)}: matches credential/account pattern {pattern}")
for path in EXAMPLE.rglob("*"):
    check(path.suffix not in {".pem", ".p8", ".key"} and path.name not in {"config.toml", ".env"}, f"credential-like file: {path}")

if errors:
    print("\n".join(f"FAIL: {e}" for e in errors))
    sys.exit(1)
print("dbt static checks passed")
print("NOT validated here (needs Snowflake): dbt seed, dbt build, dbt test and the verification test")
