# github-enterprise-starter

Guidance for organizing, versioning and governing a customer's code and pipelines on GitHub Enterprise. Technology-agnostic: it does not assume any platform or stack.

| File | Purpose |
|---|---|
| [DECISION-MATRIX.md](DECISION-MATRIX.md) | Options, selection criteria, recommended starting points and open decisions for repo organization, branching, PRs, ownership, Actions, CI vs CD, environments and security. Includes a three-way organizational example |
| [use_cases/generic/](use_cases/generic/) | Reference use case: **generic CI** (no deployment). Small working repo (Python, only as a demo) with tests, lint, a CI workflow and a PR template. Usable without an AI agent |
| [use_cases/snowflake/](use_cases/snowflake/) | Reference use case: **platform-specific CI/CD**. Manual, approved GitHub Actions deployment of version-controlled SQL to Snowflake, with verification and cleanup |
| [use_cases/databricks/](use_cases/databricks/) | Reference use case: **platform-specific CI/CD**. Manual, approved GitHub Actions deployment of a Databricks bundle (serverless job) using OIDC, with verification and cleanup |
| [use_cases/dbt/](use_cases/dbt/) | Reference use case: **platform-specific CI/CD**. dbt Core on Snowflake: offline CI (static checks, `dbt parse`), then a manual, approved GitHub Actions deployment using OIDC (`dbt build`, expected-results verification) and a guarded cleanup |
| [skills/scaffold-cicd-project/](skills/scaffold-cicd-project/) | Agent Skill (Snowflake CoCo conventions) that interviews a developer, generates a new project from the bundled CI and Snowflake/dbt/Databricks CD templates, validates it locally, and after approval creates a private GitHub repository. Never configures credentials or deploys. Compatibility with Cortex Code is not yet verified |
| [SKILL.md](SKILL.md) | Agent Skill that applies the matrix to a target repo, with an approval step before any change |

Everything is a **recommendation**. Nothing is an approved customer policy until recorded in the matrix's "Approved customer policy" table.

## Reference use cases

`use_cases/` holds four reference use cases. `generic` is CI only; `snowflake`, `dbt` and `databricks` add an approved, manual CD workflow for that platform.

| Use case | Scope | Maturity |
|---|---|---|
| `generic` | Generic CI (lint, tests), any stack in principle | CI/local validation completed. Nothing to deploy |
| `snowflake` | Platform-specific CI/CD | CI/local validation completed. Real Snowflake deployment not yet completed |
| `dbt` | Platform-specific CI/CD | CI/local validation completed (static checks and `dbt parse`; `dbt build`/`test` not run in CI, they need Snowflake). Real Snowflake deployment not yet completed |
| `databricks` | Platform-specific CI/CD | CI/local validation completed. Real Databricks deployment not yet completed |

## First three steps

1. **Inventory:** classify a representative subset of repos, pipelines, applications and assets (owner, technology, dependencies, deployment needs, where stored today).
2. **Establish repository standards:** draft organization, naming, ownership, branching, PR policy and CI checks; list what the customer must approve.
3. **Validate through a pilot:** take one representative project and organize, version and validate it using these practices. Do not migrate everything.

Details: DECISION-MATRIX.md, "First three steps".

## Using the skill

The repository root is the skill directory, so the **folder name must stay `github-enterprise-starter`** (it must match `name` in `SKILL.md`). Copy or symlink the whole folder (the skill reads `DECISION-MATRIX.md` and `use_cases/generic/`) into your agent's skills location, for example `~/.claude/skills/github-enterprise-starter/` for Claude Code or a project's `.claude/skills/`. Other Agent Skills-compatible agents use their own skills directory; the same folder layout applies. Then, in the target repository, ask: "Use the github-enterprise-starter skill to review this repo."

## Limitations

- The root `.github/workflows/ci.yml` runs the example's lint and tests on GitHub Actions (see a pull request's checks for results). `use_cases/generic/.github/workflows/ci.yml` is an educational copy that does not run here. Nothing is validated against a GitHub Enterprise instance.
- Before the root workflow existed, the example workflow was only checked with `actionlint` and by running the same commands locally.
- GitHub Enterprise Cloud and Server differ (action availability, rulesets, environments, runners). The matrix marks items to verify on the customer's instance.
- The skill was tried with Claude Code on disposable local repos only; other agents (including Snowflake CoCo) are untested.
- Action SHAs in the example were read from the official repositories on 2026-12-10 and should be re-verified when updated.
