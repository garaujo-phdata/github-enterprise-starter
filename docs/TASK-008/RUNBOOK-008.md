# RUNBOOK-008 — Future execution (NOT authorized by TASK-008)

> **Laboratory exception applies** (SECURITY-008 §5.5): independent second-reviewer tests are replaced by the owner-controlled model. Gate tests in step 5 become: branch restriction and a recorded *non-independent* approval pause. Independent approval is **NOT validated** and must be recorded as such in the evidence.

Every phase below needs its own explicit owner authorization **before** it starts ("checkpoint"). Approval of one phase never covers another. Stop at the first unexpected result and report; do not improvise fixes. Record each outcome in the evidence record ([EVIDENCE-TEMPLATE-008](EVIDENCE-TEMPLATE-008.md)).
Phase types: **R** read-only · **C** reversible configuration · **P** resource creation · **D** deployment · **X** destructive.
Commands are illustrative placeholders; none has been run.

| # | Step | Type | Checkpoint (owner authorizes) |
|---|---|---|---|
| 1 | Prerequisite verification | R | Not needed beyond this runbook being approved |
| 2 | Repository preparation | C | CP-A |
| 3 | Snowflake Trial provisioning | P | CP-B |
| 4 | OIDC federation setup | C/P | CP-C |
| 5 | GitHub Environment configuration + gate tests | C | CP-A (gate proven before CP-C) |
| 6 | Authentication-only smoke test | R-ish (login only) | CP-D |
| 7 | First SQL deployment | D | CP-E |
| 8 | Verify expected synthetic results | R | with CP-E |
| 9 | Repeat deployment (idempotency) | D | CP-F |
| 10 | Intentional failure and recovery | D (reversible) | CP-G |
| 11 | Approved cleanup | X | CP-H (separate approver) |
| 12 | Verify only expected objects removed | R | with CP-H |
| 13 | Final resource and cost review, teardown decision | R / X | CP-I for any teardown |

## 1. Prerequisite verification (R)
- Owner has resolved READINESS-008 decisions D1–D8; blockers B1–B4 closed.
- Confirm `main` of the starter is still `dd4cdef` or record the new SHA; skill `kit_version` recorded.
- Tools: `python3` ≥3.10, `actionlint`, `ruff`, `pytest`, `sqlglot`, `pyyaml`, `git`, `gh` authenticated as the confirmed owner. Install nothing without authorization.
- Confirm second reviewer identity and that they can log in.
- Re-read starter-independent facts: the account plan and chosen visibility.
Exit: all checked; otherwise STOP.

## 2. Repository preparation (C) — CP-A
1. `render.py --platform snowflake --slug <name> --out <DIR> --plan` → show plan (skill gate G1; owner approves).
2. Generate, then `validate_project.py --dir <DIR> --platform snowflake`; require `overall: passed`; save `.scaffold-validation.json` (tree hash = generation id).
3. `publish_repo.py plan` → owner approves exactly that plan → `execute`. Private by default; public only with the separate explicit approval and `--allow-public`.
4. Wait for GitHub CI (`snowflake-example-checks`) to pass; record run URL. Do not use the label "GitHub CI-validated" before this.
5. Read the repo's OIDC customization (`gh api repos/<o>/<r>/actions/oidc/customization/sub`) and record `use_immutable_subject`, `sub_claim_prefix`, owner id, repo id.
6. Protect `main` per SECURITY-008 §5.3 item 4.
Rollback: delete the empty test repository (owner only).

## 5. GitHub Environment configuration and gate proof (C) — CP-A
(Placed before OIDC because the Environment name is part of the subject and the gate must hold first.)
1. Create `snowflake-demo` and `snowflake-demo-cleanup`: required reviewers (second human; different for cleanup if possible), **Prevent self-review ON**, **admin bypass OFF**, deployment branch = `main`.
2. Read back via API and record the settings in the evidence.
3. **(Laboratory exception: tests (a)-(b) validate only the owner-approval pause, not independence; test (c), branch restriction, is still required.)** **Gate tests with no Snowflake variables set** (the workflow fails closed on missing variables): (a) dispatch from `main` as the owner → run waits; owner cannot approve; (b) reviewer rejects → run ends, nothing executed; (c) dispatch from a non-`main` branch → blocked. Cleanup Environment likewise.
4. If any test shows a bypass or self-approval → status BLOCKED; stop.
Rollback: delete Environments (reversible).

## 3. Snowflake Trial provisioning (P) — CP-B
Owner creates the trial account personally (not Sobi's, not phData's). Record edition, region, trial limits, and a non-sensitive account identifier. Admin executes the reviewed script from PLAN-008 §5: preflight (all `SHOW` empty), resource monitor, warehouse, database, schema, role + grants, then post-check `SHOW GRANTS`. Users are created in step 4 once subjects are known. Evidence: preflight output, post-check output.
Rollback: teardown SQL in PLAN-008 §5 (admin, destructive → needs CP-I).

## 4. OIDC federation setup (C/P) — CP-C
1. Run the claim diagnostic (SECURITY-008 §3) once per Environment, through the approved gate. Record `iss`, `aud`, `sub` (no token).
2. Compare to the planned `SUBJECT`/audience. Mismatch → STOP.
3. Create `GHA_SQL_DEPLOY` and `GHA_SQL_CLEANUP` with the **diagnosed** subjects; grant the role; confirm `DESCRIBE USER` shows the expected workload identity.
4. Set Environment **variables** in each Environment (not secrets): `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER` (that Environment's user), `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`.
5. Delete the diagnostic workflow via PR.
Rollback: `DROP USER`, remove variables.

## 6. Authentication-only smoke test (CP-D)
Use a throwaway one-step workflow or manual dispatch that only runs `snow sql -q "SELECT CURRENT_USER(), CURRENT_ROLE(), CURRENT_WAREHOUSE()"` with the same action and `--role`, behind the Environment gate. Expect the service user and role names to match; `CURRENT_ROLE` must equal `SQL_DEMO_DEPLOY`. Also confirm with the pinned CLI 3.36.0 that `-x` is `--temporary-connection` (env-var connection) as the workflow assumes, and that `<% db %>` substitution works inside `$$` blocks (a harmless read-only scripting block against `INFORMATION_SCHEMA`). Confirm in `LOGIN_HISTORY` that the login used WIF. Run the §6 identity negative tests (wrong subject, wrong role).

## 7. First SQL deployment (D) — CP-E
Dispatch `deploy` on `main`; reviewer approves. Expect: ownership guard passes (empty schema), table created, 4 rows merged, view created, `Verify` passes and prints Retail 220 / 26400.00, Wholesale 90 / 67500.00. Run summary shows status, commit, target. If a scripting block fails, record the exact error; this is a real finding (the blocks were never run). Do not edit the SQL in this task; open a fix PR in a new, authorized task.

## 8. Verification of expected results (R)
Admin, read-only: `SHOW TABLES/VIEWS IN SCHEMA` shows exactly the two objects with the marker comment; the view returns the expected rows; `QUERY_HISTORY` for `GHA_SQL_DEPLOY` shows only the expected statements, from the expected role.

## 9. Idempotency (D) — CP-F
Dispatch `deploy` again (new approval). Expect success, row count still 4, identical view result. Record both run URLs and row counts.

## 10. Intentional failure and safe recovery (D, reversible) — CP-G
One failure at a time, always restoring afterwards: (a) admin revokes `CREATE VIEW` → deploy must fail with a privilege error; restore the grant; redeploy passes. (b) Optionally an invalid-SQL branch is **not** deployable because CI blocks the merge; record that instead of forcing it. Never run cleanup as the recovery step.

## 11. Approved cleanup (X) — CP-H
Before: record `SHOW` output. Negative checks first: cleanup with wrong `confirm_cleanup` must fail at the config step; then a marker-missing test in a scratch state (SECURITY-008 #11/#12) must be refused. Then dispatch `cleanup` with `confirm_cleanup = SQL_DEMO`; the cleanup reviewers approve. Expect only `DEMO_SALES_BY_UNIT` and `DEMO_SALES` dropped; schema/database untouched.

## 12. Verify removal (R)
Admin `SHOW` shows no demo objects, schema and database still present, no other object changed. Compare with the pre-cleanup record.

## 13. Final resource and cost review
List warehouses, users, roles, monitors, credits used (`WAREHOUSE_METERING_HISTORY`, resource monitor state); confirm the warehouse is suspended. Owner decides whether to keep the environment for TASK-009 or tear down (CP-I, admin teardown SQL). Fill the evidence record, mark static vs. live validation, list outstanding limitations (F1–F8 status). Only a person promotes `deployment_tested` in the skill manifest, with the evidence in `note`; that is a separate PR.

## Global stop conditions
Any unexpected object, user, privilege, login or cost; any gate bypass; any token or credential visible in a log; any difference between observed and planned subject. Stop, preserve logs, report.
