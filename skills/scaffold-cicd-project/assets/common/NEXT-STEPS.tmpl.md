# Next steps for {{slug}}

This project was generated and validated **locally**. Nothing has been published, configured or deployed by the generator. Each step below needs its own explicit approval from the people responsible; approval of one does not cover the next.

| Gate | Operation | Status |
|---|---|---|
| G1 | Generate files locally | Done (approved by the developer) |
| G2 | Create the remote GitHub repository and push | {{g2_status}} |
| G3 | Configure credentials, GitHub Environments and identity federation | Not done. Manual, see below |
| G4 | Deploy, run and clean up in a real environment | Not done. Manual, see below |

## Maturity

{{maturity}}

Until a deployment has been run end to end, treat the deployment workflow as untested.

{{g3_section}}

## G4: first deployment

{{g4_section}}

## Production and multi-environment

This project deliberately has **no production target**. DEV/UAT/PROD support needs, at least: separate identities and credentials per environment, separate approvers, promotion of the same reviewed commit between environments, environment-scoped permissions, and rollback and audit expectations. These are not generated here; decide them with the owning team (see the "CI vs CD, and DEV / UAT / PROD governance" section of the decision matrix).
