"""Static checks for examples/databricks-cd. Runs in CI without Databricks access.

This is NOT `databricks bundle validate`: that command authenticates to a workspace, so it only
runs in the deploy workflow. These checks cover the bundle's structure, the workflow's security
and gating properties, and committed credentials.
"""

import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "examples" / "databricks-cd"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-databricks.yml"
errors: list[str] = []


def check(ok: bool, message: str) -> None:
    if not ok:
        errors.append(message)


# Bundle structure.
bundle = yaml.safe_load((EXAMPLE / "databricks.yml").read_text())
check(set(bundle.get("targets", {})) == {"demo"}, "bundle must define exactly one target: demo")
check(bundle["targets"]["demo"].get("default") is True, "demo target is not the default")
check(
    "mode" not in bundle["targets"]["demo"],
    "demo target must not set a mode (names must be deterministic)",
)
check("host" not in str(bundle.get("workspace", {})), "workspace host must not be committed")
check(
    "host" not in bundle["targets"]["demo"].get("workspace", {}),
    "workspace host must not be committed",
)
check(
    "databricks_cli_version" in bundle.get("bundle", {}), "bundle.databricks_cli_version is not set"
)
jobs = bundle.get("resources", {}).get("jobs", {})
check(
    len(jobs) == 1 and set(bundle["resources"]) == {"jobs"},
    "bundle must define exactly one job and nothing else",
)
for key, job in jobs.items():
    check(
        not re.search(r"\$\{|prod", job.get("name", ""), re.I),
        f"{key}: job name must be fixed and not prod",
    )
    check("environments" in job, f"{key}: serverless environments missing")
    check(job.get("timeout_seconds", 0) > 0, f"{key}: no job timeout")
    for task in job.get("tasks", []):
        for banned in ("new_cluster", "existing_cluster_id", "job_cluster_key"):
            check(
                banned not in task,
                f"{key}/{task.get('task_key')}: uses a cluster ({banned}); use serverless",
            )
        check("environment_key" in task, f"{key}/{task.get('task_key')}: no environment_key")
        python_file = task.get("spark_python_task", {}).get("python_file", "")
        check((EXAMPLE / python_file).is_file(), f"{key}: python_file {python_file!r} not found")

# Workflow policy.
wf_text = WORKFLOW.read_text()
wf = yaml.safe_load(wf_text)
triggers = wf.get(True, wf.get("on"))  # PyYAML reads the key `on` as boolean True
check(set(triggers) == {"workflow_dispatch"}, "workflow must trigger only on workflow_dispatch")
check(
    wf["permissions"] == {"contents": "read", "id-token": "write"},
    "unexpected workflow permissions",
)
check(
    "concurrency" in wf and wf["concurrency"].get("cancel-in-progress") is False,
    "concurrency group missing",
)
job = wf["jobs"]["run"]
check("timeout-minutes" in job, "job has no timeout")
check("refs/heads/main" in job.get("if", ""), "job is not restricted to main")
environment = str(job.get("environment"))
check(
    "databricks-demo-cleanup" in environment and "databricks-demo'" in environment,
    "deploy and cleanup must use separate environments",
)
check(
    job["env"].get("DATABRICKS_AUTH_TYPE") == "github-oidc",
    "DATABRICKS_AUTH_TYPE must be github-oidc",
)
check(
    "vars.DATABRICKS_HOST" in wf_text and "vars.DATABRICKS_CLIENT_ID" in wf_text,
    "host and client id must come from Environment variables",
)
check(
    "vars.DATABRICKS_TOKEN_AUDIENCE" in wf_text,
    "token audience must come from an Environment variable",
)
check(
    "Check cleanup scope" in wf_text and "get-status" in wf_text,
    "cleanup must check the bundle root_path before destroy",
)
check("secrets." not in wf_text, "workflow must not use secrets (OIDC needs none)")
check(
    re.search(r"version:\s*\"\d+\.\d+\.\d+\"", wf_text) is not None,
    "Databricks CLI version not pinned",
)
steps = {step.get("name"): step for step in job["steps"]}
for step in job["steps"]:
    uses = step.get("uses")
    if uses:
        check(
            re.fullmatch(r".+@[0-9a-f]{40}", uses) is not None,
            f"action not pinned to a SHA: {uses}",
        )
for name in ("Deploy", "Verify deployed resources", "Run job and verify results"):
    check(
        "deploy" in steps.get(name, {}).get("if", ""),
        f"{name} step is not gated on the deploy action",
    )
check(
    "cleanup" in steps.get("Cleanup", {}).get("if", ""),
    "cleanup step is not gated on the cleanup action",
)
for name, step in steps.items():
    if "bundle destroy" in step.get("run", ""):
        check(name == "Cleanup", f"bundle destroy found outside the Cleanup step ({name})")
    if name != "Cleanup":
        check("bundle destroy" not in step.get("run", ""), f"{name}: must not destroy resources")

# No credentials committed, and nothing workspace-specific hardcoded.
secret_patterns = [
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    r"\bdapi[0-9a-f]{32}\b",
    r"DATABRICKS_TOKEN\b",
    r"DATABRICKS_CLIENT_SECRET",
    r"\bclient_secret\s*[:=]\s*\S+",
    r"\bpassword\s*[:=]\s*\S+",
    r"\b[a-z0-9-]+\.cloud\.databricks\.com\b",
    r"\badb-\d+\.\d+\.azuredatabricks\.net\b",
]
for path in [WORKFLOW, *EXAMPLE.rglob("*")]:
    if (
        path.is_file()
        and path.suffix in {".yml", ".yaml", ".md", ".toml", ".py"}
        and path.name != "validate.py"
    ):
        for pattern in secret_patterns:
            if re.search(pattern, path.read_text(), re.I):
                errors.append(
                    f"{path.relative_to(ROOT)}: matches credential/workspace pattern {pattern}"
                )
for path in EXAMPLE.rglob("*"):
    check(
        path.suffix not in {".pem", ".p8", ".key"} and path.name != ".databrickscfg",
        f"credential-like file: {path}",
    )

if errors:
    print("\n".join(f"FAIL: {e}" for e in errors))
    sys.exit(1)
print("databricks-cd static checks passed (databricks bundle validate NOT run: needs a workspace)")
