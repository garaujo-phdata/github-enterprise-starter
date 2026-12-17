# PLAN-008 — Snowflake CD: architecture and execution sequence

**Status: PLAN ONLY. Nothing in this document is authorized for execution.** No Snowflake account, GitHub repository, Environment, secret, variable or OIDC configuration was created or changed. All SQL/YAML below is a non-executable planning artifact for a future, separately authorized task.
Related: [INVENTORY-008](INVENTORY-008.md) · [SECURITY-008](SECURITY-008.md) · [RUNBOOK-008](RUNBOOK-008.md) · [EVIDENCE-TEMPLATE-008](EVIDENCE-TEMPLATE-008.md) · [READINESS-008](READINESS-008.md)

## 1. Goal and approved decisions

Validate end to end, once, with synthetic data only:
`GitHub Actions → OIDC → Snowflake Trial → SQL deploy → verify → redeploy → cleanup`.

Approved (TASK-008): (1) dedicated test repository separate from the starter; (2) enforceable approval gate before deploy and cleanup; (3) deliverable to Ivan = validated starter kit, CoCo Skill, docs, evidence; (4) no dependency on Sobi's GitHub Enterprise; (5) no use of Sobi's or phData's Snowflake accounts.

**Overall readiness:** *Laboratory:* READY TO BEGIN PROVISIONING once the owner confirms the account and approves the checkpoints (the independent-approval requirement is waived for the laboratory only; SECURITY-008 §5.5). *Sobi / corporate / production:* **BLOCKED** until independent approval is implemented and tested (READINESS-008 §6). Planning is complete; execution is not authorized.

## 1.1 Laboratory exception
The second-independent-reviewer requirement is waived for the isolated laboratory only, by owner decision. Independent approval is **NOT validated** by this plan and the laboratory model must never be presented as production-ready or Sobi-compliant. The Snowflake SQL, dbt and Databricks laboratory checklists are in [CHECKLIST-008](CHECKLIST-008.md).

Trial account facts (as reported by the owner) and the exact CP-A plan: [CP-A-008](CP-A-008.md).

## 2. Dedicated test repository

Proposed (unconfirmed): `garaujo-phdata/snowflake-cd-validation`. Owner and name must be confirmed before creation. Visibility is decided by the approval-gate choice (SECURITY-008 §5).

Method (all later-task steps; nothing is done now):
1. **Generate** with the current skill, not by hand: `render.py --platform snowflake --slug snowflake-cd-validation --out DIR` (plan with `--plan` first; G1 approval).
2. **Validate locally**: `validate_project.py --dir DIR --platform snowflake`; keep `.scaffold-validation.json` (tree hash `sha256-tree-v1` = generation identifier; `kit_version` 0.1.0).
3. **Publish** via the skill's G2 `publish_repo.py plan` then `execute`, after explicit approval of that plan. Default private; public needs `--allow-public` and a separate approval.
4. **Confirm GitHub CI passes** in the new repo (`snowflake-example-checks`). Only then may the label "Generated project GitHub CI-validated" be used.
5. **Configure** Environments, variables, OIDC federation (G3, manual, owner-approved).
6. **Execute CD tests** (G4) in a later task per RUNBOOK-008.

### Starter vs. generated workflow (Confirmed by rendering into a scratch directory and diffing)

The generated `deploy-snowflake.yml` is identical to the starter's except: the header comment (`use_cases/snowflake` → `snowflake`) and the three `working-directory:` values (`use_cases/snowflake` → `snowflake`). Environment names, variables, permissions, pins and gating are unchanged.
Other generated differences: files live under `snowflake/` instead of `use_cases/snowflake/`; `validate.py` is rewritten (`parents[3]`→`parents[2]`, paths); `ci.yml` is `ci-header.yml` plus the single job `snowflake-example-checks` (no `lint-and-test`, so the README's required-check list drops to that one job); `docs/NEXT-STEPS.md` is added; `.github/CODEOWNERS` only if `--owner-team` is given. No skill directory or other platforms are included.

## 3. Snowflake Trial architecture (proposal)

One account, one database, one schema, one warehouse, one role, two service users. Trial account: independent, owned by the validation owner. Trial limits (duration, credit amount, edition, region) are **not verified** here; record them at provisioning.

| Resource | Proposed name | Notes |
|---|---|---|
| Database | `CICD_DEMO` | Admin-owned. Holds only demo schemas (`SQL_DEMO` now; `DBT_DEMO` for TASK-009) |
| Schema | `SQL_DEMO` | Admin-owned, dedicated to this demo |
| Warehouse | `CICD_DEMO_WH` | X-Small, `AUTO_SUSPEND = 60`, `AUTO_RESUME`, `INITIALLY_SUSPENDED`, attached to a resource monitor |
| Resource monitor | `CICD_DEMO_RM` | Small credit quota with suspend actions (quota value is an owner decision) |
| Deploy/cleanup role | `SQL_DEMO_DEPLOY` | Object-creating role (see §4.3) |
| Deploy service user | `GHA_SQL_DEPLOY` | `TYPE = SERVICE`, WIF subject = environment `snowflake-demo` |
| Cleanup service user | `GHA_SQL_CLEANUP` | `TYPE = SERVICE`, WIF subject = environment `snowflake-demo-cleanup` |

### 3.1 Administrator privileges (one-time, by the account owner, outside CI)

Least admin role per statement: `SYSADMIN` for warehouse/database/schema; `USERADMIN` for roles and users; `SECURITYADMIN` for grants on roles; `ACCOUNTADMIN` only for the resource monitor and any account-level policy. No admin credential is ever stored in GitHub.

### 3.2 Grants (least privilege)

`SQL_DEMO_DEPLOY` holds only: `USAGE` on warehouse; `USAGE` on database; `USAGE, CREATE TABLE, CREATE VIEW` on schema. Nothing on other schemas, no `CREATE SCHEMA`, no account-level privilege, no `MONITOR`/`MANAGE GRANTS`. Objects it creates are owned by it.

### 3.3 Service-user requirements

`TYPE = SERVICE` (no password, no MFA, no key); `DEFAULT_ROLE = SQL_DEMO_DEPLOY`; `DEFAULT_WAREHOUSE` set; `WORKLOAD_IDENTITY` with issuer `https://token.actions.githubusercontent.com`, a subject that is **verified** (SECURITY-008 §3), and an explicit audience decision. The workflow also passes `--role`, so a wrong default role cannot silently apply. Optionally an authentication policy restricting these users to workload identity (allowed value to be confirmed in docs).

### 3.4 Isolation and cost controls

Dedicated trial account, dedicated database, no shared objects. Names carry the `CICD_DEMO` prefix. Warehouse suspends after 60 s; resource monitor suspends at quota; no schedule, task, pipe or dynamic table is created. Final cost review is RUNBOOK step 13. Cleanup expectation: the workflow drops only the two demo objects; the admin removes schema, database, warehouse, users, role, monitor at the end of validation (or the trial is left to lapse by owner decision). Idle cost should be near zero; confirm in the usage view during step 13.

## 4. Design decisions and gaps

### 4.1 Reconciliation with existing code
All proposed names fit the existing workflow without changing it: they are supplied as Environment variables (`SNOWFLAKE_*`). Environment names stay `snowflake-demo` and `snowflake-demo-cleanup`.

### 4.2 Separate deploy and cleanup
Separated by **identity** (two service users, two subjects) and **approval** (two Environments, ideally different reviewers). Not separated by privilege (F1).

### 4.3 Privilege separation: options (owner decision D6)
- **A (baseline, no code change):** both users get `SQL_DEMO_DEPLOY`. Cleanup can do whatever deploy can in that schema. Simple, matches the repo.
- **B (hardening, needs validation):** a `SQL_DEMO_CLEANUP` role, supplied through the cleanup Environment's `SNOWFLAKE_ROLE`, that can drop but not create. Drop requires ownership, so this needs an ownership design (for example the cleanup role inheriting object ownership via role hierarchy, or `GRANT OWNERSHIP` after deploy) that `deploy.sql` cannot do today (`validate.py` forbids `GRANT`). It would change SQL or add an admin step, so it is out of scope for TASK-008 and unverified.
Recommendation: run A first, record F1 as a known limitation, evaluate B only if the owner requires it.

### 4.4 Known gaps carried into execution
F2–F8 in INVENTORY-008 §9. Each has a test or an explicit limitation entry in the evidence record.

## 5. Planning SQL (NON-EXECUTABLE; parameterized)

Placeholders in `<ANGLE_BRACKETS>` must be supplied by the owner. Syntax follows the Snowflake docs referenced by the repo README and is **unverified until reviewed against current docs and run in the authorized task**. Do not paste into a worksheet as-is.

```sql
-- PLANNING ONLY - DO NOT EXECUTE IN TASK-008
-- Params: <DB>=CICD_DEMO <SCHEMA>=SQL_DEMO <WH>=CICD_DEMO_WH <RM>=CICD_DEMO_RM <ROLE>=SQL_DEMO_DEPLOY
--         <DEPLOY_USER>=GHA_SQL_DEPLOY <CLEANUP_USER>=GHA_SQL_CLEANUP
--         <SUBJECT_DEPLOY>, <SUBJECT_CLEANUP> = VERIFIED sub claims (never guessed) ; <AUDIENCE> = verified aud
--         <CREDIT_QUOTA> = owner-approved number

-- 0. Preflight (read-only, run first)
SELECT CURRENT_ACCOUNT(), CURRENT_REGION(), CURRENT_ROLE();
SHOW DATABASES LIKE '<DB>';  SHOW ROLES LIKE '<ROLE>';  SHOW USERS LIKE 'GHA_SQL_%';
-- Expect: all three SHOW commands return zero rows. Any row => STOP (name collision).

-- 1. Cost guard (ACCOUNTADMIN)
CREATE RESOURCE MONITOR <RM> WITH CREDIT_QUOTA = <CREDIT_QUOTA>
  TRIGGERS ON 80 PERCENT DO NOTIFY ON 100 PERCENT DO SUSPEND;

-- 2. Compute and containers (SYSADMIN)
CREATE WAREHOUSE <WH> WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE RESOURCE_MONITOR = <RM> COMMENT = 'phdata-demo:snowflake-cd';
CREATE DATABASE <DB> COMMENT = 'phdata-demo:snowflake-cd';
CREATE SCHEMA <DB>.<SCHEMA> COMMENT = 'phdata-demo:snowflake-cd';

-- 3. Role and grants (USERADMIN / SECURITYADMIN)
CREATE ROLE <ROLE> COMMENT = 'phdata-demo:snowflake-cd';
GRANT USAGE ON WAREHOUSE <WH> TO ROLE <ROLE>;
GRANT USAGE ON DATABASE <DB> TO ROLE <ROLE>;
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA <DB>.<SCHEMA> TO ROLE <ROLE>;

-- 4. Service users (USERADMIN). One per environment: ISSUER+SUBJECT must be unique in the account.
CREATE USER <DEPLOY_USER> TYPE = SERVICE DEFAULT_ROLE = <ROLE> DEFAULT_WAREHOUSE = <WH>
  WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com'
                       SUBJECT = '<SUBJECT_DEPLOY>')   -- + audience setting if the docs require it
  COMMENT = 'phdata-demo:snowflake-cd';
CREATE USER <CLEANUP_USER> TYPE = SERVICE DEFAULT_ROLE = <ROLE> DEFAULT_WAREHOUSE = <WH>
  WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com'
                       SUBJECT = '<SUBJECT_CLEANUP>')
  COMMENT = 'phdata-demo:snowflake-cd';
GRANT ROLE <ROLE> TO USER <DEPLOY_USER>;
GRANT ROLE <ROLE> TO USER <CLEANUP_USER>;

-- 5. Post-check (read-only): expected = 1 role, 2 users, grants exactly as above, nothing else.
SHOW GRANTS TO ROLE <ROLE>;  SHOW GRANTS TO USER <DEPLOY_USER>;  SHOW GRANTS TO USER <CLEANUP_USER>;
```

Teardown (admin, after validation; destructive, separate authorization):
```sql
-- PLANNING ONLY - DO NOT EXECUTE IN TASK-008
DROP USER <DEPLOY_USER>; DROP USER <CLEANUP_USER>; DROP ROLE <ROLE>;
DROP SCHEMA <DB>.<SCHEMA>; DROP DATABASE <DB>;   -- only after confirming SHOW shows only demo objects
DROP WAREHOUSE <WH>; DROP RESOURCE MONITOR <RM>;
```

Verification queries after a deploy (run by the admin, read-only): `SHOW TABLES/VIEWS IN SCHEMA <DB>.<SCHEMA>` (expect exactly `DEMO_SALES`, `DEMO_SALES_BY_UNIT`), `SELECT * FROM <DB>.<SCHEMA>.DEMO_SALES_BY_UNIT ORDER BY 1` (expect Retail 220/26400.00, Wholesale 90/67500.00), and `LOGIN_HISTORY`/`QUERY_HISTORY` filtered to the two service users.

## 6. Execution sequence

Summary of RUNBOOK-008, each phase gated by its own owner authorization: read-only checks → reversible config (repo, Environments) → resource creation (Snowflake) → OIDC federation → auth-only smoke test → deploy → verify → redeploy → failure test with recovery → cleanup → post-cleanup verification → cost review.

## 7. Future dbt reuse (TASK-009; planning only)

Reusable: the trial account, `CICD_DEMO` database, warehouse and resource monitor, the OIDC/WIF pattern, the verified `sub` format and prefix, the approval-gate configuration pattern, and the evidence template. The dbt workflow already uses the same six `SNOWFLAKE_*` variables, CLI `3.36.0` action pin, and parallel environment names `dbt-demo` / `dbt-demo-cleanup` (Confirmed in `deploy-dbt.yml`; dbt pins `dbt-core==1.12.8`, `dbt-snowflake==1.12.6`).
Isolation required: separate schema (`DBT_DEMO`), separate role (`DBT_DEMO_DEPLOY`), separate service users (e.g. `GHA_DBT_DEPLOY`, `GHA_DBT_CLEANUP`) with their own subjects, separate Environments (`dbt-demo`, `dbt-demo-cleanup`) with their own reviewers, and a cleanup scope that can only touch `DBT_DEMO` objects. No grant from the SQL demo role to the dbt role or vice versa. dbt uses a different login path (dbt-snowflake workload identity) that TASK-008 does not validate. Not implemented here.
