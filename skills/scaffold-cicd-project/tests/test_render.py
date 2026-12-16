import hashlib

import pytest
import render as render_mod
import scaffold_lib

PLATFORMS = ["snowflake", "databricks", "dbt", "generic"]


def digest(root):
    return {
        p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.mark.parametrize("platform", PLATFORMS)
def test_renders_expected_structure(render, platform):
    out = render(platform, owner_team="@acme/data")
    files = {p.as_posix() for p in scaffold_lib.list_files(out)}
    assert {
        "README.md",
        "docs/NEXT-STEPS.md",
        ".gitignore",
        ".github/workflows/ci.yml",
        ".github/pull_request_template.md",
        ".github/CODEOWNERS",
    } <= files
    if platform == "databricks":
        assert {"databricks/databricks.yml", ".github/workflows/deploy-databricks.yml"} <= files
    if platform == "snowflake":
        assert {"snowflake/deploy.sql", ".github/workflows/deploy-snowflake.yml"} <= files
    if platform == "dbt":
        assert {"dbt/dbt_project.yml", "dbt/profiles.yml", ".github/workflows/deploy-dbt.yml"} <= files
        assert "dbt-use-case-checks" in (out / ".github/workflows/ci.yml").read_text()
    if platform == "generic":
        assert "src/sample_pipeline/pipeline.py" in files
        assert not any("deploy" in f for f in files)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_no_stale_or_unresolved_references(render, platform):
    out = render(platform)
    for path in scaffold_lib.list_files(out):
        text = (out / path).read_text()
        assert "use_cases/" not in text, path
        # dbt models legitimately contain Jinja such as `{{ ref('x') }}`; only template placeholders are errors.
        assert not render_mod.PLACEHOLDER_RE.search(text), path


def test_project_specific_values_are_applied(render):
    out = render("databricks", slug="sales-etl")
    assert "name: sales-etl\n" in (out / "databricks/databricks.yml").read_text()
    workflow = (out / ".github/workflows/deploy-databricks.yml").read_text()
    assert "BUNDLE_NAME: sales-etl" in workflow
    assert "phdata-databricks-cd-demo" not in workflow
    assert "# sales-etl" in (out / "README.md").read_text()


@pytest.mark.parametrize("platform", PLATFORMS)
def test_rendering_is_deterministic(tmp_path, platform):
    first, second = tmp_path / "a", tmp_path / "b"
    render_mod.write(render_mod.build(platform, "same-slug"), first)
    render_mod.write(render_mod.build(platform, "same-slug"), second)
    assert digest(first) == digest(second)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_bundled_assets_are_not_modified(tmp_path, platform):
    before = digest(scaffold_lib.SKILL_DIR / "assets")
    render_mod.write(render_mod.build(platform, "demo-x"), tmp_path / "out")
    assert digest(scaffold_lib.SKILL_DIR / "assets") == before


@pytest.mark.parametrize("platform", ["snowflake", "databricks", "dbt", "generic"])
def test_maturity_labels_do_not_imply_untested_claims(render, platform):
    readme = render(platform, slug=f"p-{platform}").joinpath("README.md").read_text()
    assert "Source template CI-validated: yes" in readme
    assert "Generated project GitHub CI-validated: NO" in readme
    assert "Deployment tested: NO" in readme
    # The old labels claimed more than was tested for a generated project.
    assert "Locally validated: yes" not in readme
    assert "CI validated: yes" not in readme.replace("Source template CI-validated: yes", "")


def test_dbt_project_has_the_expected_pieces(render):
    out = render("dbt", slug="sales-dbt", owner_team="@acme/data")
    assert (out / "dbt/models/staging/stg_sales.sql").exists()
    assert (out / "dbt/models/marts/sales_by_unit.sql").exists()
    assert (out / "dbt/seeds/raw_sales.csv").exists()
    workflow = (out / ".github/workflows/deploy-dbt.yml").read_text()
    assert "working-directory: dbt\n" in workflow
    assert "use_cases" not in workflow
    ci = (out / ".github/workflows/ci.yml").read_text()
    assert "dbt-use-case-checks" in ci and "lint-and-test" not in ci


def test_codeowners_only_when_team_given(render):
    assert not (render("generic", slug="no-owner") / ".github/CODEOWNERS").exists()
    assert (
        "* @acme/data"
        in (render("generic", slug="with-owner", owner_team="@acme/data") / ".github/CODEOWNERS").read_text()
    )


def test_no_production_surface(render):
    out = render("databricks")
    assert "prod" not in (out / "databricks/databricks.yml").read_text().lower().replace("production target", "")
    for slug in ("my-prod-app", "prod"):
        with pytest.raises(render_mod.RenderError):
            render_mod.build("databricks", slug)


@pytest.mark.parametrize("slug", ["A", "ab", "-x-", "../escape", "has space", "x" * 50, "1abc"])
def test_bad_slugs_rejected(slug):
    with pytest.raises(render_mod.RenderError):
        render_mod.build("generic", slug)


def test_bad_inputs_rejected(tmp_path):
    with pytest.raises(render_mod.RenderError):
        render_mod.build("terraform", "demo-x")
    with pytest.raises(render_mod.RenderError):
        render_mod.build("generic", "demo-x", owner_team="not a team")


def test_refuses_non_empty_directory_and_skill_dir(tmp_path):
    files = render_mod.build("generic", "demo-x")
    target = tmp_path / "exists"
    target.mkdir()
    (target / "keep.txt").write_text("mine")
    with pytest.raises(render_mod.RenderError):
        render_mod.write(files, target)
    assert (target / "keep.txt").read_text() == "mine"
    with pytest.raises(render_mod.RenderError):
        render_mod.write(files, scaffold_lib.SKILL_DIR / "scratch")


def test_plan_mode_writes_nothing(tmp_path, capsys, monkeypatch):
    out = tmp_path / "planned"
    monkeypatch.setattr(
        "sys.argv", ["render.py", "--platform", "generic", "--slug", "demo-x", "--out", str(out), "--plan"]
    )
    assert render_mod.main() == 0
    assert not out.exists()
    assert '"written": false' in capsys.readouterr().out


def test_template_drift_fails_closed(monkeypatch):
    manifest = scaffold_lib.load_manifest()
    manifest["templates"]["databricks"]["rewrites"].append({"old": "text-that-is-not-there", "new": "x", "min": 1})
    monkeypatch.setattr(render_mod, "load_manifest", lambda: manifest)
    with pytest.raises(render_mod.RenderError, match="matched 0"):
        render_mod.build("databricks", "demo-x")


def test_starter_repo_link_is_configurable(tmp_path):
    plain = render_mod.build("generic", "demo-x")["README.md"].decode()
    assert "`github-enterprise-starter`" in plain
    assert "](http" not in plain.split("Generated by")[1].split("Review everything")[0]
    url = "https://github.com/example-org/github-enterprise-starter"
    linked = render_mod.build("generic", "demo-x", starter_repo_url=url)["README.md"].decode()
    assert f"[github-enterprise-starter]({url})" in linked


@pytest.mark.parametrize("url", ["http://example.com/x", "javascript:alert(1)", "https://a b", "ftp://x"])
def test_bad_starter_repo_url_rejected(url):
    with pytest.raises(render_mod.RenderError):
        render_mod.build("generic", "demo-x", starter_repo_url=url)
