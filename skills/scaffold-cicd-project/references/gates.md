# Gates

| Gate | Operation | Who may approve | Executed by this skill |
|---|---|---|---|
| G1 | Write the generated files to a local directory | The developer | Yes, after approval |
| G2 | Create a remote GitHub repository and push | The developer, who confirms the owner | Yes, after approval |
| G3 | Credentials, GitHub Environments, identity federation | Platform and repository administrators | **No** (documented only) |
| G4 | Deploy, run, clean up in a real environment | Environment approvers | **No** (documented only) |

An approval is for exactly what was shown and is not reusable for another gate or a changed plan.

## G2 procedure and guarantees

`scripts/publish_repo.py plan` then `execute --token`. It refuses unless the validation report is `passed` (not `failed`, `incomplete` or missing) and its tree hash (`sha256-tree-v1`, see `references/maturity.md`) matches the files on disk, checked again right before the commit; the repository does not already exist (never overwritten); the owner is the authenticated account or an organization the user can see; no `.git` directory exists yet; and git would add exactly the validated files. Visibility is private unless `--allow-public` is passed after a separate, explicit request. It does not set secrets, variables, Environments, branch protection or federation.

The token only proves the shown plan matches what runs; it is not a substitute for the user's approval. Never fabricate approval.

## G3 outline (manual; see the generated `docs/NEXT-STEPS.md` and platform README)

1. Create the GitHub Environments named in the project, with required reviewers, "prevent self-review" and deployment branches limited to `main`.
2. Add the Environment variables listed for the platform (variables, not secrets).
3. An administrator creates the platform identity and federation policy. First print and confirm the real OIDC subject (and, for Databricks, the token audience) from a throwaway workflow; do not guess.
4. Protect `main` and add the CI job as a required check.

## G4 outline (manual)

Run the deploy workflow from `main` after approval, review the verification output, test a redeployment after a small change, and run cleanup only as its own approved run.

## Requirements for future DEV/UAT/PROD support (not generated in V1)

- Separate identities and credentials per environment; no shared production principal.
- Separate required reviewers per environment, with production approvers distinct from developers.
- Promotion of the same reviewed commit through environments; no rebuild per environment.
- Environment-scoped variables and least-privilege roles; no production access from demo environments.
- Separation of deploy and cleanup identities with explicitly shared deployment state and permissions (the demo uses one identity).
- Rollback, audit trail and change-window expectations agreed with the owning team.
- Decisions recorded in the "Approved customer policy" table of the decision matrix.
