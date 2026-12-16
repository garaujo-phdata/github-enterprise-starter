# Template maturity labels

Each template in `assets/manifest.json` carries `source_template_ci_validated`, `deployment_tested` and a `note`. The skill reports four labels at the start, in the generated README and in the final summary. A label is only as true as the evidence behind it:

| Label | Meaning | Evidence |
|---|---|---|
| Source template CI-validated | The reference example this template was bundled from passes its CI job in the starter repository (the bundle is checked against it for drift) | CI run in the starter repository |
| Generated project locally validated | `validate_project.py` passed on this generated project: structure, credentials, actionlint, and the project's own lint, tests and static validator. Recorded for this one generation, not for the template | The `validate_project.py` report shown in the session |
| Generated project GitHub CI-validated | The generated project's own CI ran and passed on GitHub | A CI run URL in the new repository. **Never true at generation time**, so generated files say NO |
| Deployment tested | The deployment workflow ran end to end against a real, approved environment (deploy, verify, redeploy, cleanup) | Workflow run URLs and date, recorded by a person in the manifest `note` |

Do not shorten these to "CI validated" or "validated": that reads as testing of the generated project, which has not happened. "Locally validated" and "CI validated" also never imply that anything ran in Snowflake or Databricks: checks that need credentials are listed as `NOT VALIDATED` by the validator (for dbt: `dbt seed`, `dbt build`, `dbt test` and the expected-results check; for Snowflake: Snowflake Scripting blocks and all SQL semantics).

Current state: **Snowflake, Databricks and dbt are source-template CI-validated and not deployment tested.** No deployment workflow has run against a real account or workspace. OIDC settings (subject format, Databricks token audience, the dbt-snowflake workload-identity login) follow the official docs but are unverified until a real deployment.

`generic` has no deployment, so "deployment tested" does not apply (it is recorded as false with a note).

**Promotion:** only a person changes `deployment_tested` to true in `assets/manifest.json`, with the evidence in `note`. The skill never promotes a template itself. A test (`test_manifest_template_sources_exist`) pins the value to false until that deliberate change is made together with the test.

**Compatibility with Cortex Code is a separate question:** see `coco-behavior-tests.md`. It has not been verified.
