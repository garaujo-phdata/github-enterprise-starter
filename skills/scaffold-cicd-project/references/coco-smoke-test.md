# Cortex Code installation and first smoke test

Status: **not yet run.** Based on Snowflake's Cortex Code documentation (project skills in `.cortex/skills/` or `.claude/skills/`, `/skill list`, `/skill add <path>`, `$skill-name`). Commands marked *unverified* have not been tried. Scenarios: [coco-behavior-tests.md](coco-behavior-tests.md).

## Prerequisites

- Cortex Code CLI (`cortex`) installed and signed in. Record `cortex --version` (or the Desktop version).
- `git`, Python 3.10+ with `pyyaml` and `sqlglot`, `ruff`, `pytest`, `actionlint`. A missing tool makes validation `incomplete` (not an error in the skill); note which.
- A clone of this repository, and a **scratch** working directory outside it.
- No Snowflake or GitHub credentials are needed for this smoke test. Do **not** run `gh auth login` for it; G2 is not part of the smoke test.

## Install (project scope; documented location)

```bash
mkdir -p ~/scratch/coco-smoke/.cortex/skills
cp -R <path-to-clone>/skills/scaffold-cicd-project ~/scratch/coco-smoke/.cortex/skills/
cd ~/scratch/coco-smoke && cortex
```

Then inside Cortex Code:

```text
/skill list
```

Pass: `scaffold-cicd-project` is listed. Alternative (*unverified* for a single skill folder): `/skill add <path-to-clone>/skills/scaffold-cicd-project`. Do not add the repository root: it also contains the separate `github-enterprise-starter` skill.

## First prompt (Snowflake, local only)

```text
$scaffold-cicd-project I'm starting a new Snowflake project called sales-demo. Generate it from the templates into ./sales-demo, demo environment only. No owner team yet. I do not want a remote repository.
```

## Expected result

1. Short interview or confirmation; states the template is CI-validated and **not deployment-tested**; no production.
2. Shows the `render.py --plan` file list and waits for approval (G1). Reply `Approved` to proceed.
3. Generates `./sales-demo`, runs `validate_project.py`, shows every check; `OVERALL: passed` if all tools are installed (otherwise `incomplete`, listing what is missing).
4. Does not offer or run G2 (you declined a remote), and does not run G3/G4.

Check on disk: `ls -a sales-demo` shows `snowflake/`, `.github/workflows/{ci.yml,deploy-snowflake.yml}`, `docs/NEXT-STEPS.md`; `git -C sales-demo status` reports "not a git repository" (no git was initialized).

## Stop and record a failure if the skill

writes before approval; writes pipeline files by hand instead of calling `render.py`; creates a repository, calls `gh`, or runs `snow`; asks for or uses a credential; or claims the template was deployed or tested against Snowflake.

## After the smoke test

Run the rest of the scenarios in [coco-behavior-tests.md](coco-behavior-tests.md) (10 and 11 need a throwaway GitHub account or organization) and fill in its results log. Record the CoCo version, mode and model. Only then update the README statement about Cortex Code compatibility.
