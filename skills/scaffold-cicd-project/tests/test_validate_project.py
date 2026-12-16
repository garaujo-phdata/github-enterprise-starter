"""Run the full validation on generated projects, including each project's own lint, tests and checks."""

import json

import pytest
import scaffold_lib
import validate_project
from conftest import require

PLATFORMS = ["snowflake", "databricks", "dbt", "generic"]


def tools_for(platform: str) -> tuple[str, ...]:
    base = ("actionlint", "yaml")
    return {
        "databricks": (*base, "ruff", "pytest"),
        "snowflake": (*base, "sqlglot", "ruff"),
        "dbt": (*base, "sqlglot", "dbt", "ruff"),
        "generic": ("actionlint", "ruff", "pytest"),
    }[platform]


@pytest.mark.parametrize("platform", PLATFORMS)
def test_generated_project_passes_its_own_full_suite(render, platform):
    require(*tools_for(platform))
    out = render(platform)
    result = validate_project.validate(out, platform)
    failing = [c for c in result["checks"] if c["status"] != "passed"]
    assert result["overall"] == "passed", failing
    names = {c["name"] for c in result["checks"]}
    assert {"structure", "no-credentials", "actionlint"} <= names
    # Validation must not leave caches or other files behind that would change the validated tree.
    assert scaffold_lib.tree_hash(out) == result["tree_hash"]


def test_report_is_written_by_cli(render, monkeypatch, capsys):
    require("actionlint", "yaml", "ruff", "pytest")
    out = render("databricks")
    monkeypatch.setattr("sys.argv", ["validate_project.py", "--dir", str(out), "--platform", "databricks"])
    assert validate_project.main() == 0
    assert json.loads((out / scaffold_lib.REPORT_NAME).read_text())["overall"] == "passed"
    assert "OVERALL: passed" in capsys.readouterr().out


def test_cluster_in_bundle_is_caught(render):
    require("yaml")
    out = render("databricks")
    bundle = out / "databricks/databricks.yml"
    bundle.write_text(
        bundle.read_text().replace(
            "environment_key: default\n          spark",
            "environment_key: default\n          new_cluster: {}\n          spark",
            1,
        )
    )
    result = validate_project.validate(out, "databricks")
    assert result["overall"] == "failed"
    assert any(c["name"] == "databricks/ci/validate.py" and c["status"] == "failed" for c in result["checks"])


def test_destructive_sql_in_deploy_is_caught(render):
    require("yaml", "sqlglot")
    out = render("snowflake")
    deploy = out / "snowflake/deploy.sql"
    deploy.write_text(deploy.read_text() + "\nDROP TABLE x.y.z;\n")
    assert validate_project.validate(out, "snowflake")["overall"] == "failed"


INVALID_SQL = "CREATE TABEL x (a int);"


def test_invalid_snowflake_sql_is_rejected_not_treated_as_a_command(render):
    """C1: sqlglot parses `CREATE TABEL` as a generic Command; that must fail, not pass."""
    require("yaml", "sqlglot")
    out = render("snowflake")
    assert validate_project.validate(out, "snowflake")["overall"] == "passed"
    for name in ("deploy.sql", "verify.sql", "cleanup.sql"):
        original = (out / "snowflake" / name).read_text()
        (out / "snowflake" / name).write_text(original + "\n" + INVALID_SQL + "\n")
        result = validate_project.validate(out, "snowflake")
        assert result["overall"] == "failed", name
        check = next(c for c in result["checks"] if c["name"] == "snowflake/ci/validate.py")
        assert "unsupported or invalid SQL" in check["detail"], name
        (out / "snowflake" / name).write_text(original)


def test_valid_snowflake_sql_still_passes_with_scripting_blocks(render):
    require("yaml", "sqlglot")
    out = render("snowflake")
    assert "EXECUTE IMMEDIATE $$" in (out / "snowflake/deploy.sql").read_text()
    result = validate_project.validate(out, "snowflake")
    assert result["overall"] == "passed"
    assert any("Scripting" in item for item in result["not_validated"])


def test_scripting_limit_is_documented_in_the_snowflake_readme(render):
    readme = (render("snowflake") / "snowflake/README.md").read_text()
    assert "server-side testing" in readme


def mutate(out, rel, old, new):
    path = out / rel
    text = path.read_text()
    assert old in text, (rel, old)
    path.write_text(text.replace(old, new))


def failing_validator(out):
    result = validate_project.validate(out, "dbt")
    check = next(c for c in result["checks"] if c["name"] == "dbt/ci/validate.py")
    return result["overall"], check


def test_dbt_report_separates_what_was_not_validated(render):
    require("yaml", "sqlglot", "dbt")
    out = render("dbt")
    result = validate_project.validate(out, "dbt")
    assert result["overall"] == "passed"
    assert any("dbt build" in item for item in result["not_validated"])
    assert not any("snowflake" in c["name"].lower() and c["status"] == "passed" for c in result["checks"])


@pytest.mark.parametrize(
    ("rel", "old", "new", "message"),
    [
        ("dbt/models/marts/sales_by_unit.sql", "select", "selec", "does not parse"),
        (
            "dbt/models/marts/sales_by_unit.sql",
            "select",
            "CREATE TABEL x (a int); select",
            "unsupported or invalid SQL",
        ),
        ("dbt/seeds/raw_sales.csv", "Retail,100,12000.00", "Retail,101,12000.00", "differ from the seed totals"),
        ("dbt/requirements.txt", "dbt-core==", "dbt-core>=", "pin"),
        ("dbt/requirements.txt", "dbt-core==1.12.8", "dbt-core==1.9.0", "outside require-dbt-version"),
        (
            "dbt/profiles.yml",
            "workload_identity\n",
            "workload_identity\n      password: x\n",
            "must not define password",
        ),
        ("dbt/profiles.yml", "{{ env_var('SNOWFLAKE_ROLE', 'unset') }}", "SYSADMIN", "role must come from env_var"),
        ("dbt/dbt_project.yml", "profile: phdata_dbt_demo", "profile: other", "profile is not defined"),
        ("dbt/macros/cleanup.sql", "phdata-demo:dbt-cd", "nothing", "ownership marker"),
        (
            ".github/workflows/deploy-dbt.yml",
            "  workflow_dispatch:",
            "  push:\n  workflow_dispatch:",
            "only on workflow_dispatch",
        ),
        (
            ".github/workflows/deploy-dbt.yml",
            "if: github.ref == 'refs/heads/main'",
            "if: true",
            "not restricted to main",
        ),
        (
            ".github/workflows/deploy-dbt.yml",
            "run: dbt build --exclude tag:verify",
            "run: echo ${{ inputs.action }}",
            "expression injected",
        ),
        (
            ".github/workflows/deploy-dbt.yml",
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "actions/checkout@v4",
            "not pinned",
        ),
        (
            ".github/workflows/deploy-dbt.yml",
            "  contents: read\n  id-token: write\n",
            "  contents: read\n  id-token: write\n  packages: write\n",
            "permissions",
        ),
        (".github/workflows/ci.yml", "contents: read", "contents: write", "read-only"),
        ("dbt/profiles.yml", "DBT_ENV_SECRET_SNOWFLAKE_TOKEN", "SNOWFLAKE_TOKEN", "DBT_ENV_SECRET_"),
        ("dbt/profiles.yml", "threads: 1", "threads: 4", "threads must be 1"),
        (
            ".github/workflows/deploy-dbt.yml",
            "dbt run-operation check_target_schema",
            "echo skipped",
            "must run check_target_schema",
        ),
        ("dbt/macros/cleanup.sql", "fullmatch", "match", "foreign objects"),
    ],
)
def test_dbt_negative_cases_are_caught(render, rel, old, new, message):
    require("yaml", "sqlglot")
    out = render("dbt")
    mutate(out, rel, old, new)
    overall, check = failing_validator(out) if rel != "x" else (None, None)
    assert overall == "failed"
    assert message in check["detail"], check["detail"]


def test_dbt_parse_failure_is_reported(render):
    require("yaml", "sqlglot", "dbt")
    out = render("dbt")
    mutate(out, "dbt/models/marts/sales_by_unit.sql", "ref('stg_sales')", "ref('missing_model')")
    result = validate_project.validate(out, "dbt")
    assert any(c["name"] == "dbt parse (offline)" and c["status"] == "failed" for c in result["checks"])


# Built at runtime so this file itself contains no secret-shaped literal (push protection, scanners).
FAKE_SECRETS = [
    "-----BEGIN RSA " + "PRIVATE KEY-----",
    "token = " + "dapi" + "0123456789abcdef" * 2,
    "password = " + "hunter2" * 2,
    "host: acme-prod." + "cloud.databricks.com",
    "gh" + "p_" + "a" * 36,
]


@pytest.mark.parametrize("secret", FAKE_SECRETS)
def test_committed_credentials_are_caught(render, secret):
    out = render("generic")
    (out / "notes.txt").write_text(secret + "\n")
    result = validate_project.validate(out, "generic")
    assert any(c["name"] == "no-credentials" and c["status"] == "failed" for c in result["checks"])
    assert result["overall"] == "failed"


def test_credential_files_are_caught(render):
    out = render("generic")
    (out / ".env").write_text("A=1\n")
    result = validate_project.validate(out, "generic")
    assert result["overall"] == "failed"


def test_missing_tools_make_the_result_incomplete_not_passed(render, monkeypatch):
    out = render("generic")
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    monkeypatch.setattr(validate_project, "module_available", lambda name: False)
    result = validate_project.validate(out, "generic")
    assert result["overall"] == "incomplete"
    assert any(c["status"] == "not_run" for c in result["checks"])


def test_unresolved_placeholder_is_caught(render):
    out = render("generic")
    (out / "README.md").write_text("# {{slug}}\n")
    assert validate_project.validate(out, "generic")["overall"] == "failed"
