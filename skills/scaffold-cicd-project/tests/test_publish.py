"""G2 gate behaviour, with a fake gh. No real repository is ever created."""

import json
import subprocess

import publish_repo
import pytest
import scaffold_lib


def args(project, **kw):
    ns = type("A", (), {})()
    ns.dir, ns.owner, ns.name = project, kw.get("owner", "alice"), kw.get("name", "demo-project")
    ns.visibility, ns.allow_public, ns.token = (
        kw.get("visibility", "private"),
        kw.get("allow_public", False),
        kw.get("token"),
    )
    return ns


def mark_validated(project, overall="passed", platform="generic"):
    report = {
        "kit_version": "0",
        "platform": platform,
        "overall": overall,
        "checks": [],
        "tree_hash_algorithm": scaffold_lib.HASH_ALGORITHM,
        "tree_hash": scaffold_lib.tree_hash(project),
        "files": scaffold_lib.file_hashes(project),
    }
    (project / scaffold_lib.REPORT_NAME).write_text(json.dumps(report))
    return report


def token_for(project, **kw):
    a = args(project, **kw)
    return publish_repo.make_token(
        a.owner, a.name, a.visibility, json.loads((project / scaffold_lib.REPORT_NAME).read_text())
    )


def creates(calls):
    return [c for c in calls() if c[:2] == ["repo", "create"]]


def test_plan_changes_nothing_and_shows_everything(render, fake_gh, capsys):
    project = render("generic")
    mark_validated(project)
    assert publish_repo.plan(args(project)) == 0
    out = capsys.readouterr().out
    for expected in ("alice", "alice/demo-project", "private", "README.md", "TOKEN:", "G3/G4"):
        assert expected in out
    assert not (project / ".git").exists()
    assert creates(fake_gh) == []


def test_execute_happy_path_creates_one_private_repo(render, fake_gh, capsys):
    project = render("generic")
    mark_validated(project)
    assert publish_repo.execute(args(project, token=token_for(project))) == 0
    made = creates(fake_gh)
    assert len(made) == 1
    assert made[0][:3] == ["repo", "create", "alice/demo-project"]
    assert "--private" in made[0] and "--push" in made[0] and "--public" not in made[0]
    files = subprocess.run(["git", "ls-files"], cwd=project, capture_output=True, text=True).stdout.split()
    assert scaffold_lib.REPORT_NAME not in files and "README.md" in files
    assert "NOT done" in capsys.readouterr().out


def test_never_touches_secrets_variables_environments_or_deployments(render, fake_gh):
    project = render("databricks")
    mark_validated(project, platform="databricks")
    publish_repo.execute(args(project, token=token_for(project)))
    for call in fake_gh():
        joined = " ".join(call)
        assert not any(
            w in joined for w in ("secret", "variable", "environment", "ruleset", "protection", "workflow run")
        )
    assert all(c[0] in {"auth", "api", "repo"} for c in fake_gh())


@pytest.mark.parametrize("overall", ["failed", "incomplete"])
def test_refuses_unless_validation_passed(render, fake_gh, overall):
    project = render("generic")
    mark_validated(project, overall=overall)
    with pytest.raises(publish_repo.PublishError, match="every check must pass"):
        publish_repo.execute(args(project, token="x"))
    assert creates(fake_gh) == []


def test_refuses_without_report(render, fake_gh):
    with pytest.raises(publish_repo.PublishError, match="no validation report"):
        publish_repo.execute(args(render("generic"), token="x"))


def test_refuses_when_files_changed_after_validation(render, fake_gh):
    project = render("generic")
    mark_validated(project)
    (project / "README.md").write_text("changed after validation\n")
    with pytest.raises(publish_repo.PublishError, match="changed after validation"):
        publish_repo.plan(args(project))
    assert creates(fake_gh) == []


def test_refuses_wrong_or_missing_token(render, fake_gh):
    project = render("generic")
    mark_validated(project)
    for token in (None, "0000", token_for(project, name="other-name")):
        with pytest.raises(publish_repo.PublishError, match="token"):
            publish_repo.execute(args(project, token=token))
    assert creates(fake_gh) == []


def test_never_overwrites_existing_repository(render, fake_gh, monkeypatch):
    project = render("generic")
    mark_validated(project)
    monkeypatch.setenv("FAKE_GH_EXISTING", "1")
    with pytest.raises(publish_repo.PublishError, match="already exists"):
        publish_repo.execute(args(project, token=token_for(project)))
    assert creates(fake_gh) == [] and not (project / ".git").exists()


def test_refuses_existing_git_directory(render, fake_gh):
    project = render("generic")
    mark_validated(project)
    subprocess.run(["git", "init", "-q"], cwd=project)
    with pytest.raises(publish_repo.PublishError, match=r"\.git"):
        publish_repo.plan(args(project))


def test_owner_must_be_confirmed_account_or_org(render, fake_gh):
    project = render("generic")
    mark_validated(project)
    with pytest.raises(publish_repo.PublishError, match="neither the authenticated account"):
        publish_repo.plan(args(project, owner="stranger"))
    assert publish_repo.plan(args(project, owner="acme")) == 0


def test_public_needs_explicit_flag(render, fake_gh):
    project = render("generic")
    mark_validated(project)
    with pytest.raises(publish_repo.PublishError, match="allow-public"):
        publish_repo.plan(args(project, visibility="public"))
    assert publish_repo.plan(args(project, visibility="public", allow_public=True)) == 0


def test_unauthenticated_gh_is_refused(render, fake_gh, monkeypatch):
    project = render("generic")
    mark_validated(project)
    monkeypatch.setenv("FAKE_GH_AUTH", "bad")
    with pytest.raises(publish_repo.PublishError, match="not authenticated"):
        publish_repo.plan(args(project))


def test_stray_file_not_validated_blocks_publish(render, fake_gh):
    """A file git would add but validation never hashed (an ignored-by-us directory) aborts before any remote call."""
    project = render("generic")
    (project / ".databricks").mkdir()
    (project / ".databricks" / "state.txt").write_text("local state\n")
    mark_validated(project)
    with pytest.raises(publish_repo.PublishError, match="different files"):
        publish_repo.execute(args(project, token=token_for(project)))
    assert creates(fake_gh) == []


def test_missing_git_identity_is_refused_before_any_remote_call(render, fake_gh, monkeypatch, tmp_path):
    project = render("generic")
    mark_validated(project)
    token = token_for(project)
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name)
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path))
    with pytest.raises(publish_repo.PublishError, match="no git identity"):
        publish_repo.execute(args(project, token=token))
    assert creates(fake_gh) == [] and not (project / ".git").exists()


def test_identity_from_the_surrounding_repository_does_not_count(render, fake_gh, monkeypatch, tmp_path):
    """The commit is made in a new repository, so a local identity in the repository we run from must not satisfy the check."""
    project = render("generic")
    mark_validated(project)
    token = token_for(project)
    parent = tmp_path / "parent-repo"
    parent.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=parent, check=True)
    subprocess.run(["git", "config", "user.name", "Local Person"], cwd=parent, check=True)
    subprocess.run(["git", "config", "user.email", "local@example.com"], cwd=parent, check=True)
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(parent)
    with pytest.raises(publish_repo.PublishError, match="no git identity"):
        publish_repo.execute(args(project, token=token))
    assert creates(fake_gh) == [] and not (project / ".git").exists()


def test_global_identity_still_counts(monkeypatch, tmp_path):
    cfg = tmp_path / "gitconfig"
    cfg.write_text("[user]\n\tname = Someone\n\temail = someone@example.com\n")
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(cfg))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(tmp_path / "none"))
    assert publish_repo.git_identity_configured()
