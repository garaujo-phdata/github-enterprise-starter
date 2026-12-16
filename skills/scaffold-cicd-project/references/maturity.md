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

## Validation report and tree hash

`validate_project.py` writes `.scaffold-validation.json` into the generated project. It records:

- `tree_hash_algorithm` and `tree_hash`: one deterministic hash of the validated tree. Algorithm `sha256-tree-v1` (defined in `scaffold_lib.tree_hash`): take every file except ignored paths (caches, build output, `.git`) and the report itself; sort by POSIX relative path, compared as UTF-8 bytes; feed a SHA-256 with each file's path, a NUL byte, its raw bytes and a NUL byte. Only paths and bytes count (not timestamps or permissions); line endings are bytes, which is why generated projects ship a `.gitattributes` with `eol=lf`.
- `files`: the SHA-256 of every validated file, so the report names the exact tree that was tested and a later change can be pinpointed.
- `checks`: each `passed`, `failed` or `not_run` (a required tool is missing; nothing is installed).
- `overall`: `failed` if any check failed; else `incomplete` if any check was not run; else `passed`. Only `passed` unlocks G2.
- `maturity`: the four labels as proven by this run. `generated_project_github_ci_validated` and `deployment_tested` are always false here.
- `not_validated`: what needs credentials and was therefore never run (for dbt: `dbt seed`, `dbt build`, `dbt test`; for Snowflake: Snowflake Scripting blocks and all SQL semantics).

`publish_repo.py` recomputes the hash and refuses on any difference (naming the changed files), on an unknown algorithm, and again immediately before the commit. The rule is simple: **a project whose validated files changed is never published without revalidation.**
