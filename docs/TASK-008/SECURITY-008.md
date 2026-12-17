# SECURITY-008 — OIDC, permissions, approval gate, failure scenarios

**Planning only.** No federation, token request, Environment, reviewer, ruleset or branch-protection change is authorized in TASK-008. Items are marked **Confirmed** (read in this task), **Assumed** (docs/reasoning), or **Unverified** (must be proven in a later authorized run).

## 1. Authentication path

GitHub Actions job (`id-token: write`) → GitHub OIDC token → `snowflakedb/snowflake-actions` v3.5.3 (`use-oidc: true`) exports `SNOWFLAKE_AUTHENTICATOR=WORKLOAD_IDENTITY`, `SNOWFLAKE_WORKLOAD_IDENTITY_PROVIDER=OIDC`, `SNOWFLAKE_AUDIENCE`, `SNOWFLAKE_TOKEN` → Snowflake CLI 3.36.0 `snow sql` → Snowflake workload identity federation matches issuer + subject (+ audience) to a service user → session with `--role`. (Assumed, from the workflow comment and README; never observed.)

## 2. Token claims and Snowflake configuration

| Item | Value | Status |
|---|---|---|
| Issuer (`iss`) | `https://token.actions.githubusercontent.com` | Assumed (github.com). Differs on GHES / data-residency tenants |
| Audience (`aud`) | whatever `SNOWFLAKE_AUDIENCE` holds | **Unverified.** The README sets no `AUDIENCE_LIST`; the earlier diagnostic draft used `snowflakecomputing.com` as an assumption. Determine the value the action requests and what Snowflake expects, then set it explicitly if the docs allow |
| Subject (`sub`), environment job | `<prefix>:environment:<env-name>` | Assumed shape; exact string **Unverified** |
| Prefix, classic | `repo:<owner>/<repo>` | Assumed |
| Prefix, immutable | `repo:<owner>@<owner-id>/<repo>@<repo-id>` | Confirmed for the *starter* repo only (`use_immutable_subject: true`, `repo:garaujo-phdata@296537102/github-enterprise-starter@1493004397`). The new repo's setting must be read after creation |
| Snowflake side | service user with `WORKLOAD_IDENTITY = (TYPE=OIDC ISSUER=… SUBJECT=…)` | Assumed from docs; syntax unverified |

Rules:
- The `SUBJECT` is copied only from a **diagnosed** claim (§3), never composed by hand or reused from the starter repo.
- Prefer the immutable form (survives rename/transfer). Record which form is live, and that a repo rename or transfer, a change of the OIDC customization, or a new owner/repo ID invalidates the subject and the users.
- One service user per Environment: ISSUER+SUBJECT must be unique in the account.
- The subject names the environment, so a job on another environment or repository gets a different `sub` and must be rejected by Snowflake (tested in §6).
- Environment subjects carry **no branch**. Branch restriction therefore depends on the job `if: github.ref == 'refs/heads/main'` plus the Environment deployment-branch policy; Snowflake cannot enforce it (F4). Optional hardening (customizing the `sub` template to include the ref, or pinning `job_workflow_ref`) is **Unverified** and would change the claim format.

Compatibility to record at execution: Snowflake CLI 3.36.0 and action v3.5.3 support workload identity federation (**Unverified**; confirm in the authentication-only test), a Snowflake edition/region where WIF for service users is available (Unverified for the trial), runner `ubuntu-latest`.

## 3. Safe diagnostic for the real `sub` and `aud` (future, authorized run)

Purpose: learn the true claims **without** exposing the raw token and without contacting Snowflake. Proposed design (non-executable; adapted from the earlier draft on branch `diag/oidc-subject-claim`, which this task did not run):

```yaml
# PLANNING ONLY - NOT A WORKFLOW FILE YET. Would live in the validation repo, deleted after use.
on: { workflow_dispatch: { inputs: { environment: { type: choice, options: [snowflake-demo, snowflake-demo-cleanup] } } } }
permissions: { contents: none, id-token: write }
jobs:
  claims:
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    timeout-minutes: 5
    environment: ${{ inputs.environment }}      # same gate as the real run
    steps:
      - name: Print allow-listed claims only
        run: |
          set -euo pipefail
          resp=$(curl -sS --fail -H "Authorization: Bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=$AUD")
          jwt=$(jq -r .value <<<"$resp"); echo "::add-mask::$jwt"   # mask before anything else
          # decode the payload in memory; print ONLY: iss, aud, sub, repository, repository_owner, environment, ref, job_workflow_ref
```
Safeguards: no third-party action; token never written to a file, step output, summary or artifact; `add-mask` before decoding; allow-list `jq` filter (never print the whole payload, header or signature); no `set -x`; token request URL/bearer not echoed; short timeout; runs only on `main` behind the same Environment approval; the file is removed in a follow-up PR. Audience for the diagnostic is whatever the Snowflake docs require (to be confirmed), to learn how `aud` is shaped, not to authenticate.
Pass criteria: the printed `sub` for each Environment equals the string planned for `SUBJECT`; `iss` matches; `aud` matches the Snowflake configuration. Any mismatch → stop; do not create or edit users.

## 4. Workflow permissions

Current (Confirmed): workflow-level `contents: read`, `id-token: write`; `validate.py` pins this exact set. Finding F8: `id-token: write` applies to every step. Hardening for a future change (not made here): scope it to the job and keep third-party actions SHA-pinned (already done). Checkout uses `persist-credentials: false` (Confirmed).

## 5. Mandatory approval gate

**Requirement:** required reviewers before deploy and before cleanup; deployment only from `main`; no unintended self-approval; separate Environments for deploy and cleanup. A README warning, a manual dispatch or an out-of-band instruction does **not** count.

### 5.1 What is verified today (starter repo, read-only API)
Repo is **public** on a **personal account**. Both Environments exist with a branch policy and a required-reviewer rule, but the only reviewer is the owner, `prevent_self_review` is **false** and `can_admins_bypass` is **true**. So the person who triggers a run can approve it, and an admin can bypass. This is a **control that exists but is not an independent gate**. The new repo does not exist, so its gate is unverified. Account plan: not verifiable (API returned `null`; token lacks the scope).

### 5.2 Documented platform rules (Assumed; confirm in the repo's Settings before relying on them)
Environment required reviewers are available on public repositories on all plans; on private repositories they require a paid plan (Pro/Team/Enterprise per GitHub docs, as the repo README states). Up to six reviewers, users or teams; "Prevent self-review" and "Allow administrators to bypass" are Environment settings; deployment branch policy is per Environment. Teams as reviewers need an organization.

### 5.3 Viable options

| | A. Org / paid plan, private repo | B. Public repo, synthetic only, explicit approval | C. External approval |
|---|---|---|---|
| Enforcement | Environment reviewers inside GitHub | Environment reviewers inside GitHub | Outside GitHub (change system, chat bot) |
| Independence | Needs a second human reviewer | Needs a second human reviewer | Depends on the tool |
| Cost | Plan/seat cost (**amount unverified**; owner decision) | None for GitHub; no private data may exist | Tool + integration work; must block the pipeline itself |
| Exposure | Private | Code, Environment names, repo/owner IDs and run logs are public; fine if everything is synthetic | Depends |
| Fit with current CI/CD | Direct | Direct (the starter is already public) | Would require changing the workflow, out of scope |
| Verdict | Viable if an org/plan exists | **Viable, recommended path** (lowest cost and effort) | Not recommended now; reconsider only if neither A nor B is acceptable |

**Recommendation: B**, provided the owner explicitly approves a public repository with synthetic content only. Otherwise A. Both need the same exact prerequisites:
1. A **second human** with write access to the repo, named by the owner, as required reviewer for each Environment (a personal-account repo needs them as a collaborator). With a single account, "Prevent self-review" would block every run, and without it the gate is self-approval. A solo setup is therefore **not** an enforceable gate.
2. Environments `snowflake-demo` and `snowflake-demo-cleanup`, each with required reviewers, **Prevent self-review ON**, **Allow administrators to bypass OFF**, and deployment branches limited to `main` (`custom_branch_policies` with a `main` rule, or protected branches).
3. Preferably different reviewers for cleanup.
4. `main` protected: PR + required check `snowflake-example-checks`; consider also requiring one approving review and enforcing for admins (the starter has 0 required approvals and `enforce_admins: false`).
5. Verified by a **negative test** before any Snowflake step: trigger a run as the owner and confirm it waits and cannot be self-approved; trigger from a non-`main` branch and confirm it is rejected (RUNBOOK step 5).

**Status: BLOCKED.** An enforceable gate cannot be called available until (a) the owner picks A or B, (b) a second reviewer is named, and (c) the negative tests pass. Until then no deployment or cleanup may be run.

## 6. Failure scenarios and the tests that prove each control (fail closed)

Each row becomes a test in RUNBOOK-008 and a result in the evidence record. "Expected" must be observed, not assumed.

| # | Scenario | Expected behavior | How to prove |
|---|---|---|---|
| 1 | Wrong OIDC subject | Snowflake rejects login; job fails before any SQL; no object changes | Temporarily bind a throwaway user to a wrong subject (or use the cleanup Environment with the deploy user); expect auth error |
| 2 | Wrong repo or environment | Different `sub` → login rejected | Run from a second scratch repo/Environment only if owner approves; else use #1 as proxy and record the limitation |
| 3 | Unauthorized branch | Job skipped by `if`, and Environment branch policy blocks | Dispatch from a non-`main` branch; expect no job/blocked |
| 4 | Missing approval | Run stays "waiting"; nothing executes; rejection ends the run | Dispatch and reject; check no Snowflake query history |
| 5 | Self-approval | Approval refused for the triggering user | Owner triggers and tries to approve |
| 6 | Incorrect Snowflake role | `snow sql --role` fails if the role is not granted | Set `SNOWFLAKE_ROLE` to an ungranted role in a scratch variable; expect error |
| 7 | Missing grants | Specific `insufficient privileges` error; step fails; no partial change beyond completed DDL | Revoke `CREATE VIEW` temporarily (admin, reversible), deploy, expect failure, restore |
| 8 | Invalid SQL | Nonzero exit; PR CI should catch most before merge | Static: syntax error caught by `validate.py`. Server: a scripting-block error reaches Snowflake and fails the step |
| 9 | Partial deployment failure | Run fails red; re-running converges (merge/replace are idempotent); no cleanup runs automatically | Fail the view creation after the table exists; recover by re-run |
| 10 | Repeated deployment | Succeeds; row count stays 4; view unchanged; verify passes | Run deploy twice, compare `QUERY_HISTORY`/row counts |
| 11 | Cleanup targets unexpected object | Marker guard raises `-20010`; nothing dropped | Create a same-named object without the marker (admin, scratch schema only), run cleanup, expect refusal |
| 12 | Cleanup with missing ownership marker | Same as #11 | Remove the comment from the demo table, expect refusal, restore |
| 13 | Missing validation evidence | Report cannot be marked "passed" with empty required fields | Review gate in EVIDENCE-TEMPLATE-008 (any blank required field → status INCOMPLETE) |
| 14 | Cleanup without confirmation | Check step rejects `confirm_cleanup` ≠ schema | Run cleanup with a wrong string before approval |

Fail-closed principle: any unmet authorization, identity, scope or safety condition must stop before a statement changes Snowflake state. Known weak points to retest rather than trust: F2 (guard sees only visible objects), F3 (mutable marker), F4 (no branch in `sub`), F5 (self-approval).

## 7. Secrets and data handling

No secrets are used. Never commit or log tokens, account URLs, keys or credentials (the validator blocks `*.snowflakecomputing.com`). The account identifier goes in an Environment **variable**; in a public repo it is world-readable, so use a dedicated trial account with no real data and record this exposure as accepted. Synthetic data only.

## 5.5 Laboratory approval exception (owner decision; isolated laboratory only)

**Decision:** for the isolated laboratory validation, the second independent human reviewer is waived and owner-controlled manual `workflow_dispatch` is allowed. This is a documented risk acceptance by the project owner, not a technical equivalence to §5.3.

Preserved (still required, still tested): `main`-only branch restriction (job `if` + Environment branch policy); GitHub OIDC authentication with diagnosed subjects (no long-lived credentials, no disabling OIDC); least-privilege service identities and role; dedicated trial account and object isolation; SQL ownership/marker guards and typed cleanup confirmation; separate deploy and cleanup Environments/users; fail-closed configuration check.
Recommended while waived: keep both Environments with the owner as the required reviewer, so every run still pauses for an explicit approval click and carries an approval record, and turn on admin-bypass OFF if the owner wants the pause to bind the owner too. Self-review can stay allowed. Whether Environments are available depends on repo visibility/plan (§5.2, unverified), so visibility is still decision D4.

**What this does NOT show:** independent approval is **NOT validated**. No test will demonstrate that a second person's approval is enforced, or that self-approval is prevented. Evidence records must say so (EVIDENCE-TEMPLATE-008 §H). Scenarios 4 (missing approval) can be observed only as the owner's pause or rejection; scenario 5 (self-approval refusal) is `NOT RUN / WAIVED`.

**Not production- or Sobi-ready.** The exception does not extend to Sobi production or corporate deployment. See READINESS-008 §6 for the controls that must be enabled before Sobi adoption: independent required reviewers with prevent-self-review and admin bypass off, a verified gate test, rulesets/branch protection requiring review, and the other items listed there.
