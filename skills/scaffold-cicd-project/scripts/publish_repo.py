"""G2: create a private GitHub repository for a generated project and push it. Two steps, both gated.

    publish_repo.py plan    --dir PROJECT --owner OWNER --name NAME [--visibility private|public]
    publish_repo.py execute --dir PROJECT --owner OWNER --name NAME [--visibility ...] --token TOKEN

`plan` changes nothing. It prints the account, owner, repository name, visibility and every file that
would be pushed, and a token bound to exactly those values and to the validated file contents. Show this
to the user and wait for their explicit approval before running `execute` with the token.

`execute` refuses unless: the validation report is `passed` and matches the files on disk; the token matches;
no `.git` exists yet; the repository does not already exist; the owner is a confirmed account or organization;
and the files git would add are exactly the validated files. It then runs `git init`, one commit and
`gh repo create OWNER/NAME --source . --push`. It does not configure secrets, variables, Environments, branch
protection or federation (G3), and does not run any deployment (G4).
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from scaffold_lib import HASH_ALGORITHM, REPORT_NAME, file_hashes, list_files, tree_hash

NOT_FOUND_MARKER = "Could not resolve to a Repository"


class PublishError(Exception):
    pass


def sh(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def load_report(project: Path) -> dict:
    path = project / REPORT_NAME
    if not path.is_file():
        raise PublishError("no validation report: run validate_project.py first")
    report = json.loads(path.read_text())
    if report.get("overall") != "passed":
        raise PublishError(f"validation is {report.get('overall')!r}; every check must pass before G2")
    if report.get("tree_hash_algorithm") != HASH_ALGORITHM:
        raise PublishError("validation report uses an unknown hash algorithm: run validate_project.py again")
    if report.get("tree_hash") != tree_hash(project):
        now, then = file_hashes(project), report.get("files", {})
        changed = sorted(p for p in now.keys() | then.keys() if now.get(p) != then.get(p))
        raise PublishError(
            f"files changed after validation ({', '.join(changed[:5]) or 'unknown'}): run validate_project.py again"
        )
    return report


def make_token(owner: str, name: str, visibility: str, report: dict) -> str:
    payload = json.dumps([owner, name, visibility, report["tree_hash"]])
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def git_identity_configured() -> bool:
    """True if git has an explicit name and email, from config or from the GIT_* environment variables.

    Only system and global config count. The commit is made in a brand-new repository, which has no local
    config, so the local config of whatever repository this process runs in must not satisfy the check.
    """

    def has(config_key: str, *env_names: str) -> bool:
        from_config = any(sh(["git", "config", scope, config_key]).stdout.strip() for scope in ("--system", "--global"))
        return from_config or all(os.environ.get(n) for n in env_names)

    return has("user.name", "GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME") and has(
        "user.email", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"
    )


def gh_user() -> str:
    if sh(["gh", "auth", "status"]).returncode != 0:
        raise PublishError("gh is not authenticated: run `gh auth login` first")
    proc = sh(["gh", "api", "user", "--jq", ".login"])
    login = proc.stdout.strip()
    if proc.returncode != 0 or not login:
        raise PublishError("cannot determine the authenticated GitHub account")
    return login


def check_owner(owner: str, login: str) -> None:
    if owner == login:
        return
    if sh(["gh", "api", f"orgs/{owner}", "--jq", ".login"]).returncode != 0:
        raise PublishError(f"{owner!r} is neither the authenticated account ({login}) nor an organization you can see")


def check_repo_absent(owner: str, name: str) -> None:
    proc = sh(["gh", "repo", "view", f"{owner}/{name}"])
    if proc.returncode == 0:
        raise PublishError(f"{owner}/{name} already exists; this skill never overwrites a repository")
    if NOT_FOUND_MARKER not in proc.stderr:
        raise PublishError(f"could not confirm {owner}/{name} is free: {proc.stderr.strip()[:200]}")


def common(args) -> tuple[Path, dict]:
    project = args.dir.resolve()
    if args.visibility not in ("private", "public"):
        raise PublishError("visibility must be private or public")
    if args.visibility == "public" and not getattr(args, "allow_public", False):
        raise PublishError("public repositories need --allow-public, after explicit user approval of public visibility")
    if (project / ".git").exists():
        raise PublishError("the project already has a .git directory; refusing to publish an existing repository")
    return project, load_report(project)


def plan(args) -> int:
    project, report = common(args)
    login = gh_user()
    check_owner(args.owner, login)
    check_repo_absent(args.owner, args.name)
    files = [p.as_posix() for p in list_files(project)]
    token = make_token(args.owner, args.name, args.visibility, report)
    print(f"Authenticated GitHub account: {login}")
    print(f"Target: {args.owner}/{args.name}  (visibility: {args.visibility})")
    print(f"Source directory: {project}")
    print(f"Validation: {report['overall']} ({report['platform']}, kit {report['kit_version']})")
    print(f"Files to publish ({len(files)}):")
    for f in files:
        print(f"  {f}")
    print("Not included: secrets, variables, Environments, branch protection, federation, any deployment (G3/G4).")
    print(f"TOKEN: {token}")
    return 0


def execute(args) -> int:
    project, report = common(args)
    if args.token != make_token(args.owner, args.name, args.visibility, report):
        raise PublishError("token does not match: run `plan` again and get approval for what it shows")
    login = gh_user()
    check_owner(args.owner, login)
    check_repo_absent(args.owner, args.name)
    if not git_identity_configured():
        raise PublishError(
            "no git identity: set user.name and user.email (or the GIT_AUTHOR_* and GIT_COMMITTER_* variables)"
        )
    expected = {p.as_posix() for p in list_files(project)}
    steps = [
        ["git", "init", "-q", "-b", "main"],
    ]
    for cmd in steps:
        if sh(cmd, project).returncode != 0:
            raise PublishError(f"{' '.join(cmd)} failed")
    # The validation report is local evidence, not part of the project.
    with (project / ".git" / "info" / "exclude").open("a") as handle:
        handle.write(f"{REPORT_NAME}\n")
    if sh(["git", "add", "-A"], project).returncode != 0:
        raise PublishError("git add failed")
    if tree_hash(project) != report["tree_hash"]:
        raise PublishError("files changed while publishing: run validate_project.py again")
    staged = set(sh(["git", "ls-files"], project).stdout.splitlines())
    if staged != expected:
        raise PublishError(f"git would publish different files than were validated: {sorted(staged ^ expected)}")
    commit = sh(["git", "commit", "-q", "-m", "Initial project scaffold (scaffold-cicd-project)"], project)
    if commit.returncode != 0:
        raise PublishError(f"git commit failed: {commit.stderr.strip()[:200]}")
    create = sh(
        [
            "gh",
            "repo",
            "create",
            f"{args.owner}/{args.name}",
            f"--{args.visibility}",
            "--source",
            ".",
            "--remote",
            "origin",
            "--push",
        ],
        project,
    )
    if create.returncode != 0:
        raise PublishError(f"gh repo create failed: {create.stderr.strip()[:300]}")
    print(f"Created and pushed https://github.com/{args.owner}/{args.name} ({args.visibility}).")
    print("Next: G3 (credentials, Environments, federation) and G4 (deployment) are NOT done. See docs/NEXT-STEPS.md.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["plan", "execute"])
    parser.add_argument("--dir", required=True, type=Path)
    parser.add_argument("--owner", required=True, help="GitHub user or organization; confirm it with the user")
    parser.add_argument("--name", required=True)
    parser.add_argument("--visibility", default="private")
    parser.add_argument("--allow-public", action="store_true")
    parser.add_argument("--token", help="from `plan`; required for execute")
    args = parser.parse_args()
    try:
        return plan(args) if args.command == "plan" else execute(args)
    except PublishError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
