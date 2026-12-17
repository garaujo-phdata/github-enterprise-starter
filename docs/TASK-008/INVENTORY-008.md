# INVENTORY-008 — Baseline inventory

Status: planning only. Inspected at `main` = `dd4cdef` (local checkout; read-only). Nothing here was executed against Snowflake.
Legend: **Confirmed** = read from a file or a read-only GitHub API call in this task. **Assumed** = from docs or reasoning, not verified.

## 1. Files in scope

| File | Role |
|---|---|
| [.github/workflows/deploy-snowflake.yml](../../.github/workflows/deploy-snowflake.yml) | Manual deploy/cleanup workflow (111 lines) |
| [use_cases/snowflake/deploy.sql](../../use_cases/snowflake/deploy.sql) | Ownership guard, `CREATE TABLE IF NOT EXISTS`, `MERGE`, `CREATE OR REPLACE VIEW` |
| [use_cases/snowflake/verify.sql](../../use_cases/snowflake/verify.sql) | Scripting block that raises on mismatch, then a `SELECT` for evidence |
| [use_cases/snowflake/cleanup.sql](../../use_cases/snowflake/cleanup.sql) | Marker guard, `DROP VIEW/TABLE IF EXISTS` |
| [use_cases/snowflake/ci/validate.py](../../use_cases/snowflake/ci/validate.py) | Static checks (sqlglot, workflow policy, credential patterns) |
| [use_cases/snowflake/README.md](../../use_cases/snowflake/README.md) | Prerequisite SQL, GitHub setup, status note ("never deployed") |
| [skills/scaffold-cicd-project/](../../skills/scaffold-cicd-project/) | Skill: `render.py`, `validate_project.py`, `publish_repo.py`, `assets/manifest.json` (`kit_version` 0.1.0) |

## 2. Workflow inputs (Confirmed)

`workflow_dispatch` only. Inputs: `action` (`deploy` | `cleanup`, default `deploy`); `confirm_cleanup` (string; must equal `SNOWFLAKE_SCHEMA` when `action=cleanup`).

## 3. Variables and secrets (Confirmed)

No secrets. Six **Environment variables** (read as `vars.*`): `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`. A "Check configuration (fail closed)" step rejects an empty value, and rejects database/schema names that are not `[A-Za-z_][A-Za-z0-9_]*`.

Environments (Confirmed in workflow): `snowflake-demo` (deploy), `snowflake-demo-cleanup` (cleanup). Selected by `inputs.action`.
Other controls (Confirmed): `if: github.ref == 'refs/heads/main'`; `permissions: contents: read, id-token: write`; `concurrency: snowflake-demo, cancel-in-progress: false`; `timeout-minutes: 15`; all actions pinned to SHAs; `snowflakedb/snowflake-actions` v3.5.3 with `use-oidc: true`, Snowflake CLI `3.36.0`.

## 4. Names that already exist vs. the proposal in TASK-008

| Item | In the repo today | TASK-008 proposal | Reconciliation |
|---|---|---|---|
| Database | placeholder `<DATABASE>` (README); value from `vars.SNOWFLAKE_DATABASE` | `CICD_DEMO` | Adopt proposal; set as Environment variable |
| Schema | placeholder `<DEMO_SCHEMA>` | `SQL_DEMO` | Adopt; must be unquoted identifier (validated) |
| Warehouse | placeholder | smallest | `CICD_DEMO_WH`, X-Small (see SECURITY-008 / PLAN-008) |
| Deploy role | placeholder `<DEPLOY_ROLE>` (one role for both) | `SQL_DEMO_DEPLOY` | Adopt. README uses one role for deploy and cleanup |
| Cleanup role | none | none (only a cleanup *user*) | **Gap:** see PLAN-008 §4.3 |
| Deploy user | `<DEPLOY_USER>` | `GHA_SQL_DEPLOY` | Adopt; bound to env `snowflake-demo` |
| Cleanup user | `<CLEANUP_USER>` | `GHA_SQL_CLEANUP` | Adopt; bound to env `snowflake-demo-cleanup` |
| Objects | `DEMO_SALES` (table), `DEMO_SALES_BY_UNIT` (view) | n/a | Marker comment `phdata-demo:snowflake-cd` |

No real names exist in the repo (the validator rejects `*.snowflakecomputing.com`). All names above are proposals until the owner approves them (READINESS-008).

## 5. Expected Snowflake resources

Created by an administrator (not by the workflow): role, grants, schema, service users. Created by the workflow: table `DEMO_SALES` and view `DEMO_SALES_BY_UNIT` only. The SQL contains no `USE`, `GRANT` or `CREATE DATABASE/SCHEMA/ROLE/USER` (enforced by `validate.py`).

## 6. Synthetic data and expected results (Confirmed in SQL)

`DEMO_SALES` (4 rows, merged on `reporting_period, business_unit`): 2025-01-01 Retail 100 / 12000.00; 2025-01-01 Wholesale 40 / 30000.00; 2025-02-01 Retail 120 / 14400.00; 2025-02-01 Wholesale 50 / 37500.00.
Expected `DEMO_SALES_BY_UNIT`: Retail 220 / 26400.00; Wholesale 90 / 67500.00. `verify.sql` also requires exactly 2 objects and exactly 4 rows.

## 7. OIDC assumptions in the repo (all Assumed; never executed)

- `CREATE USER ... TYPE = SERVICE ... WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com' SUBJECT = '<prefix>:environment:<name>')`, one user per environment (README §2).
- The action exports `SNOWFLAKE_AUTHENTICATOR=WORKLOAD_IDENTITY`, `SNOWFLAKE_WORKLOAD_IDENTITY_PROVIDER=OIDC`, `SNOWFLAKE_AUDIENCE`, `SNOWFLAKE_TOKEN` (workflow comment, from the action's documentation; not observed).
- The README does not mention `AUDIENCE_LIST`. Whether the default audience matches is unverified (SECURITY-008 §2).

## 8. Untested Snowflake Scripting blocks (Confirmed by `validate.py` docstring)

`validate.py` strips `EXECUTE IMMEDIATE $$ ... $$;` before parsing, so CI never parses them. Five blocks/constructs have never run:

1. `deploy.sql` ownership guard: `DECLARE ... EXCEPTION`, `SELECT COUNT(*) INTO :var FROM <db>.INFORMATION_SCHEMA.TABLES`, `RAISE`.
2. `verify.sql` block: three exceptions, two `SELECT ... INTO`, three `IF ... RAISE`.
3. `cleanup.sql` marker guard (same shape as 1).
4. Whether `snow sql` template substitution (`<% db %>`) works inside a `$$ ... $$` body. (`--enable-templating` defaults to `LEGACY, STANDARD` in 3.27.0, so `<% %>` is on by default; behavior inside `$$` is still unproven.)
5. Whether `snow sql -x` behaves as the workflow needs. **Corrected in the laboratory update:** locally, `snow sql --help` (CLI 3.27.0, not the pinned 3.36.0) shows `-x` is `--temporary-connection` (connection parameters from environment variables), **not** a single-transaction flag. That is the intended use here, since the connection comes from `SNOWFLAKE_*` env vars. Separately, `--single-transaction` exists and is not used; Snowflake DDL auto-commits, so a multi-statement deploy is not atomic. Re-check against 3.36.0 in the smoke test.

## 9. Review findings (the repo is not assumed correct)

| ID | Finding | Severity | Where |
|---|---|---|---|
| F1 | One role owns the objects and runs cleanup, so deploy/cleanup separation is identity + approval only, not privileges | Medium | README §2 |
| F2 | Ownership guard reads `INFORMATION_SCHEMA.TABLES`, which lists only objects the role can see. A foreign object the role has no privilege on is invisible, the guard passes, and `CREATE TABLE IF NOT EXISTS` silently no-ops (or fails). Safe in a fresh trial schema; do not rely on it elsewhere | Low (here) | deploy.sql, cleanup.sql |
| F3 | Marker is a mutable comment; anyone with ownership can set it. It is an accident guard, not an authorization control | Low | deploy/cleanup.sql |
| F4 | Environment gate cannot see the branch in the OIDC `sub` (environment subjects exclude the ref). Branch restriction rests on the job `if` plus the Environment deployment-branch policy | Medium | workflow |
| F5 | The existing starter Environments have `prevent_self_review: false`, a single reviewer who is also the repo owner, and `can_admins_bypass: true`. That is not an enforceable independent gate (§10) | High for the test repo | read-only API |
| F6 | `verify.sql` does not check `DEMO_SALES` cell values, only the row count and the aggregated view | Low | verify.sql |
| F7 | README states Environments need a paid plan on private repos; account plan not verifiable via API here | Info | README §3 |
| F8 | Workflow `permissions` is workflow-level; `id-token: write` is therefore granted to every step, including pinned third-party actions | Low | workflow |

## 10. Read-only GitHub discovery (starter repo `garaujo-phdata/github-enterprise-starter`)

Confirmed via `gh api` GET calls: repository is **public**, owned by a **personal user account** (`garaujo-phdata`, user id 296537102), repo id 1493004397; OIDC customization `use_immutable_subject: true`, `sub_claim_prefix: repo:garaujo-phdata@296537102/github-enterprise-starter@1493004397`; two Environments exist with required reviewer = the owner only, `prevent_self_review: false`, `can_admins_bypass: true`, custom branch policy on; branch protection on `main` requires 4 status checks and 0 approving reviews, `enforce_admins: false`; no rulesets. The account plan field was `null` (token lacks the scope), so the plan is **not verified**.
These are values of the *starter* repo. The validation repo does not exist; its values must be re-read after creation.

## 11. Local tooling observed

`snow` is installed locally (not run) and `actionlint` is installed. The skill's `render.py --platform snowflake --slug snowflake-cd-validation` was run into a scratch directory outside the repo to inspect the output (writes nothing in the repo).

## 12. Laboratory workflow review (added in the laboratory-exception update)

Reviewed `deploy-snowflake.yml`, the three SQL files and `validate.py` again. No change is *required* to start laboratory testing; items marked "propose" are separate follow-up changes, not made here.

| ID | Area | Observation | Action |
|---|---|---|---|
| R1 | OIDC | Audience value not known; WIF subject must come from a diagnosed claim | Diagnostic first (SECURITY-008 §3); no workflow change |
| R2 | OIDC | The workflow sets `--role` explicitly, so a wrong default role cannot apply silently | Keep |
| R3 | OIDC | `id-token: write` workflow-wide (F8) | Propose job-level scoping; optional |
| R4 | Scripting | Three `$$` blocks never run; one syntax/semantic slip fails the *first* deploy closed (no state change before the guard) | Expect and record; fix in a separate PR |
| R5 | Scripting | `verify.sql` checks the view, not `DEMO_SALES` values (F6) | Optional hardening |
| R6 | Cleanup | Guard + exact-name `DROP IF EXISTS` + typed confirmation: sound for a fresh schema. F2/F3 stay (guard sees visible objects only; marker is mutable) | Do not bypass; accept as lab limitation |
| R7 | Cleanup | Cleanup shares one role with deploy (F1) | Accept in lab (D6 option A) |
| R8 | Inputs | `confirm_cleanup` and `action` reach the shell through `env:`, not interpolated into the script, so no expression injection from inputs | Keep |
| R9 | Gate | Branch restriction = job `if` + Environment branch policy (F4) | Test with a non-main dispatch |
| R10 | Tooling | Local CLI 3.27.0 differs from the pinned 3.36.0; WIF support in the pinned version is unverified until the smoke test | Smoke test |
