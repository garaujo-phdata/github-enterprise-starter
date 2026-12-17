# EVIDENCE-TEMPLATE-008 — Validation evidence record

**Blank template. Do not fill with invented or expected values.** Copy to the validation repo or an owner-approved location when a live run exists. A field with no real evidence is written `NOT RUN` or `NOT AVAILABLE`, never guessed. A record with any required field blank has status **INCOMPLETE**, and must not be reported as passed.
Never record tokens, keys, passwords or full account URLs.

## A. Header
| Field | Value |
|---|---|
| Record ID / date / author | |
| Overall status (`PASSED` / `FAILED` / `INCOMPLETE`) | |
| Source starter repo + commit SHA | |
| Validation repo + commit SHA deployed | |
| Skill name, `kit_version`, generation id (`.scaffold-validation.json` `tree_hash`, `sha256-tree-v1`) | |
| CLI / action versions observed (snow, snowflake-actions) | |

## B. Static validation (no Snowflake access) — does **not** prove live behavior
| Check | Result (`passed`/`failed`/`not_run`) | Evidence |
|---|---|---|
| Skill tests / starter CI (URL) | | |
| `validate_project.py` on generated project | | |
| Generated project GitHub CI run (URL) | | |
| Not covered by static checks: Snowflake Scripting blocks, SQL semantics, OIDC, grants | state `NOT COVERED` | |

## C. Live deployment validation
| Item | Value / evidence |
|---|---|
| Snowflake account id (non-sensitive), edition, region | |
| Authentication method observed (`LOGIN_HISTORY`) | |
| Deploy user / role / warehouse | |
| Cleanup user / role | |
| Diagnosed OIDC claims per Environment (`iss`, `aud`, `sub`; no token) | |
| Workflow run URLs: auth smoke / deploy 1 / deploy 2 / failure test / cleanup | |
| Environment settings read back (reviewers, self-review, admin bypass, branch policy) | |
| Approval evidence per run (approver, time, run URL) | |
| Objects created (names, type, owner, marker comment) | |

## D. Expected vs. actual
| Query | Expected | Actual | Match |
|---|---|---|---|
| `DEMO_SALES` row count | 4 | | |
| `DEMO_SALES_BY_UNIT` Retail | 220 / 26400.00 | | |
| `DEMO_SALES_BY_UNIT` Wholesale | 90 / 67500.00 | | |
| Objects in schema after deploy | exactly `DEMO_SALES`, `DEMO_SALES_BY_UNIT` | | |
| Redeploy: rows / view result | 4 / unchanged | | |
| Objects after cleanup | none of the two; schema + database remain | | |

## E. Security test results (SECURITY-008 §6)
One row per scenario 1–14: `Scenario | Procedure used | Expected | Observed | Result | Evidence link`. Rows not run are `NOT RUN`.

## F. Cost and resources
Credits used, resource monitor state, warehouse suspended (Y/N), residual objects, teardown decision.

## G. Outstanding limitations
For each finding F1–F8 (INVENTORY-008 §9): `open` / `mitigated` / `closed`, with evidence. Add new findings. State what was never validated (for example dbt, Databricks, production, other editions).

## H. Approval model (mandatory statement)
| Field | Value |
|---|---|
| Approval model used (`independent` / `laboratory-owner-only`) | |
| Independent approval validated? | `NO` for the laboratory exception. Write NO; never leave blank or imply otherwise |
| Self-approval prevention tested? | `NOT RUN / WAIVED` unless actually run |
| Production/Sobi-ready? | `NO` unless independent approval was tested |

## I. Acceptance
- [ ] Every required field above has real evidence or an explicit `NOT RUN`.
- [ ] Static and live validation are reported separately.
- [ ] Deploy, redeploy, failure recovery and cleanup each have run URLs.
- [ ] Gate tests (missing approval, self-approval, wrong branch) were observed, not assumed.
- [ ] Reviewer sign-off: name, date.
