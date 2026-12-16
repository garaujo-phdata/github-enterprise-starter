# Databricks CD reference example

Educational example of **Code → Pull Request → CI → Approved CD → Databricks Job → Verification → Cleanup** with GitHub Actions, the Databricks CLI and a Declarative Automation Bundle (formerly Asset Bundles). It deploys one small serverless job that totals fixed synthetic sales data by business unit. Same business data as [`use_cases/snowflake`](../snowflake/), so the two are easy to compare. Synthetic data only.

> **Status:** the files pass local and CI static checks. Nothing has been deployed: no workspace, service principal or GitHub Environment is configured, and `databricks bundle validate` has **not** been run (it needs workspace authentication). The OIDC setup follows the official Databricks docs but is untested until Phase C.

| File | Purpose |
|---|---|
| `databricks.yml` | Bundle: one job (`demo_sales_job`), one target (`demo`), serverless compute, isolated workspace folder |
| `src/demo_job.py` | The job. Pure-Python logic plus a `main()` that prints the report and exits nonzero if totals are wrong |
| `tests/test_demo_job.py` | Local unit tests, no Databricks needed |
| `ci/validate.py` | Static checks run on every PR (no Databricks access) |
| `../../.github/workflows/deploy-databricks.yml` | Manual deploy / cleanup workflow |

Expected result: Retail 220 transactions / 26400.00 revenue; Wholesale 90 / 67500.00.

## 1. Architecture

`workflow_dispatch` (main only) → Environment approval → GitHub OIDC token exchanged by the CLI (`DATABRICKS_AUTH_TYPE=github-oidc`) → `bundle validate` → `bundle deploy` → `bundle summary` → `bundle run`. The job exits nonzero on wrong totals, so a successful run is the verification. The job summary records status, commit SHA and target. Cleanup is a separate run with its own Environment and a typed confirmation. Nothing deploys on push or PR, and nothing is destroyed automatically.

Compute is **serverless** (`environments` + `environment_key`, environment version 5), so there is no cluster to size, start or leave running. The job has a 10-minute timeout and one concurrent run.

## 2. Databricks prerequisites (done by an administrator, not by the workflow)

- A workspace that your organization has approved for this demo, with serverless jobs enabled. Not production.
- A dedicated **service principal** (not a person) added to that workspace, with the minimum rights: permission to create jobs and use serverless compute, and write access to its own folder. The bundle deploys under `/Workspace/Users/<service principal>/.bundle/phdata-databricks-cd-demo/demo`, so no shared folder access is needed. Do not grant admin.
- Nothing else is created in the workspace. The bundle never touches other jobs: `deploy` and `destroy` act only on resources recorded in this bundle's state.

## 3. OIDC configuration

Follows the [Databricks GitHub Actions federation guide](https://docs.databricks.com/aws/en/dev-tools/auth/provider-github) and [federation policy docs](https://docs.databricks.com/aws/en/dev-tools/auth/oauth-federation-policy). Run once by an **account admin**; not executed here:

```bash
databricks account service-principal-federation-policy create <SP_NUMERIC_ID> --json '{
  "oidc_policy": {
    "issuer": "https://token.actions.githubusercontent.com",
    "audiences": ["<DATABRICKS_ACCOUNT_ID>"],
    "subject": "<SUBJECT_PREFIX>:environment:databricks-demo"
  }
}'
```

Create a second policy on the **same** service principal with `...:environment:databricks-demo-cleanup`, and set the same `DATABRICKS_CLIENT_ID` in both Environments. This is required, not optional: the bundle's `root_path` (and its deployment state) defaults to the calling principal's home folder, and the job is owned by the deploying principal. A different principal for cleanup would look at an empty folder (the workflow refuses to run) and lack rights on the job. Separation is in the approval gate and OIDC subject, not in privileges: the demo uses one service principal for deploy and cleanup, with separate Environment approval gates. Production environments may need stronger identity and permission separation (distinct principals, an explicitly shared `deploy_root`, and permissions granted on the job and folder). A principal allows at most 20 policies.

The `subject` must equal the token's `sub` claim exactly. For a job with `environment:` it is `<prefix>:environment:<name>`; the prefix depends on the repository's OIDC setting (Databricks documents the immutable form for repositories created after 15 July 2026):

| Setting | Prefix |
|---|---|
| Classic | `repo:<owner>/<repo>` |
| Immutable subject | `repo:<owner>@<owner-id>/<repo>@<repo-id>` |

Read the prefix with `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` (`sub_claim_prefix`) and confirm with the real claim before creating the policy. **Do not reuse the Snowflake subjects unchanged**: the Environment names differ, and the policy is created in a different system. The Databricks docs recommend the account ID as audience. The workflow sets `DATABRICKS_TOKEN_AUDIENCE` explicitly (Environment variable, same value as in the policy's `audiences`) because for a workspace host the CLI otherwise derives the audience from workspace metadata or the workspace token endpoint, which may not match the policy. Still to confirm in Phase C: a first login with the real values, and the host URL form for the chosen cloud.

## 4. GitHub Environment configuration (manual)

1. Create Environments `databricks-demo` and `databricks-demo-cleanup`. Add **required reviewers** to each (different people for cleanup if possible), enable "Prevent self-review", and restrict deployment branches to `main`. They must exist before the first run: the name is part of the OIDC subject.
2. In each Environment add **variables** (not secrets): `DATABRICKS_HOST` (workspace URL, e.g. `https://<workspace>.cloud.databricks.com`), `DATABRICKS_CLIENT_ID` (the service principal's application ID) and `DATABRICKS_TOKEN_AUDIENCE` (the audience in the federation policy, e.g. the account ID). The workflow fails if any is missing. No token, secret or password is used or accepted.
3. Protect `main` (PR, required checks `lint-and-test`, `snowflake-example-checks`, `databricks-example-checks`).

## 5. Local development and tests

```bash
cd use_cases/databricks
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"   # or: pip install pytest ruff
ruff check . && ruff format --check . && pytest
python src/demo_job.py     # prints the report and VERIFICATION PASSED
```

To try the bundle against your own sandbox workspace, authenticate with `databricks auth login --host <url>` and run `databricks bundle validate -t demo`. Never commit `.databrickscfg` or tokens.

## 6. Pull request CI

`databricks-example-checks` in `.github/workflows/ci.yml` runs Ruff, pytest, actionlint on all workflows, and `ci/validate.py` (bundle structure: one job, serverless only, one `demo` target, no hardcoded host; workflow gating: dispatch only, main only, SHA-pinned actions, pinned CLI, no secrets; credential patterns). It has no Databricks access.

| Check | Where |
|---|---|
| Static bundle and workflow checks | PR CI (above) |
| `databricks bundle validate` (**authenticated**) | Deploy workflow only, before deploying |

## 7. Deploy and verify

After merge: **Actions → Deploy Databricks demo → Run workflow** on `main`, action `deploy`; a reviewer approves the Environment. Steps: validate, deploy, `bundle summary` (lists the deployed job and its URL), `bundle run demo_sales_job` (waits for completion). Evidence: the run's step log, the job run page in the workspace (task output shows the report and `VERIFICATION PASSED`), and the run summary. Manual equivalent: `databricks bundle deploy -t demo && databricks bundle run demo_sales_job -t demo`.

## 8. Safe redeployment after a code change

Edit `src/demo_job.py` (and the expected values with it), open a PR, wait for CI, merge, and run the workflow again. `bundle deploy` is idempotent: it updates the same job in place, keyed by the bundle's state, and uploads changed files. A run of the new code verifies itself.

## 9. Cleanup

Run the workflow with action `cleanup` and `confirm_cleanup` = `phdata-databricks-cd-demo`; the `databricks-demo-cleanup` reviewers approve. It first checks that the bundle's `root_path` ends in `/.bundle/phdata-databricks-cd-demo/demo` and exists (`destroy` deletes everything under `root_path`, so an overridden path is refused), then runs `databricks bundle destroy -t demo --auto-approve`, which deletes only the job recorded in the bundle's state and that folder. Cleanup never runs automatically. The service principal, federation policies and Environments are left to the admin.

## 10. Reusing the template for a customer project

Rename the bundle, job and Environments; replace `src/` and `tests/`; keep serverless unless a cluster is justified; keep one dedicated service principal per Environment, least privilege, the main-only rule, SHA-pinned actions and the pinned CLI version. Add targets only with an approved scope per project; this example deliberately has no production target. Replace `demo_job.py`'s check with a real post-deployment verification. If the Databricks host or cloud differs (Azure, GCP), confirm the host URL form and federation guidance for that cloud.

## 11. Migrating off github.com

On GitHub Enterprise Cloud/Server confirm OIDC availability, the issuer URL and subject format for your instance, Environments, required reviewers and the action allow-list, and re-verify the pinned SHAs. On other CI platforms the bundle commands are unchanged; re-implement the trigger, approval gate, identity federation and concurrency control.
