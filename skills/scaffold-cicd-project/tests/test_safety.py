"""Static guarantees: where the skill can reach outside the local machine or the platforms."""

import re

import scaffold_lib

SKILL = scaffold_lib.SKILL_DIR
SCRIPTS = sorted((SKILL / "scripts").glob("*.py"))


def test_remote_creation_exists_only_in_publish_script():
    for script in SCRIPTS:
        text = script.read_text()
        has_create = re.search(r'"repo",\s*"create"', text) is not None
        assert has_create == (script.name == "publish_repo.py"), script.name


def test_scripts_never_run_deployment_or_credential_commands():
    forbidden = [
        r"bundle\s+deploy",
        r"bundle\s+destroy",
        r"snow\s+sql",
        r"snow\s+connection",
        r"gh\s+secret",
        r"gh\s+variable",
        r"\"secret\"",
        r"\"variable\"",
        r"federation-policy",
        r"\"api\",\s*\"-X\"",
        r"git\s+push",
        r"\"push\"",
    ]
    for script in SCRIPTS:
        code = re.sub(r'""".*?"""', "", script.read_text(), flags=re.S)
        for pattern in forbidden:
            assert not re.search(pattern, code), f"{script.name}: {pattern}"


def test_only_publish_script_uses_the_network_tooling():
    for script in SCRIPTS:
        text = script.read_text()
        assert not re.search(r"\b(requests|urllib|http\.client|socket)\b", text), script.name
        if script.name != "publish_repo.py":
            assert '"gh"' not in text, script.name


def test_skill_md_states_the_gates_and_maturity():
    text = (SKILL / "SKILL.md").read_text()
    for needle in ("G1", "G2", "G3", "G4", "not deployment-tested", "private"):
        assert needle in text, needle


def test_coco_compatibility_is_not_claimed_as_verified():
    text = (SKILL / "references/coco-behavior-tests.md").read_text()
    assert "NOT VERIFIED" in text
