# READINESS-008 — Prerequisites, blockers and owner decisions

**Deployment readiness: BLOCKED.** Planning is complete and ready for owner review. Execution is not authorized.

## 1. Confirmed vs. assumed

| Item | Status | Source |
|---|---|---|
| Starter baseline `main` = `dd4cdef`; workflow, SQL, validator content | Confirmed | local files |
| Generated project differs from starter workflow only by paths/comment | Confirmed | scratch render + diff |
| Starter repo is public, personal-account, immutable-subject prefix | Confirmed | read-only `gh api` |
| Starter Environments allow self-review and admin bypass, single reviewer | Confirmed | read-only `gh api` |
| Validation repo owner/name/visibility | Not decided | D1, D2 |
| Account plan (Free/Pro/org) | Not verified | token scope |
| Private-repo Environment reviewers need a paid plan | Assumed (GitHub docs, repo README) | |
| WIF `CREATE USER` syntax, audience handling, trial availability | Assumed / unverified | Snowflake docs |
| Actual `sub` / `aud` values | Unverified | needs diagnostic |
| Snowflake Scripting blocks, `snow sql -x`, `<% %>` inside `$$` | Never run | |
| Trial limits (credits, duration, edition) | Not verified | |

## 2. Blockers

| ID | Blocker | Unblocked by |
|---|---|---|
| B1 | No enforceable independent approval gate exists or is proven (self-review allowed in starter; sole reviewer) | D2 + D3 + gate tests (RUNBOOK §5) |
| B2 | No second human reviewer named | D3 |
| B3 | No Snowflake Trial account (owner must create it personally) | D5 |
| B4 | `sub`/`aud` unverified | Diagnostic run after repo + Environments exist (CP-C) |
| B5 | Validation repo not created | D1, CP-A |

## 3. Owner decisions needed

| ID | Decision | Recommendation |
|---|---|---|
| D1 | Repo owner and exact name (`garaujo-phdata/snowflake-cd-validation`?) | Confirm or replace |
| D2 | Gate option: A (org/paid, private), B (public, synthetic only), C (external) | **B**, else A |
| D3 | Name the second reviewer(s), and a different cleanup reviewer if possible | Required |
| D4 | Accept public exposure of repo/owner IDs and the account identifier variable (if B) | Accept only with a dedicated trial account |
| D5 | Who creates the trial account; confirm it is neither Sobi's nor phData's | Gustavo or Ivan, personally |
| D6 | Deploy/cleanup privilege model: A shared role (baseline) or B separate cleanup role | A first, record F1 |
| D7 | Final names (`CICD_DEMO`, `SQL_DEMO`, `CICD_DEMO_WH`, `SQL_DEMO_DEPLOY`, `GHA_SQL_DEPLOY`, `GHA_SQL_CLEANUP`) and resource monitor quota | Approve proposals |
| D8 | Keep Snowflake resources after validation for TASK-009, or tear down | Keep, if cost is near zero |

## 4. Exact approvals required before execution (each is a separate new instruction)

1. Approve this plan and D1–D8.
2. **CP-A:** create the validation repo (G1 plan, G2 publish plan), configure Environments and branch protection.
3. **CP-B:** create the Snowflake Trial resources from the reviewed script.
4. **CP-C:** run the claim diagnostic, create service users with diagnosed subjects, set Environment variables.
5. **CP-D:** authentication-only smoke test.
6. **CP-E:** first deployment. **CP-F:** redeployment. **CP-G:** failure injection.
7. **CP-H:** cleanup (by a different approver than deployment if possible).
8. **CP-I:** teardown of Snowflake resources and/or the repo.
9. Separately, a person (not the skill) promoting `deployment_tested` in the manifest.

## 5. Out of scope here
dbt CD (TASK-009), Databricks, production environments, changes to the workflow, SQL or skill (the findings F1–F8 may become follow-up changes), merging this PR.
