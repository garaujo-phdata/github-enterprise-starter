# Template maturity labels

Each template in `assets/manifest.json` carries these flags. The skill reports them at the start, in the generated README and in the final summary.

| Label | Meaning | Evidence |
|---|---|---|
| Locally validated | Lint, unit tests, actionlint and the template's static validator pass on the rendered project | `validate_project.py` report |
| CI validated | The same checks run in GitHub Actions on the source repository | CI run on `main` |
| Deployment tested | The deployment workflow ran end to end against a real, approved environment (deploy, verify, redeploy, cleanup) | Workflow run URLs and date, recorded by a person in the manifest `note` |

Current state: **Snowflake and Databricks are locally validated and CI validated, and not deployment tested.** Neither deployment workflow has run against a real account or workspace. OIDC settings (subject format, Databricks token audience) follow the official docs but are unverified until Phase C of those templates.

`generic` has no deployment, so "deployment tested" does not apply (it is recorded as false with a note).

**Promotion:** only a person changes `deployment_tested` to true in `assets/manifest.json`, with the evidence in `note`. The skill never promotes a template itself. A test (`test_manifest_template_sources_exist`) pins the value to false until that deliberate change is made together with the test.

**Compatibility with Cortex Code is a separate question:** see `coco-behavior-tests.md`. It has not been verified.
