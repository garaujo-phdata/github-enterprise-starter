# READINESS-008 — Prerequisites, blockers and owner decisions

Updated for the **laboratory approval exception** (SECURITY-008 §5.5). Two separate statuses:

| Scope | Status |
|---|---|
| **Isolated laboratory** (Snowflake SQL, dbt + Snowflake, Databricks) | **READY TO BEGIN PROVISIONING** after the owner's account confirmation and checkpoint approvals. No remaining *technical* blocker found in the repository. Open items are external accounts and owner decisions (§3–§4) |
| **Sobi corporate / production adoption** | **BLOCKED**: independent approval is waived in the lab and NOT validated (§6) |

Independent approval is **NOT validated**. The laboratory model is not production-ready and not Sobi-compliant.

## 1. Confirmed vs. assumed

| Item | Status | Source |
|---|---|---|
| Starter baseline `main` = `dd4cdef`; workflow, SQL, validator content | Confirmed | local files |
| Generated project differs from starter workflow only by paths/comment | Confirmed | scratch render + diff |
| Starter repo public, personal account, immutable-subject prefix | Confirmed | read-only `gh api` |
| Starter Environments: sole reviewer = owner, self-review allowed, admin bypass on | Confirmed (acceptable in lab only) | read-only `gh api` |
| `snow sql -x` = `--temporary-connection` (corrects an earlier mistaken note); `<% %>` templating on by default | Confirmed locally on CLI 3.27.0; pinned 3.36.0 unverified | `snow sql --help` |
| Validation repo owner/name/visibility | Not decided | D1, D4 |
| Account plan; whether Environments work on a private repo | Not verified | |
| WIF `CREATE USER` syntax, audience, trial availability | Assumed / unverified | Snowflake docs |
| Actual `sub` / `aud` values | Unverified | diagnostic |
| Snowflake Scripting blocks and `$$` templating | Never run | |
| Databricks federation, dbt-snowflake WIF login | Assumed / unverified | docs |

## 2. Technical blockers for the laboratory
None found in the repo. Expected-but-not-blocking risks: first deploy may fail on an untested scripting block (fails closed; fix in a separate PR); OIDC subject/audience mismatch (resolved by the diagnostic); WIF may be unavailable in a trial edition or the pinned CLI (surfaces in the auth smoke test).

## 3. External accounts and prerequisites (owner action)

| ID | Prerequisite | Who |
|---|---|---|
| P1 | Snowflake Trial account: **provided** (HRGAKIA-OQ17502, AWS_SA_EAST_1, ACCOUNTADMIN, Snowflake 10.44.101; details in CP-A-008 §0). Edition and trial limits still to record | Done by owner; edition TBD |
| P2 | GitHub owner/repo for validation (D1), visibility (D4) | Owner |
| P3 | Databricks workspace for the lab (type/plan unknown; a free tier may or may not support service-principal federation, **unverified**) | Owner |
| P4 | Databricks service principal + GitHub OIDC federation policy (audience must match `DATABRICKS_TOKEN_AUDIENCE`) | Owner |
| P5 | Local/CI tools per RUNBOOK §1 | Owner approves any install |

## 4. Owner decisions (remaining)

| ID | Decision | Recommendation |
|---|---|---|
| D1 | Repo owner and name(s). One repo per platform, or one repo with all three? | Three generated repos from the skill (the skill generates one platform per project); confirm |
| D2 | ~~Gate option~~ Resolved: laboratory exception, owner-controlled | Recorded |
| D3 | ~~Second reviewer~~ Waived for lab | Recorded |
| D4 | **Resolved: PRIVATE** (owner). Environment reviewer availability on private repos to be checked in CP-A | Recorded |
| D5 | Confirm the trial account identity | Required before any deploy |
| D6 | Privilege model: shared role (baseline) | Accept F1 |
| D7 | **Resolved:** `CICD_DEMO`, `SQL_DEMO`, `CICD_DEMO_WH` X-Small, quota 5 credits; role/user names as proposed | Recorded |
| D8 | Keep resources for the dbt and Databricks tests | Keep, if cost near zero |

## 4.1 CP-A
The exact CP-A plan is in [CP-A-008](CP-A-008.md). It is awaiting owner approval; blockers B-1 to B-4 are listed there (repo name/visibility/exposure/admin-bypass answers, visibility vs plan, local tools such as `sqlglot`, and plan approval).

## 5. Next steps to begin Snowflake Trial provisioning (exact)
1. ~~Owner creates the Snowflake Trial account~~ Done (see CP-A-008 §0); edition still to be recorded.
2. Owner confirms D1, D4, D5, D7 in writing.
3. Owner authorizes **CP-A** (generate with the skill → G1 approval → validate locally → G2 publish plan → create repo → confirm GitHub CI green → Environments with owner as reviewer, `main`-only branch policy → read back settings).
4. Run the non-state-changing branch test (non-`main` dispatch blocked).
5. Owner authorizes **CP-B**; an admin runs the preflight (all `SHOW` empty) and then the reviewed script in PLAN-008 §5.
6. Owner authorizes **CP-C**: run the claim diagnostic per Environment, then create users from the diagnosed subjects and set Environment variables.
7. **CP-D** auth smoke test, then CP-E onward. Full detail: [RUNBOOK-008](RUNBOOK-008.md), [CHECKLIST-008](CHECKLIST-008.md).

## 6. Controls required before Sobi corporate adoption (not satisfied by the lab)
1. Required reviewers on deploy **and** cleanup Environments who are independent of the person triggering, with **Prevent self-review ON** and **admin bypass OFF**.
2. A negative test demonstrating the gate (self-approval refused, unapproved run does not execute), with evidence.
3. Different approvers for cleanup than for deploy.
4. GitHub on the customer's plan/instance that supports it (Enterprise Cloud/Server): confirm OIDC issuer and subject format, Environments, action allow-list, SHA re-verification.
5. `main` protection or rulesets requiring PR review and checks, enforced for admins.
6. Least-privilege role separation for cleanup (F1), review of F2–F8, and a production-grade ownership/marker control.
7. Sobi-owned Snowflake/Databricks accounts with their security review, network/authentication policies, and approved naming.
8. A full independent review and a signed-off evidence record; promotion of `deployment_tested` only by a person.

## 7. Approvals required before execution (each separate)
CP-A repo and Environments · CP-B Snowflake resources · CP-C diagnostic, users, variables · CP-D smoke test · CP-E first deploy · CP-F redeploy · CP-G failure test · CP-H cleanup · CP-I teardown. For dbt and Databricks, the same pattern applies per CHECKLIST-008. Merging PR #10 is a separate owner action.

## 8. Out of scope here
Changes to workflows, SQL or the skill (findings in INVENTORY-008 §9 and §12 are proposals), merging, any provisioning.
