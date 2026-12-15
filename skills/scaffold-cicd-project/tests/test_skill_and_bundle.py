"""Skill structure, frontmatter and bundle drift."""

import json
import re
import shutil

import scaffold_lib
import sync_bundle

SKILL = scaffold_lib.SKILL_DIR


def frontmatter() -> dict:
    text = (SKILL / "SKILL.md").read_text()
    match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md must start with YAML frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def test_frontmatter_follows_cortex_code_conventions():
    fields = frontmatter()
    assert fields["name"] == SKILL.name == "scaffold-cicd-project"
    assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+){0,3}", fields["name"])
    assert fields["description"]
    # Only fields both Cortex Code and Claude Code accept; `tools:` needs runtime tool IDs not yet verified.
    assert set(fields) <= {"name", "description"}


def test_skill_md_references_exist():
    text = (SKILL / "SKILL.md").read_text()
    for ref in set(re.findall(r"`((?:references|scripts|assets)/[A-Za-z0-9_./-]+)`", text)):
        assert (SKILL / ref).exists(), f"SKILL.md references missing file {ref}"


def test_every_asset_is_synced_or_declared_authored():
    manifest = scaffold_lib.load_manifest()
    known = set(manifest["authored"]) | {"assets/manifest.json"}
    for entry in manifest["bundle"]:
        known |= set(sync_bundle.expected_files(entry, sync_bundle.REPO_ROOT))
    known = {k for k in known if k.startswith("assets/")}
    actual = {
        p.relative_to(SKILL).as_posix()
        for p in (SKILL / "assets").rglob("*")
        if p.is_file() and not scaffold_lib.is_ignored(p.relative_to(SKILL))
    }
    assert actual == known


def test_manifest_template_sources_exist():
    manifest = scaffold_lib.load_manifest()
    for name, template in manifest["templates"].items():
        for copy in template["copies"]:
            assert (SKILL / copy["from"]).exists(), f"{name}: {copy['from']}"
        assert template["maturity"]["deployment_tested"] is False  # promote only with recorded evidence


def test_bundle_is_in_sync_with_source_examples():
    assert sync_bundle.check() == []


def test_drift_is_detected(tmp_path):
    repo = tmp_path / "repo"
    for entry in scaffold_lib.load_manifest()["bundle"]:
        for key in ("source", "source_dir"):
            if key in entry:
                src = sync_bundle.REPO_ROOT / entry[key]
                dst = repo / entry[key]
                dst.parent.mkdir(parents=True, exist_ok=True)
                if src.is_dir():
                    shutil.copytree(
                        src,
                        dst,
                        dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("__pycache__", ".*_cache", "*.egg-info"),
                    )
                else:
                    shutil.copy(src, dst)
    assert sync_bundle.check(repo) == []
    changed = repo / "examples/databricks-cd/databricks.yml"
    changed.write_text(changed.read_text() + "\n# drift\n")
    (repo / "examples/snowflake-cd/new_file.sql").write_text("select 1;\n")
    problems = sync_bundle.check(repo)
    assert any("databricks.yml" in p and "drift" in p for p in problems)
    assert any(p.startswith("missing") and "new_file.sql" in p for p in problems)


def test_decision_matrix_copy_matches_source():
    bundled = (SKILL / "references/decision-matrix.md").read_bytes()
    assert bundled == (sync_bundle.REPO_ROOT / "DECISION-MATRIX.md").read_bytes()


def test_manifest_is_valid_json():
    json.loads((SKILL / "assets/manifest.json").read_text())
