"""Generate a new project directory from the bundled, validated templates. Deterministic.

    render.py --platform {snowflake,databricks,dbt,generic} --slug NAME --out DIR [--owner-team @org/team]
              [--starter-repo-url https://github.com/ORG/github-enterprise-starter]
    render.py ... --plan      # show what would be written; write nothing

Only writes inside --out, which must not exist or must be empty. Never reads outside this skill's
assets, never touches git, never uses the network. The bundled assets are never modified.
"""

import argparse
import json
import re
import sys
from pathlib import Path

from scaffold_lib import SKILL_DIR, SLUG_RE, is_ignored, is_text, load_manifest

OWNER_RE = re.compile(r"^@[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)?$")
URL_RE = re.compile(r"^https://[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+$")
PLACEHOLDER_RE = re.compile(r"(?<!\$)\{\{[a-z0-9_]+\}\}")


class RenderError(Exception):
    pass


def maturity_text(template: dict) -> str:
    """The four labels, each only as true as the evidence that exists when the project is generated.

    Only the source template's CI result and the deployment evidence are known here. A generated project
    has not been through GitHub CI yet, and its local validation happens after this text is written.
    """
    m = template["maturity"]
    source_ci = "yes" if m["source_template_ci_validated"] else "NO"
    deployed = "yes" if m["deployment_tested"] else "NO"
    return (
        f"Source template CI-validated: {source_ci}. "
        "Generated project locally validated: checked by the scaffold skill after generation (result reported there, not recorded here). "
        "Generated project GitHub CI-validated: NO (not until its own first CI run passes on GitHub). "
        f"Deployment tested: {deployed}. {m['note']}"
    )


def _read_tree(base: Path) -> dict[str, bytes]:
    return {
        p.relative_to(base).as_posix(): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file() and not is_ignored(p.relative_to(base))
    }


def _collect_copies(template: dict) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for copy in template["copies"]:
        src = SKILL_DIR / copy["from"]
        dest = copy["to"]
        items = (
            {(f"{dest}/{rel}" if dest != "." else rel): data for rel, data in _read_tree(src).items()}
            if src.is_dir()
            else {dest: src.read_bytes()}
        )
        for path, data in items.items():
            if path in files:
                raise RenderError(f"two template entries write the same file: {path}")
            files[path] = data
    return files


def _apply_rewrites(files: dict[str, bytes], template: dict, slug: str) -> None:
    for rule in template["rewrites"]:
        new = rule["new"].replace("{slug}", slug)
        count = 0
        for path, data in files.items():
            if not is_text(data):
                continue
            text = data.decode()
            if rule["old"] in text:
                count += text.count(rule["old"])
                files[path] = text.replace(rule["old"], new).encode()
        if count < rule.get("min", 1):
            raise RenderError(
                f"rewrite {rule['old']!r} matched {count} time(s), expected at least "
                f"{rule.get('min', 1)}: the bundled template changed; update manifest.json"
            )


def _layout(files: dict[str, bytes]) -> str:
    tops = sorted({p.split("/")[0] + ("/" if "/" in p else "") for p in files})
    return "\n".join(tops)


def build(
    platform: str,
    slug: str,
    owner_team: str | None = None,
    github_owner: str | None = None,
    starter_repo_url: str | None = None,
):
    """Return {relative path: bytes} for the new project. Writes nothing."""
    manifest = load_manifest()
    if platform not in manifest["templates"]:
        raise RenderError(f"unknown platform {platform!r}; choose from {sorted(manifest['templates'])}")
    if not SLUG_RE.match(slug) or "prod" in slug:
        raise RenderError(
            "slug must be 3-40 chars of lowercase letters, digits and hyphens, start with a letter, "
            "and must not contain 'prod' (this kit has no production targets)"
        )
    if owner_team and not OWNER_RE.match(owner_team):
        raise RenderError("owner team must look like @org/team or @user")
    if starter_repo_url and not URL_RE.match(starter_repo_url):
        raise RenderError("starter repository URL must be an https:// URL without spaces")
    template = manifest["templates"][platform]

    files = _collect_copies(template)
    if template["ci"]:
        ci = template["ci"]
        files[ci["to"]] = ((SKILL_DIR / ci["header"]).read_text() + (SKILL_DIR / ci["job"]).read_text()).encode()
    _apply_rewrites(files, template, slug)

    if owner_team:
        body = (SKILL_DIR / "assets/common/CODEOWNERS.tmpl").read_text()
        files[".github/CODEOWNERS"] = body.replace("{{owner_team}}", owner_team).encode()

    values = {
        "slug": slug,
        "kit_version": manifest["kit_version"],
        "maturity": maturity_text(template),
        "required_checks": ", ".join(f"`{c}`" for c in template["required_checks"]),
        "layout": _layout(files),
        "starter_repo_ref": (
            f"[github-enterprise-starter]({starter_repo_url})" if starter_repo_url else "`github-enterprise-starter`"
        ),
        "description": f"Project scaffold for {template['title']}.",
    }
    pointer = {
        "snowflake": "Start with [snowflake/README.md](snowflake/README.md): it explains the deployment, OIDC setup and cleanup.",
        "databricks": "Start with [databricks/README.md](databricks/README.md): it explains the bundle, OIDC setup and cleanup.",
        "dbt": "Start with [dbt/README.md](dbt/README.md): it explains the dbt project, what CI does and does not validate, OIDC setup, a PR build in an isolated schema, and cleanup.",
        "generic": "This is the generic CI reference (a small Python project). It has no deployment. Replace the sample code and, for a non-Python stack, the install, lint and test steps in `.github/workflows/ci.yml`.",
    }[platform]
    values["platform_pointer"] = pointer
    values["g2_status"] = "Pending: needs explicit approval"
    if template["has_cd"]:
        env_list = "\n".join(f"- `{e}`" for e in template["environments"])
        var_list = ", ".join(f"`{v}`" for v in template["variables"])
        values["g3_section"] = (
            "## G3: credentials, Environments and identity federation\n\n"
            f"Create GitHub Environments (with required reviewers, deployment branches restricted to `main`):\n\n{env_list}\n\n"
            f"Each Environment needs these variables (not secrets): {var_list}.\n\n"
            "The platform-side identity (service principal or user with federation) and its permissions are created "
            "by an administrator. Follow the platform README, and confirm the real OIDC subject (and, for Databricks, "
            "the token audience) before creating any federation policy or user. Never commit tokens or keys."
        )
        readme = f"{template['copies'][0]['to']}/README.md"
        values["g4_section"] = (
            f"Follow the deploy, verify and cleanup sections of [{readme}]({readme}). Run the deploy workflow from `main` "
            "after the Environment reviewers approve. Cleanup is a separate, separately approved run."
        )
    else:
        values["g3_section"] = (
            "## G3: credentials and Environments\n\nNot applicable: this project has CI only, no deployment, "
            "no credentials and no Environments."
        )
        values["g4_section"] = "Not applicable: there is no deployment."
    for name in ("README", "NEXT-STEPS"):
        text = (SKILL_DIR / f"assets/common/{name}.tmpl.md").read_text()
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        out_path = "README.md" if name == "README" else "docs/NEXT-STEPS.md"
        files[out_path] = text.encode()

    for path, data in files.items():
        if is_text(data) and PLACEHOLDER_RE.search(data.decode()):
            raise RenderError(f"unresolved placeholder in {path}")
    return files


def write(files: dict[str, bytes], out: Path) -> None:
    out = out.resolve()
    if SKILL_DIR in out.parents or out == SKILL_DIR:
        raise RenderError("refusing to write inside the skill directory")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise RenderError(f"{out} exists and is not empty; choose a new directory")
    for rel, data in sorted(files.items()):
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--platform", required=True)
    parser.add_argument("--slug", required=True)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--owner-team")
    parser.add_argument(
        "--starter-repo-url", help="https URL of the starter repository, linked from the generated README"
    )
    parser.add_argument("--plan", action="store_true", help="list the files, write nothing")
    args = parser.parse_args()
    try:
        files = build(args.platform, args.slug, args.owner_team, starter_repo_url=args.starter_repo_url)
        if not args.plan:
            write(files, args.out)
    except RenderError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"out": str(args.out.resolve()), "written": not args.plan, "files": sorted(files)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
