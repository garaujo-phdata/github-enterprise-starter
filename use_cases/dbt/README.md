# dbt CI/CD reference example

Educational example of **Git → Pull Request → dbt CI → Approved CD → Snowflake → Verification → Cleanup** with dbt Core, GitHub Actions and Snowflake. It builds one seed, one staging view and one aggregating table in a dedicated demo schema. Synthetic data only.

> **Status:** the files pass local and CI static checks, and `dbt parse`. `dbt seed`, `dbt build` and `dbt test` have **not** been run against Snowflake, and the deployment workflow has never run. The OIDC setup follows the official docs but is untested until it is.

| File | Purpose |
|---|---|
| `dbt_project.yml`, `profiles.yml` | Project and connection settings. The profile reads everything from environment variables and uses GitHub OIDC (no password, key or token is stored) |
| `requirements.txt` | Pinned `dbt-core` and `dbt-snowflake`. No dbt packages are used, so there is no `packages.yml` |
| `seeds/raw_sales.csv` | 4 fixed synthetic rows (the same data as the Snowflake example) |
| `models/staging/stg_sales.sql` | Staging view: typed and trimmed rows |
| `models/marts/sales_by_unit.sql` | Business aggregation table: transactions and revenue per business unit |
| `tests/` | Singular data tests. `assert_sales_by_unit_expected_results.sql` (tag `verify`) checks the deployed totals: Retail 220 / 26400.00, Wholesale 90 / 67500.00 |
| `macros/cleanup.sql` | `check_target_schema` (run before every deploy: refuses if a same-named object without the `phdata-demo:dbt-cd` comment exists, because `dbt build` would replace it) and `cleanup_demo_objects` (drops the three demo objects by name, all or nothing, only if they carry the comment). The comment is a safety check, not an access control |
| `ci/validate.py` | Static checks run on every PR (no Snowflake access) |
| `../../.github/workflows/deploy-dbt.yml` | Manual deploy / cleanup workflow |

## 1. What CI validates, and what it does not

Job `dbt-use-case-checks` runs without credentials:

| Validated offline | How |
|---|---|
| Project structure, YAML | `ci/validate.py` |
| Dependencies | `requirements.txt` pins exact versions, and the pinned `dbt-core` lies inside `require-dbt-version`; `packages.yml`, if added, must use exact versions |
| SQL and Jinja | `dbt parse` (Jinja, refs, YAML, test definitions) and a sqlglot syntax check of every model and test. A statement the parser does not understand is an error. This does not prove Snowflake semantics |
| Expected results | `ci/validate.py` recomputes the totals from the seed CSV and compares them with the verification test |
| Credential handling | The profile must read everything from `env_var`, and use workload identity; no password, key or account host may be committed |
| Workflow security | Deploy workflow: `workflow_dispatch` only, `main` only, least-privilege permissions, SHAs pinned, no secrets, no expression injection, separate Environments. `actionlint` for syntax |

**Not validated by CI** (it needs an authenticated Snowflake connection): `dbt seed`, `dbt build`, `dbt test`, and the verification test. The CI job summary says so on every run. Parsing the project locally is not warehouse validation.

## 2. Architecture

`workflow_dispatch` (main only) → GitHub Environment approval → OIDC token (Snowflake's GitHub Action) → `dbt build --exclude tag:verify` (seed, models and data tests in dependency order) → `dbt test --select tag:verify` (expected results). Any failure fails the run. The job summary records status, commit SHA and target. Cleanup is a separate run with its own Environment and a typed confirmation. Nothing deploys on push or PR.

Runs are repeatable: seeds are reloaded, the view and table are rebuilt from version-controlled SQL, and nothing depends on earlier state. The target is configured only through Environment variables (`SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER`, `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`). There is no production environment.

## 3. Snowflake prerequisites (done by an administrator, not by the workflow)

Same pattern as the [Snowflake example](../snowflake/README.md#2-snowflake-prerequisites-done-by-an-administrator-not-by-the-workflow); names are placeholders. One service user per GitHub Environment (`dbt-demo`, `dbt-demo-cleanup`), whose `WORKLOAD_IDENTITY` subject must equal the real `sub` claim of the GitHub token. Confirm the claim with a throwaway job before creating the users; never guess it.

```sql
-- Run once by an admin. Do not commit real account details.
CREATE ROLE IF NOT EXISTS <DEPLOY_ROLE>;
GRANT USAGE ON WAREHOUSE <WAREHOUSE> TO ROLE <DEPLOY_ROLE>;
GRANT USAGE ON DATABASE <DATABASE> TO ROLE <DEPLOY_ROLE>;
CREATE SCHEMA IF NOT EXISTS <DATABASE>.<DEMO_SCHEMA>;   -- dedicated to this demo
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA <DATABASE>.<DEMO_SCHEMA> TO ROLE <DEPLOY_ROLE>;
-- CREATE USER ... TYPE = SERVICE WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com'
--   SUBJECT = '<SUBJECT_PREFIX>:environment:dbt-demo')   (and one for dbt-demo-cleanup)
```

dbt-snowflake supports `authenticator: workload_identity` with `workload_identity_provider: OIDC` and a `token`. `snowflakedb/snowflake-actions` (with `use-oidc: true`) mints the GitHub token, masks it in the log and exports it as `SNOWFLAKE_TOKEN`; a workflow step republishes it as `DBT_ENV_SECRET_SNOWFLAKE_TOKEN`, the prefix dbt scrubs from its own logs, and `profiles.yml` reads it from there. The token is short-lived, so the profile uses one thread and one connection at a time; a run longer than the token's lifetime would fail when it reconnects. This combination has not been run end to end.

## 4. GitHub setup (manual; the workflow cannot create these)

1. Create Environments `dbt-demo` and `dbt-demo-cleanup` with **required reviewers** (different people for cleanup if possible) and deployment branches limited to `main`.
2. In each Environment add **variables** (not secrets): `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER` (that Environment's own service user), `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`. The workflow fails if any is missing.
3. Protect `main` (PR, required checks `lint-and-test`, `snowflake-example-checks`, `databricks-example-checks`, `dbt-use-case-checks`). Consider "Prevent self-review" on the Environments.

## 5. Run a real PR build in an isolated schema (after authentication is configured)

CI above never touches Snowflake. Once an administrator has provided a non-production database, warehouse, role and a service identity that may create objects in a throwaway schema, a PR build runs the same commands against that schema, so it cannot disturb the demo schema:

```bash
export SNOWFLAKE_ACCOUNT=... SNOWFLAKE_USER=... SNOWFLAKE_ROLE=... SNOWFLAKE_WAREHOUSE=... SNOWFLAKE_DATABASE=...
export SNOWFLAKE_SCHEMA=PR_123            # one schema per pull request
export SNOWFLAKE_TOKEN=...                # OIDC token from your CI, or the authenticator your admin approved
pip install -r requirements.txt
dbt build --exclude tag:verify && dbt test --select tag:verify
dbt run-operation cleanup_demo_objects    # then ask the admin to drop the schema
```

In GitHub Actions that is a job with `id-token: write`, an Environment limited to non-production, and a schema name derived from the PR number. It is deliberately not part of this starter: it needs credentials and an approved target. Keep it manual or Environment-gated; never run it for pull requests from forks.

## 6. Deploy, verify, clean up

- **Deploy:** after merge, **Actions → Deploy dbt demo → Run workflow** on `main`, action `deploy`. A reviewer approves the Environment gate.
- **Verify:** the `Verify expected results` step fails the run if the totals differ from the expected values above.
- **Cleanup:** run the workflow with action `cleanup` and `confirm_cleanup` equal to the schema name; the `dbt-demo-cleanup` reviewers approve. Only `RAW_SALES`, `STG_SALES` and `SALES_BY_UNIT` are dropped, and only if they carry the `phdata-demo:dbt-cd` comment. The schema and database are left to the admin. Cleanup never runs automatically.

## 7. Adapt to an existing customer project

Replace the models, seeds and tests with the project's, keep the pinned requirements, keep `profiles.yml` environment-driven, and keep a real expected-results check after deployment. Keep the Environment gates, pinned actions, least-privilege role and the main-only rule. If you add dbt packages, pin them to exact versions in `packages.yml` and add a `dbt deps` step. Widen the cleanup macro's object list only by exact name.
