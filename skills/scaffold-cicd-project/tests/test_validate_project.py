"""Run the full validation on generated projects, including each project's own lint, tests and checks."""

import json

import pytest
import scaffold_lib
import validate_project
from conftest import require

PLATFORMS = ["snowflake", "databricks", "generic"]


def tools_for(platform: str) -> tuple[str, ...]:
    base = ("actionlint", "yaml")
    return {
        "databricks": (*base, "ruff", "pytest"),
        "snowflake": (*base, "sqlglot"),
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
