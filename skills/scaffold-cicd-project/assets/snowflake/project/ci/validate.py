"""Static checks for use_cases/snowflake. Runs in CI without Snowflake access.

Not a proof that the SQL is correct: a generic parser cannot judge Snowflake semantics.
It catches syntax slips, and checks the workflow's security and gating properties.

Snowflake Scripting blocks (EXECUTE IMMEDIATE $$ ... $$) are removed before parsing because a generic
parser cannot read them. They are NOT checked here: only running them in Snowflake tests them.
One narrow textual check does cover them: the exception codes they declare (see EXCEPTION_CODES below).
"""

import re
import sys
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "use_cases" / "snowflake"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-snowflake.yml"
errors: list[str] = []

# Top-level statements this template may contain. Anything else, including sqlglot's generic Command
# node and stray expressions such as `THIS IS NOT SQL` (parsed as a NOT expression), is rejected.
ALLOWED_STATEMENTS = (exp.Create, exp.Merge, exp.Drop, exp.Select, exp.SetOperation, exp.Insert, exp.Update, exp.Alter)


# Exception codes declared in Scripting blocks, `EXCEPTION (-20xxx, '...')`. The Snowflake docs give -20000..-20999,
# but a live run (TASK-008 CP-E) rejected -20000 ("Invalid error code '-20,000'") while -20001 and -20010 were accepted.
# So codes must be -20001..-20999 and unique within one script. This is a text check on the raw file, not a
# substitute for running the block in Snowflake.
EXCEPTION_CODES = re.compile(r"\bEXCEPTION\s*\(\s*(-?\d+)\s*,", re.IGNORECASE)


def check(ok: bool, message: str) -> None:
    if not ok:
        errors.append(message)


# SQL files exist, parse, and contain no destructive broad statements in deploy/verify.
for name in ("deploy.sql", "verify.sql", "cleanup.sql"):
    path = EXAMPLE / name
    check(path.exists(), f"{name} is missing")
    if not path.exists():
        continue
    text = path.read_text()
    codes = [int(c) for c in EXCEPTION_CODES.findall(text)]
    for code in codes:
        check(-20999 <= code <= -20001, f"{name}: exception code {code} outside -20999..-20001 (-20000 was rejected by Snowflake)")
    check(len(codes) == len(set(codes)), f"{name}: duplicate exception codes {codes}")
    # Fill template variables, and drop scripting blocks (Snowflake-specific, not parseable generically).
    text = re.sub(r"<%\s*db\s*%>", "DEMO_DB", text)
    text = re.sub(r"<%\s*schema\s*%>", "DEMO_SCHEMA", text)
    text = re.sub(r"EXECUTE IMMEDIATE \$\$.*?\$\$;", "", text, flags=re.S)
    try:
        statements = [s for s in sqlglot.parse(text, read="snowflake") if s is not None]
    except sqlglot.errors.SqlglotError as exc:
        statements = []
        errors.append(f"{name}: SQL does not parse: {exc}")
    for statement in statements:
        # For syntax it cannot parse (for example the typo CREATE TABEL) sqlglot falls back to a generic
        # Command node instead of raising, and a line of prose parses as an expression. Neither is a
        # known statement, so an allow-list (not a deny-list of Command) decides what is valid.
        check(
            isinstance(statement, ALLOWED_STATEMENTS),
            f"{name}: unsupported or invalid SQL ({type(statement).__name__}): {statement.sql()[:60]}",
        )
    check("<%" not in text, f"{name}: unresolved template variable")
    code = re.sub(r"'[^']*'", "''", re.sub(r"--.*", "", text))
    check(not re.search(r"\b(USE|GRANT|CREATE\s+(OR\s+REPLACE\s+)?(DATABASE|SCHEMA|ROLE|USER))\b", code, re.I),
          f"{name}: contains context or privileged statements")
    if name != "cleanup.sql":
        check(not re.search(r"\bDROP\b|\bTRUNCATE\b|\bDELETE\b", code, re.I), f"{name}: destructive statement")
    else:
        check(not re.search(r"\bDROP\s+(DATABASE|SCHEMA)\b", code, re.I), "cleanup.sql drops a database or schema")

# Workflow policy.
wf_text = WORKFLOW.read_text()
wf = yaml.safe_load(wf_text)
triggers = wf.get(True, wf.get("on"))  # PyYAML reads the key `on` as boolean True
check(set(triggers) == {"workflow_dispatch"}, "workflow must trigger only on workflow_dispatch")
check(wf["permissions"] == {"contents": "read", "id-token": "write"}, "unexpected workflow permissions")
check("concurrency" in wf and wf["concurrency"].get("cancel-in-progress") is False, "concurrency group missing")
job = wf["jobs"]["run"]
check("timeout-minutes" in job, "job has no timeout")
check("refs/heads/main" in job.get("if", ""), "job is not restricted to main")
check("snowflake-demo-cleanup" in str(job.get("environment")) and "snowflake-demo'" in str(job.get("environment")),
      "deploy and cleanup must use separate environments")
for step in job["steps"]:
    uses = step.get("uses")
    if uses:
        check(re.fullmatch(r".+@[0-9a-f]{40}", uses) is not None, f"action not pinned to a SHA: {uses}")
    if step.get("name") == "Cleanup":
        check("cleanup" in step.get("if", ""), "cleanup step is not gated on the cleanup action")
    if step.get("name") in ("Deploy", "Verify"):
        check("deploy" in step.get("if", ""), f"{step['name']} step is not gated on the deploy action")
check("use-oidc: true" in wf_text, "OIDC is not enabled")
check(re.search(r"cli-version:\s*\"\d+\.\d+\.\d+\"", wf_text) is not None, "Snowflake CLI version not pinned")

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
    if path.is_file() and path.suffix in {".sql", ".yml", ".yaml", ".md", ".toml", ".py"} and path.name != "validate.py":
        for pattern in secret_patterns:
            if re.search(pattern, path.read_text(), re.I):
                errors.append(f"{path.relative_to(ROOT)}: matches credential/account pattern {pattern}")
for path in EXAMPLE.rglob("*"):
    check(path.suffix not in {".pem", ".p8", ".key"} and path.name != "config.toml", f"credential-like file: {path}")

if errors:
    print("\n".join(f"FAIL: {e}" for e in errors))
    sys.exit(1)
print("snowflake-cd static checks passed")
print("NOT checked here: Snowflake Scripting blocks (EXECUTE IMMEDIATE $$ ... $$) beyond their exception codes; they need server-side testing")
