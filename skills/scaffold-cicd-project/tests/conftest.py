import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
FAKE_GH = '''#!/usr/bin/env python3
"""Fake gh for tests: records every call, never touches the network."""
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_GH_LOG"], "a") as log:
    log.write(json.dumps(args) + "\\n")
user = os.environ.get("FAKE_GH_USER", "alice")
if args[:2] == ["auth", "status"]:
    sys.exit(0 if os.environ.get("FAKE_GH_AUTH", "ok") == "ok" else 1)
if args[:2] == ["api", "user"]:
    print(user); sys.exit(0)
if args[:2] == ["api", f"orgs/{os.environ.get('FAKE_GH_ORG', 'acme')}"]:
    print("acme"); sys.exit(0)
if args[0] == "api":
    sys.exit(1)
if args[:2] == ["repo", "view"]:
    if os.environ.get("FAKE_GH_EXISTING") == "1":
        print("exists"); sys.exit(0)
    sys.stderr.write("GraphQL: Could not resolve to a Repository with the name 'x'. (repository)\\n")
    sys.exit(1)
if args[:2] == ["repo", "create"]:
    sys.exit(0)
sys.stderr.write("unexpected gh call\\n"); sys.exit(9)
'''


def pytest_configure(config):
    sys.path.insert(0, str(SCRIPTS))


def have(tool: str) -> bool:
    import validate_project

    return validate_project.tool(tool) is not None or validate_project.module_available(tool)


def require(*tools: str):
    """Skip when a tool is missing, unless SCAFFOLD_REQUIRE_TOOLS=1 (set in CI), then fail."""
    missing = [t for t in tools if not have(t)]
    if missing:
        if os.environ.get("SCAFFOLD_REQUIRE_TOOLS") == "1":
            pytest.fail(f"required tool(s) missing in CI: {missing}")
        pytest.skip(f"tool(s) not installed: {missing}")


@pytest.fixture
def render(tmp_path):
    import render as render_mod

    def _render(platform: str, slug: str = "demo-project", owner_team: str | None = None) -> Path:
        out = tmp_path / slug
        render_mod.write(render_mod.build(platform, slug, owner_team), out)
        return out

    return _render


@pytest.fixture
def fake_gh(tmp_path, monkeypatch):
    bin_dir = tmp_path / "fakebin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "gh.log"
    log.write_text("")
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GH_LOG", str(log))
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@example.com")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@example.com")
    subprocess.run(["git", "config", "--global", "--get", "user.name"], capture_output=True)

    def calls() -> list[list[str]]:
        import json

        return [json.loads(line) for line in log.read_text().splitlines()]

    return calls
