"""TASK-006 regression tests: SQL validation, tree-hash integrity, missing tools, G2 safeguards, maturity."""

import hashlib
import json
import re
import subprocess
import sys

import publish_repo
import pytest
import render as render_mod
import scaffold_lib
import validate_project
from conftest import require
from test_publish import args, creates, token_for

BAD_SQL = ["CREATE TABEL x (a int);", "SELEC 1;", "MERG INTO t USING s ON t.a = s.a WHEN MATCHED THEN DELETE;",
           "SELECT a FROM t ORDER BY BUY a;", "THIS IS NOT SQL"]  # fmt: skip


def run_validator(project, rel):
    proc = subprocess.run([sys.executable, rel], cwd=project, capture_output=True, text=True)
    return proc.returncode, proc.stdout + proc.stderr


# --- 1. SQL validation (C1) -------------------------------------------------------------------------


@pytest.mark.parametrize("bad", BAD_SQL)
@pytest.mark.parametrize("name", ["deploy.sql", "verify.sql", "cleanup.sql"])
def test_snowflake_validator_rejects_malformed_statements(render, name, bad):
    require("yaml", "sqlglot")
    out = render("snowflake")
    assert run_validator(out, "snowflake/ci/validate.py")[0] == 0
    path = out / "snowflake" / name
    path.write_text(path.read_text() + f"\n{bad}\n")
    code, output = run_validator(out, "snowflake/ci/validate.py")
    assert code == 1 and ("unsupported or invalid SQL" in output or "does not parse" in output), output


def test_unsupported_ast_nodes_are_not_valid_sql(render):
    """`THIS IS NOT SQL` parses as a NOT expression and `CREATE TABEL` as a Command: neither may pass."""
    require("yaml", "sqlglot")
    out = render("snowflake")
    for bad, node in (("THIS IS NOT SQL", "Not"), ("CREATE TABEL x (a int);", "Command")):
        path = out / "snowflake/verify.sql"
        original = path.read_text()
        path.write_text(original + f"\n{bad}\n")
        code, output = run_validator(out, "snowflake/ci/validate.py")
        assert code == 1 and f"({node})" in output, output
        path.write_text(original)


@pytest.mark.parametrize("name", ["deploy.sql", "verify.sql", "cleanup.sql"])
@pytest.mark.parametrize("code", [-20000, -19999, -21000, 20001])
def test_snowflake_validator_rejects_bad_exception_codes(render, name, code):
    """TASK-008 CP-E: Snowflake rejected `EXCEPTION (-20000, ...)` live although the docs allow it, and the
    sqlglot-based check cannot see inside Scripting blocks. The textual code check must catch it."""
    require("yaml", "sqlglot")
    out = render("snowflake")
    path = out / "snowflake" / name
    text = path.read_text()
    first = re.search(r"EXCEPTION \((-?\d+),", text).group(0)
    path.write_text(text.replace(first, f"EXCEPTION ({code},", 1))
    status, output = run_validator(out, "snowflake/ci/validate.py")
    assert status == 1 and f"exception code {code}" in output, output


def test_snowflake_validator_rejects_duplicate_exception_codes(render):
    require("yaml", "sqlglot")
    out = render("snowflake")
    path = out / "snowflake/verify.sql"
    path.write_text(path.read_text().replace("EXCEPTION (-20002,", "EXCEPTION (-20001,", 1))
    status, output = run_validator(out, "snowflake/ci/validate.py")
    assert status == 1 and "duplicate exception codes" in output, output


def test_generated_snowflake_scripts_use_accepted_exception_codes(render):
    """The shipped scripts declare only codes that a live Snowflake run accepted (-20001, -20002, -20003, -20010)."""
    out = render("snowflake")
    codes = {
        name: [int(c) for c in re.findall(r"EXCEPTION \((-?\d+),", (out / "snowflake" / name).read_text())]
        for name in ("deploy.sql", "verify.sql", "cleanup.sql")
    }
    assert codes == {"deploy.sql": [-20001], "verify.sql": [-20001, -20002, -20003], "cleanup.sql": [-20010]}


def test_valid_template_sql_is_still_accepted(render):
    require("yaml", "sqlglot")
    code, output = run_validator(render("snowflake"), "snowflake/ci/validate.py")
    assert code == 0, output
    assert "Snowflake Scripting" in output and "server-side" in output  # the limitation is stated on success


@pytest.mark.parametrize(
    ("name", "extra"),
    [
        ("deploy.sql", "DROP TABLE x.y.z;"),
        ("deploy.sql", "USE ROLE ACCOUNTADMIN;"),
        ("verify.sql", "GRANT ALL ON DATABASE d TO ROLE r;"),
        ("cleanup.sql", "DROP SCHEMA demo_schema;"),
    ],
)
def test_existing_security_checks_are_not_weakened(render, name, extra):
    require("yaml", "sqlglot")
    out = render("snowflake")
    path = out / "snowflake" / name
    path.write_text(path.read_text() + f"\n{extra}\n")
    assert run_validator(out, "snowflake/ci/validate.py")[0] == 1


@pytest.mark.parametrize("bad", BAD_SQL)
def test_dbt_validator_rejects_malformed_statements(render, bad):
    require("yaml", "sqlglot")
    out = render("dbt")
    for rel in ("dbt/models/staging/stg_sales.sql", "dbt/tests/assert_sales_unique_per_period_and_unit.sql"):
        path = out / rel
        original = path.read_text()
        path.write_text(original + f"\n;\n{bad}\n")
        code, output = run_validator(out, "dbt/ci/validate.py")
        assert code == 1 and ("unsupported or invalid SQL" in output or "does not parse" in output), (rel, output)
        path.write_text(original)


def test_dbt_models_must_be_queries(render):
    require("yaml", "sqlglot")
    out = render("dbt")
    (out / "dbt/models/staging/stg_sales.sql").write_text("create table x as select 1\n")
    code, output = run_validator(out, "dbt/ci/validate.py")
    assert code == 1 and "unsupported or invalid SQL (Create)" in output


# --- 3. Tree hash and report integrity ---------------------------------------------------------------


def reference_hash(root):
    """An independent implementation of the documented algorithm `sha256-tree-v1`."""
    entries = []
    for path in root.rglob("*"):
        rel = path.relative_to(root).as_posix()
        skip = {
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
        if (
            path.is_file()
            and not (set(rel.split("/")) & skip)
            and path.name not in {scaffold_lib.REPORT_NAME, ".user.yml"}
        ):
            if not rel.endswith(".pyc") and ".egg-info" not in rel:
                entries.append((rel.encode(), path.read_bytes()))
    digest = hashlib.sha256()
    for rel, data in sorted(entries):
        digest.update(rel + b"\0" + data + b"\0")
    return digest.hexdigest()


@pytest.mark.parametrize("platform", ["generic", "snowflake", "databricks", "dbt"])
def test_tree_hash_matches_the_documented_algorithm_and_is_reproducible(tmp_path, platform):
    first, second = tmp_path / "one", tmp_path / "a-different-name"
    render_mod.write(render_mod.build(platform, "same-slug"), first)
    render_mod.write(render_mod.build(platform, "same-slug"), second)
    assert scaffold_lib.tree_hash(first) == scaffold_lib.tree_hash(second) == reference_hash(first)
    assert scaffold_lib.HASH_ALGORITHM == "sha256-tree-v1"


def test_tree_hash_ignores_the_report_and_caches_but_not_content(render):
    out = render("generic")
    base = scaffold_lib.tree_hash(out)
    (out / scaffold_lib.REPORT_NAME).write_text("{}")
    (out / "__pycache__").mkdir()
    (out / "__pycache__/x.pyc").write_bytes(b"1")
    (out / "dbt_packages").mkdir()
    (out / "dbt_packages/p.sql").write_text("select 1")
    assert scaffold_lib.tree_hash(out) == base
    readme = out / "README.md"
    readme.write_bytes(readme.read_bytes().replace(b"\n", b"\r\n"))  # a line-ending change is a change
    assert scaffold_lib.tree_hash(out) != base


def test_report_names_the_exact_tree_tested(render):
    require("yaml", "sqlglot")
    out = render("snowflake")
    result = validate_project.validate(out, "snowflake")
    assert result["tree_hash_algorithm"] == "sha256-tree-v1"
    assert result["tree_hash"] == scaffold_lib.tree_hash(out)
    assert set(result["files"]) == {p.as_posix() for p in scaffold_lib.list_files(out)}
    assert result["files"]["README.md"] == hashlib.sha256((out / "README.md").read_bytes()).hexdigest()


def test_symlinks_fail_validation(render, tmp_path):
    out = render("generic")
    (tmp_path / "secret.txt").write_text("outside")
    (out / "link.txt").symlink_to(tmp_path / "secret.txt")
    result = validate_project.validate(out, "generic")
    assert any(c["name"] == "structure" and "symlinks" in c["detail"] for c in result["checks"])
    assert result["overall"] == "failed"


def test_a_hung_tool_is_a_failure_not_a_crash(monkeypatch, tmp_path):
    def hang(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="x", timeout=300)

    monkeypatch.setattr(subprocess, "run", hang)
    ok, detail = validate_project.run(["tool"], tmp_path)
    assert ok is False and "timed out" in detail


# --- 7. Stale reports and G2 -------------------------------------------------------------------------


def real_report(out, platform):
    result = validate_project.validate(out, platform)
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps(result))
    return result


def test_modifying_any_validated_file_blocks_publication_until_revalidated(render, fake_gh):
    require("actionlint", "ruff", "pytest")
    out = render("generic")
    assert real_report(out, "generic")["overall"] == "passed"
    assert publish_repo.plan(args(out)) == 0
    token = token_for(out)
    (out / "README.md").write_text((out / "README.md").read_text() + "\nedited after validation\n")
    for call in (publish_repo.plan, publish_repo.execute):
        with pytest.raises(publish_repo.PublishError, match=r"changed after validation \(README.md\)"):
            call(args(out, token=token))
    assert creates(fake_gh) == []
    assert real_report(out, "generic")["overall"] == "passed"  # revalidation unlocks it again
    assert publish_repo.plan(args(out)) == 0


def test_added_or_removed_files_are_stale_too(render, fake_gh):
    out = render("generic")
    report = json.loads(json.dumps({"overall": "passed", "platform": "generic", "kit_version": "0"}))
    report.update(
        tree_hash_algorithm=scaffold_lib.HASH_ALGORITHM,
        tree_hash=scaffold_lib.tree_hash(out),
        files=scaffold_lib.file_hashes(out),
    )
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps(report))
    (out / "extra.txt").write_text("new")
    with pytest.raises(publish_repo.PublishError, match=r"extra\.txt"):
        publish_repo.plan(args(out))
    (out / "extra.txt").unlink()
    (out / "README.md").unlink()
    with pytest.raises(publish_repo.PublishError, match=r"README\.md"):
        publish_repo.plan(args(out))


def test_unknown_hash_algorithm_is_refused(render, fake_gh):
    out = render("generic")
    report = {"overall": "passed", "platform": "generic", "kit_version": "0", "tree_hash": scaffold_lib.tree_hash(out)}
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps({**report, "tree_hash_algorithm": "md5"}))
    with pytest.raises(publish_repo.PublishError, match="unknown hash algorithm"):
        publish_repo.plan(args(out))
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps(report))  # a report from before the algorithm was named
    with pytest.raises(publish_repo.PublishError, match="unknown hash algorithm"):
        publish_repo.plan(args(out))


def test_change_during_publication_is_caught_before_the_commit(render, fake_gh, monkeypatch):
    out = render("generic")
    report = {
        "overall": "passed",
        "platform": "generic",
        "kit_version": "0",
        "tree_hash_algorithm": scaffold_lib.HASH_ALGORITHM,
    }
    report.update(tree_hash=scaffold_lib.tree_hash(out), files=scaffold_lib.file_hashes(out))
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps(report))
    token = token_for(out)
    real = publish_repo.git_identity_configured

    def change_then_pass():
        (out / "README.md").write_text("changed mid-publication\n")
        return real()

    monkeypatch.setattr(publish_repo, "git_identity_configured", change_then_pass)
    with pytest.raises(publish_repo.PublishError, match="changed while publishing"):
        publish_repo.execute(args(out, token=token))
    assert creates(fake_gh) == []


# --- 4. Missing tools ---------------------------------------------------------------------------------


@pytest.mark.parametrize("platform", ["generic", "snowflake", "databricks", "dbt"])
def test_missing_tools_are_reported_and_never_passed(render, monkeypatch, platform):
    out = render(platform)
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    monkeypatch.setattr(validate_project, "module_available", lambda name: False)
    result = validate_project.validate(out, platform)
    skipped = [c for c in result["checks"] if c["status"] == "not_run"]
    assert result["overall"] == "incomplete" and skipped
    assert all(c["detail"] for c in skipped)  # each names what is missing
    assert not any(
        c["status"] == "failed" for c in result["checks"] if c["name"] not in {"structure", "no-credentials"}
    )


def test_one_missing_tool_is_enough_to_stop_passing(render, monkeypatch):
    require("actionlint", "ruff", "pytest")
    out = render("generic")
    real = validate_project.tool
    monkeypatch.setattr(validate_project, "tool", lambda name: None if name == "ruff" else real(name))
    result = validate_project.validate(out, "generic")
    assert result["overall"] == "incomplete"
    assert [c["name"] for c in result["checks"] if c["status"] == "not_run"] == ["generic: ruff"]


def test_a_failure_outranks_a_skipped_check(render, monkeypatch):
    out = render("generic")
    (out / "README.md").write_text("# {{slug}}\n")
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    assert validate_project.validate(out, "generic")["overall"] == "failed"


def test_preflight_lists_missing_tools_and_changes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    monkeypatch.setattr(validate_project, "module_available", lambda name: False)
    monkeypatch.setattr("sys.argv", ["validate_project.py", "--platform", "dbt", "--preflight"])
    assert validate_project.main() == 1
    out = capsys.readouterr().out
    for name in ("actionlint", "ruff", "dbt", "sqlglot", "yaml"):
        assert f"MISSING] {name}" in out or f"MISSING ] {name}" in out or name in out
    assert out.count("MISSING") >= 5 and "pip install pyyaml" in out and "authorizes" in out


def test_validation_never_installs_anything():
    code = (scaffold_lib.SKILL_DIR / "scripts/validate_project.py").read_text()
    assert "pip" not in code.replace("pip install {", "").replace('f"pip install', "").replace(
        "PIP_NAME", ""
    )  # only printed hints
    assert '"install"' not in code and "ensurepip" not in code


def test_skill_requires_authorization_before_installing_tools():
    text = (scaffold_lib.SKILL_DIR / "SKILL.md").read_text()
    assert "--preflight" in text and "Install nothing yourself" in text and "explicitly authorizes" in text
    assert "restriction" in text


def test_incomplete_validation_blocks_g2_end_to_end(render, fake_gh, monkeypatch):
    out = render("generic")
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    monkeypatch.setattr(validate_project, "module_available", lambda name: False)
    result = validate_project.validate(out, "generic")
    (out / scaffold_lib.REPORT_NAME).write_text(json.dumps(result))
    assert result["overall"] == "incomplete"
    for call in (publish_repo.plan, publish_repo.execute):
        with pytest.raises(publish_repo.PublishError, match="'incomplete'"):
            call(args(out, token="x"))
    assert creates(fake_gh) == [] and not (out / ".git").exists()


# --- 2/5. Maturity labels and generated project quality ------------------------------------------------


@pytest.mark.parametrize("platform", ["generic", "snowflake", "databricks", "dbt"])
def test_report_maturity_labels_only_claim_what_ran(render, monkeypatch, platform):
    out = render(platform)
    monkeypatch.setattr(validate_project, "tool", lambda name: None)
    monkeypatch.setattr(validate_project, "module_available", lambda name: False)
    labels = validate_project.validate(out, platform)["maturity"]
    assert labels["generated_project_locally_validated"] is False  # checks were skipped
    assert labels["generated_project_github_ci_validated"] is False
    assert labels["deployment_tested"] is False


def test_passed_validation_sets_only_the_local_label(render):
    require("actionlint", "ruff", "pytest")
    out = render("generic")
    labels = validate_project.validate(out, "generic")["maturity"]
    assert labels == {
        "source_template_ci_validated": True,
        "generated_project_locally_validated": True,
        "generated_project_github_ci_validated": False,
        "deployment_tested": False,
    }


def test_next_steps_repeat_the_four_labels(render):
    text = (render("dbt") / "docs/NEXT-STEPS.md").read_text()
    for label in (
        "Source template CI-validated",
        "Generated project locally validated",
        "Generated project GitHub CI-validated",
        "Deployment tested",
    ):
        assert label in text


@pytest.mark.parametrize("platform", ["generic", "snowflake", "databricks", "dbt"])
def test_gitignore_and_gitattributes_cover_credentials_and_line_endings(render, platform):
    out = render(platform)
    ignore = (out / ".gitignore").read_text().splitlines()
    for pattern in (".env", "*.pem", "*.p8", "*.key", ".databrickscfg", ".snowflake/", "__pycache__/", ".venv/"):
        assert pattern in ignore, pattern
    assert "* text=auto eol=lf" in (out / ".gitattributes").read_text()


def test_dbt_build_output_is_ignored(render):
    ignore = (render("dbt") / "dbt/.gitignore").read_text().splitlines()
    assert {"target/", "dbt_packages/", "logs/", ".user.yml"} <= set(ignore)
