# Snowflake CD reference example

Educational example of **Code → Review → CI → Authorized CD → Verification → Cleanup** with GitHub Actions and Snowflake CLI. It deploys a small synthetic table and an aggregating view into one dedicated demo schema. Synthetic data only.

> **Status:** the files pass local and CI static checks. The deployment has **not** been run against Snowflake yet; the OIDC setup follows the official Snowflake docs but is untested until it is.

| File | Purpose |
|---|---|
| `deploy.sql` | Creates `DEMO_SALES` if missing, merges 4 fixed rows, replaces view `DEMO_SALES_BY_UNIT` |
| `verify.sql` | Raises an error (nonzero exit) unless both objects exist and the totals match: Retail 220 / 26400.00, Wholesale 90 / 67500.00 |
| `cleanup.sql` | Drops those two objects by name, only if they carry the `phdata-demo:snowflake-cd` comment |
| `ci/validate.py` | Static checks run on every PR (no Snowflake access) |
| `../../.github/workflows/deploy-snowflake.yml` | Manual deploy / cleanup workflow |

## 1. Architecture

`workflow_dispatch` (main only) → GitHub Environment approval → OIDC token (Snowflake's GitHub Action) → Snowflake CLI 3.36.0 (`snow sql`) runs `deploy.sql`, then `verify.sql`. Verification failure fails the run. The job summary records status, commit SHA and target. Cleanup is a separate run with its own environment and a typed confirmation. Nothing deploys on push or PR.

## 2. Snowflake prerequisites (done by an administrator, not by the workflow)

Names are placeholders; the real values must be approved before any deployment. The `CREATE USER ... WORKLOAD_IDENTITY` form follows the [Snowflake GitHub Actions guide](https://docs.snowflake.com/en/developer-guide/cicd/github-action) and [workload identity federation](https://docs.snowflake.com/en/user-guide/workload-identity-federation) docs; it has not been executed.

```sql
-- Run once by an admin. Do not commit real account details.
CREATE ROLE IF NOT EXISTS <DEPLOY_ROLE>;
GRANT USAGE ON WAREHOUSE <WAREHOUSE> TO ROLE <DEPLOY_ROLE>;
GRANT USAGE ON DATABASE <DATABASE> TO ROLE <DEPLOY_ROLE>;
CREATE SCHEMA IF NOT EXISTS <DATABASE>.<DEMO_SCHEMA>;   -- dedicated to this demo
GRANT USAGE, CREATE TABLE, CREATE VIEW ON SCHEMA <DATABASE>.<DEMO_SCHEMA> TO ROLE <DEPLOY_ROLE>;

-- One service user per GitHub Environment: ISSUER + SUBJECT must be unique in the account.
CREATE USER <DEPLOY_USER> TYPE = SERVICE DEFAULT_ROLE = <DEPLOY_ROLE>
  WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com'
                       SUBJECT = '<SUBJECT_PREFIX>:environment:snowflake-demo');
CREATE USER <CLEANUP_USER> TYPE = SERVICE DEFAULT_ROLE = <DEPLOY_ROLE>
  WORKLOAD_IDENTITY = (TYPE = OIDC ISSUER = 'https://token.actions.githubusercontent.com'
                       SUBJECT = '<SUBJECT_PREFIX>:environment:snowflake-demo-cleanup');
GRANT ROLE <DEPLOY_ROLE> TO USER <DEPLOY_USER>;
GRANT ROLE <DEPLOY_ROLE> TO USER <CLEANUP_USER>;
```

The `SUBJECT` must equal the `sub` claim of the GitHub token exactly. A job that sets `environment:` always gets `<prefix>:environment:<name>`; the prefix depends on the repository's OIDC setting:

| Setting | Prefix | Example |
|---|---|---|
| Classic (older default) | `repo:<owner>/<repo>` | `repo:acme/my-repo:environment:snowflake-demo` |
| Immutable subject (newer repositories) | `repo:<owner>@<owner-id>/<repo>@<repo-id>` | `repo:acme@123/my-repo@456:environment:snowflake-demo` |

The immutable form survives repository renames and transfers, so it is the one to keep. Read your repository's prefix with `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` (`sub_claim_prefix`), and confirm the real claim before creating users by printing the `sub` claim from a throwaway workflow job that has `id-token: write` and the same `environment:`; never guess it. The `<owner>`/`<repo>` IDs are not secrets but are specific to one repository, so they are not committed here.

The role owns the objects it creates, so cleanup needs the same role (or an ownership transfer). The separation is therefore in identity and approval, not in privileges. An optional hardening step is an authentication policy that limits these users to workload identity.

## 3. GitHub setup (manual; the workflow cannot create these)

1. Create Environments `snowflake-demo` and `snowflake-demo-cleanup`, add **required reviewers** to each (different people for cleanup if possible) and set deployment branches to `main`. The Environment must exist before the first run: its name is part of the OIDC subject. Environments and required reviewers are available on public repositories on every plan; on private repositories they need a paid plan (verify on the customer's instance).
2. In each Environment add **variables** (not secrets): `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER` (that Environment's own service user), `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE`, `SNOWFLAKE_DATABASE`, `SNOWFLAKE_SCHEMA`. The workflow fails if any is missing.
3. Protect `main` (PR, required checks `lint-and-test` and `snowflake-example-checks`). Required reviewers only gate a run if someone other than the person who triggers it can approve; consider enabling "Prevent self-review" on the Environments.

The workflow has `id-token: write` and uses `snowflakedb/snowflake-actions` with `use-oidc: true`, which obtains the GitHub OIDC token and exports it to Snowflake CLI as `SNOWFLAKE_TOKEN`. No secret is stored.

**Fallback** if OIDC cannot be configured: key-pair authentication per the same Snowflake guide (`SNOWFLAKE_AUTHENTICATOR=SNOWFLAKE_JWT`, private key in an Environment *secret*). Not implemented here; never commit keys.

## 4. Test a change with a pull request

Edit the SQL (for example add a column to the view in `deploy.sql`) and open a PR. CI runs `ci/validate.py` (SQL syntax via sqlglot, workflow policy, no committed credentials) without Snowflake. A generic parser cannot prove Snowflake semantics, and a statement it cannot parse (for example the typo `CREATE TABEL`) fails the check instead of passing. The `EXECUTE IMMEDIATE $$ ... $$` Snowflake Scripting blocks are removed before parsing, so they are **not** checked by CI: they need server-side testing. The only exception is a text check of the exception codes they declare: codes must be `-20001` to `-20999` and unique per script, because a live run showed Snowflake rejecting `-20000` despite the documented range. Static validation (sqlglot) and live validation differ: a block that passes CI can still fail to compile in Snowflake, so run each Scripting block once in a worksheet (read-only guards only) before the first deployment. The real check is `verify.sql` after deployment. If you change the view, update the expected values in `verify.sql` in the same PR.

## 5. Deploy

After merge: **Actions → Deploy Snowflake demo → Run workflow** on `main`, action `deploy`. A reviewer approves the Environment gate.

## 6. Verify

The `Verify` step is the evidence: it fails the run if objects are missing or results differ, and prints the aggregated rows in the log. The run summary lists status, commit SHA and target.

## 7. Cleanup

Run the workflow with action `cleanup` and `confirm_cleanup` equal to the schema name; the `snowflake-demo-cleanup` reviewers approve. Only the two demo objects are dropped; the schema and database are left to the admin. Cleanup never runs automatically.

## 8. Adapt to an existing customer project

Replace the SQL files with the project's version-controlled scripts, keep the `-D` variables, fully qualify identifiers, and keep `verify.sql` as a real post-deployment check. Keep the Environment gates, pinned actions, least-privilege role and the main-only rule. Add an approved target scope per project.

## 9. Migrating off github.com

- **GitHub Enterprise Cloud / Server:** confirm OIDC is available and that the issuer URL and subject format match your instance (the issuer differs on GHES and on data-residency tenants); confirm Environments, required reviewers and the action allow-list; re-verify the pinned SHAs.
- **Other CI platforms:** the SQL and `snow sql` commands are unchanged. Re-implement the trigger, approval gate, identity federation (or key-pair) and concurrency control with that platform's equivalents.
