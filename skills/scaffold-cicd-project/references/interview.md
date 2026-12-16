# Interview

Keep it short. Skip a question when the user already answered it or the answer follows from an earlier one. Ask 2 to 4 questions at a time. Do not ask for secrets, tokens or real account hostnames.

| # | Ask | Maps to | Notes |
|---|---|---|---|
| 1 | What is the project and what does it do (one line)? | context only | Confirms it is a new project. For an existing repository, point to the root `github-enterprise-starter` skill instead. |
| 2 | Project name? | `--slug` | Lowercase letters, digits, hyphens, 3 to 40 characters, no `prod`. Used for the repository, the Databricks bundle name and the README (the dbt project name is fixed). Offer a slug derived from their words. |
| 3 | Platform: Snowflake (SQL), dbt (on Snowflake), Databricks, or neither? | `--platform` | See the platform matrix below. `neither` or CI-only means `generic` (Python reference). Other CD platforms: no template exists; say so. |
| 4 | Which environments do you need now? | scope check | Demo only is generated. If they need DEV/UAT/PROD, explain `references/gates.md` ("future environments") and ask if a demo-only start is acceptable. |
| 5 | Owning team? | `--owner-team` | Optional, as `@org/team`. Only used for CODEOWNERS. Never guess. |
| 6 | Where on disk? | `--out` | A new or empty directory. |
| 7 | Do you also want a remote GitHub repository now? | G2 | Optional. If yes later: owner, name, private by default. |
| 8 | URL of the repository this kit is published in? | `--starter-repo-url` | Optional, `https://` only. The generated README links to it; without it the README names `github-enterprise-starter` as plain text. Never guess it. |

## Platform matrix (recommendation, not customer policy)

| If the team's deployable unit is... | Platform | Template deploys | Verification |
|---|---|---|---|
| Plain SQL scripts run on Snowflake | `snowflake` | `snow sql` scripts | `verify.sql` raises on a wrong result |
| A dbt Core project (models, seeds, tests) on Snowflake | `dbt` | `dbt build`, then a tagged verification test | `dbt test --select tag:verify` |
| A Databricks job or bundle | `databricks` | Declarative Automation Bundle (serverless job) | job run and result check |
| Only lint and tests, no deployment (or an unlisted stack) | `generic` | nothing | none |

If the user says "dbt" and Snowflake is not the warehouse, say the dbt template supports Snowflake only; offer `generic` or stop.

## Adaptive notes

- **Platform = Snowflake, dbt or Databricks:** mention that the deployment needs an administrator to prepare identity federation and an approved non-production target (the generated README lists them) and that this skill will not do it.
- **Platform = generic:** ask the language. Non-Python: say the template is a Python demo and its install, lint and test steps must be replaced; continue only if they accept.
- **Skip question 7** if they said they only want local files.
- **GitHub flavor:** if they mention GHES or a data-residency tenant, note that OIDC issuer and subject formats differ and must be verified (matrix section 7); do not change the template.
- **Anything unknown** (team names, accounts, workspace URLs): record it as an open item in the summary, not as a guess.

## Before G1, echo back

Platform, slug, output directory, owner team (or none), starter repository URL (or none), remote creation (yes/no), the maturity statement, and "demo target only, no production".
