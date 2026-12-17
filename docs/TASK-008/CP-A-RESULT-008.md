# CP-A-RESULT-008 — Results of CP-A execution

Executed under the owner's CP-A authorization (`docs/008-task-exec-decision.md`). **Independent approval is NOT validated, and on this private repository no approval gate of any kind is enforced.** Static/CI validation only; nothing was run against Snowflake. Not production- or Sobi-ready.

| Item | Result |
|---|---|
| Repository | https://github.com/garaujo-phdata/snowflake-cd-validation (private; id 1500728130; owner id 296537102) |
| Commit SHA on `main` | `bff5e2918eddeb02f38de461665a4b8711cac942` |
| Skill / generation | `scaffold-cicd-project` `kit_version` 0.1.0; `.scaffold-validation.json` `overall: passed`; `sha256-tree-v1` = `d916321d4f70e07ad569f64fd5ed305e25dffa2318b68830c44600f2dd0020d3` |
| Local validation | structure, no-credentials, actionlint, ruff, `snowflake/ci/validate.py`: all passed. NOT VALIDATED: Snowflake Scripting blocks and SQL semantics |
| Tools | `sqlglot==30.40.0`, `pyyaml==6.0.4`, `ruff==0.17.7` (CI pins) installed in an isolated venv outside both repositories; nothing installed globally |
| GitHub CI | https://github.com/garaujo-phdata/snowflake-cd-validation/actions/runs/50067203801 : **success** (`snowflake-example-checks`), commit `bff5e29` |
| Contents check | 12 files; `no-credentials` passed; no secrets, variables, account identifiers or customer data in the repository (Environment variables 0, repository variables 0, secrets 0) |
| OIDC subject setting (reported, not a verified `sub`) | `use_immutable_subject: true`; `sub_claim_prefix: repo:garaujo-phdata@296537102/snowflake-cd-validation@1500728130` |

## Environments (read back)
`snowflake-demo` and `snowflake-demo-cleanup`: protection rule = `branch_policy` only; deployment branches = custom policy with a single `main` rule; `can_admins_bypass: true` (GitHub default; not changed); variables 0.

## Available approval protections
- **Required reviewers: NOT available.** Creating the rule returned HTTP 422: "Please ensure the billing plan supports the required reviewers protection rule." Confirmed for this private repo under this account's plan. No reviewer is configured. (The failed calls still created the two Environments, without rules; they were then configured with the branch policy.)
- Therefore **no approval gate is enforced**. Per the owner's fallback, controls are: manual `workflow_dispatch`, the job condition `github.ref == 'refs/heads/main'`, the `main`-only Environment branch policy, the fail-closed configuration check (no variables are set, so a dispatch on `main` stops before any OIDC or Snowflake step), the typed cleanup confirmation, and the SQL ownership/marker guards.
- `main` branch protection / rulesets: **not configured** (not within CP-A authorization; likely plan-limited on private repos, unverified). Anyone with write access can push to `main`.

## Branch restriction test
Dispatched `deploy-snowflake.yml` from throwaway branch `cp-a-branch-test` (run https://github.com/garaujo-phdata/snowflake-cd-validation/actions/runs/50070370773): conclusion `skipped`, job `run` skipped, 0 steps executed. No OIDC token requested, no Snowflake access. Branch deleted afterwards. A dispatch on `main` was deliberately not run. Environment-level branch enforcement was not separately exercised, since the job condition stops first. Approval-pause and self-approval tests: **N/A** (no reviewer gate exists).

## Outstanding for CP-B and CP-C
- CP-B: needs the separate CP-B authorization; record edition/trial limits; admin runs preflight then the reviewed SQL (database `CICD_DEMO`, schema `SQL_DEMO`, `CICD_DEMO_WH` X-Small, quota 5 credits).
- CP-C: needs CP-C authorization; the OIDC claim diagnostic must reach `main` by PR (`main` is unprotected, so the owner or anyone with write access could push directly); diagnosed subjects before creating users; then set the six Environment variables.
- Admin bypass remains on (owner decision).
- Branch protection on `main`: owner decision, plan permitting.
- PR #10 was not merged: see the final report.
