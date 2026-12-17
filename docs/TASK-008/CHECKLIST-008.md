# CHECKLIST-008 — Laboratory execution checklists

Planning only; nothing here is authorized. `[OWNER]` = owner creates an external account or approves a state-changing operation. Every state-changing line needs its own checkpoint (READINESS-008 §7). Laboratory exception: independent approval is NOT validated; record that in every evidence record. Order: Snowflake SQL first (it proves the account, OIDC pattern and subjects), then dbt (reuses the account), then Databricks (independent).

## A. Snowflake SQL CD
1. [OWNER] Create the Snowflake Trial account; confirm account identity (D5).
2. [OWNER] CP-A: generate with the skill (G1), validate locally, publish repo (G2), CI green, Environments (owner reviewer, `main`-only), read back settings.
3. Branch test: non-`main` dispatch is blocked.
4. [OWNER] CP-B: preflight (empty `SHOW`), then PLAN-008 §5 SQL.
5. [OWNER] CP-C: claim diagnostic per Environment; create `GHA_SQL_DEPLOY`/`GHA_SQL_CLEANUP` from diagnosed subjects; set 6 Environment variables; delete the diagnostic.
6. [OWNER] CP-D: auth smoke test (user/role match, WIF in `LOGIN_HISTORY`, CLI 3.36.0 `-x` and `<% %>` inside `$$`).
7. [OWNER] CP-E deploy → verify (Retail 220/26400.00, Wholesale 90/67500.00). CP-F redeploy (4 rows, unchanged). CP-G revoke-and-restore failure test.
8. [OWNER] CP-H cleanup after negative checks (wrong confirmation, marker missing); confirm only the two objects dropped.
9. Evidence record; keep or tear down (D8).

## B. dbt + Snowflake CD (after A; TASK-009)
1. Reuses the trial account, `CICD_DEMO`, warehouse and monitor.
2. [OWNER] Generate the dbt project with the skill (`--platform dbt`), validate, publish repo, CI green (including dbt parse/compile checks it runs).
3. [OWNER] Admin SQL (new, to be written and reviewed in TASK-009): schema `DBT_DEMO`, role `DBT_DEMO_DEPLOY`, users e.g. `GHA_DBT_DEPLOY`/`GHA_DBT_CLEANUP`, grants limited to `DBT_DEMO`; no cross-grants with the SQL demo role.
4. [OWNER] Environments `dbt-demo`, `dbt-demo-cleanup`; claim diagnostic; users with diagnosed subjects; 6 variables.
5. Smoke test: dbt-snowflake workload-identity login via `profiles.yml` (never validated; pinned `dbt-core 1.12.8`, `dbt-snowflake 1.12.6`).
6. [OWNER] Deploy (`check_target_schema`, `dbt build`, verification tests), redeploy, failure test, cleanup (`cleanup_demo_objects`), evidence. dbt seeds/build/tests have never run.

## C. Databricks CD (independent of A and B)
1. [OWNER] Provide a Databricks workspace for the lab (type, plan, region, serverless job support unknown; verify) and confirm it is not a Sobi/phData workspace.
2. [OWNER] Create a service principal and a GitHub OIDC federation policy (issuer, subject from a diagnosed claim, audience = `DATABRICKS_TOKEN_AUDIENCE`).
3. [OWNER] Generate with the skill (`--platform databricks`), validate, publish, CI green; Environments `databricks-demo`, `databricks-demo-cleanup`; variables `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_TOKEN_AUDIENCE` (no secrets).
4. Smoke test: authenticated `bundle validate` (currently unverified), OIDC exchange.
5. [OWNER] Deploy, run the job, verify, redeploy, failure test, cleanup (`bundle destroy`, typed bundle name `phdata-databricks-cd-demo`), evidence.

## Which actions need the owner
Creating the Snowflake and Databricks accounts; creating repos; creating/changing Environments, variables and branch protection; any SQL or workspace change; running any workflow (deploy, cleanup, diagnostic); teardown; merging PR #10; promoting `deployment_tested` in the skill manifest.
