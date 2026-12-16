# GitHub Enterprise Decision Matrix

The customer has code and pipelines spread across platforms, workspaces and local development environments, and the full inventory is not yet known. This matrix is technology-agnostic: it covers any kind of project (applications, data pipelines, analytics, ML, infrastructure, documentation).

## How to read this document

- **Everything here is a recommendation. Nothing is an approved customer policy** until it is recorded in the "Approved customer policy" table at the end.
- Each section gives **options**, **selection criteria** (when each option fits), a **recommended starting point** (cheap to change later) with the **rationale**, and the questions **the customer must confirm**.
- The customer has not finalized its data product definitions or ownership model. No section assumes a particular unit of organization; section 1 shows how to choose.
- GitHub Enterprise features differ between **Enterprise Cloud (GHEC)** and **Enterprise Server (GHES)**, and between GHES versions. Items marked *(verify)* must be checked on the customer's instance.

---

## 1. Organizing repositories: domain, product or pipeline

The unit of a repository should match the unit of **ownership and deployment**: who is accountable for it, and what is released together.

| Option | Choose when | Advantages | Trade-offs |
|---|---|---|---|
| By business domain | One team owns most assets in a business area and they change and release together | Few repos; clear business ownership; easy discovery | Broad blast radius; unrelated changes share review and CI; hard to give finer permissions |
| By product or application | A recognisable product or application has one owner and a shared release | Natural release and ownership boundary; moderate repo count | Needs an agreed definition of "product"; shared code must be extracted |
| By pipeline or independently deployable component | Components have different owners, release cadence, access needs or risk | Smallest blast radius; precise permissions; independent CI/CD | Many repos; shared code must be packaged or versioned; more governance overhead |

**Selection criteria (apply in order):** (1) Different owners or access needs split repos. (2) Things deployed together stay together. (3) Things with different release cadence or risk split. (4) Prefer the fewer repos that satisfy 1 to 3.
**Recommended starting point:** do not decide the model up front. Apply the criteria above to the inventory (step 1 below) and pick per group of assets; expect a mix. If no ownership information exists yet, default to **one repo per independently deployable component**, because splitting later is harder than merging.
**Rationale:** the right unit depends on ownership facts the customer has not yet collected.
**The customer must confirm:** how "domain", "product" and "data product" (if used) are defined; who owns each; whether one model is mandated or the criteria are applied case by case.

### Illustrative example (not a real customer's structure)

The same hypothetical estate, organized three ways. Names are invented to show the principles and are **not** a proposal for any customer's real architecture.

Hypothetical assets: a customer-facing web app, a nightly reporting job, a forecasting model, shared infrastructure definitions, and some scripts living only on laptops.

```
A. By business domain          B. By product/application       C. By component
   sales/                         storefront-app/                 storefront-web/
     web app                      reporting-service/              storefront-api/
     reporting job                forecasting-service/            nightly-report-job/
     forecasting model            platform-infra/                 forecast-model/
   platform/                                                      platform-infra/
     infra definitions                                            ops-scripts/
     scripts
```
In A, each top-level item is a repository (items below are folders). In B and C each listed item is a repository.

| | A. Domain | B. Product | C. Component |
|---|---|---|---|
| Fits | One team owns the whole area | Product teams with clear products | Mixed owners, risk levels or release cadences |
| Strength | Simplicity, discovery | Release and ownership alignment | Isolation and precise access |
| Cost | Coupled releases, coarse permissions | Defining "product" | Repo sprawl; shared-code versioning |
| Code that lives only on laptops | Move into the owning domain repo | Move into the owning product | Gets its own small repo if independently run, else a folder in its consumer |

Principles that hold in all three: one accountable owning team per repo; things that deploy together live together; shared code is extracted only when two or more repos need it; every repo has a README naming its owner and purpose.

## 2. Monorepo vs multiple repositories

| Option | Choose when | Trade-offs |
|---|---|---|
| Multiple repos | Teams are independent; permissions differ; stacks differ | Cross-repo changes need coordination; shared code needs versioning |
| Monorepo | One team owns most code; frequent cross-cutting changes; common toolchain | Needs path-filtered CI and fine-grained CODEOWNERS; large permission surface; CI scaling effort |
| Hybrid | Product repos plus one shared-library repo and one shared-workflows repo | A few extra repos to govern |

**Recommended starting point:** multiple repos (hybrid), with a repo per owning team boundary found in section 1. Avoid a single monorepo for the whole estate.
**Rationale:** simplest permissions and CI, and incremental migration is possible.
**The customer must confirm:** whether any group needs atomic cross-project changes; whether a shared library or shared workflows repo is wanted.

## 3. Repository naming and folder conventions

| Option | Choose when |
|---|---|
| `<domain>-<name>` | Repos are grouped by business area |
| `<team>-<name>` | Team ownership is the primary lookup |
| Free-form | Never beyond a pilot |

**Recommended starting point:** lowercase kebab-case, a stable prefix chosen from section 1 (domain or team), no environment names, no technology names in the name unless that is the whole point of the repo. Use GitHub topics for technology and lifecycle.
**Folders:** keep a predictable minimum in every repo, and add others only when used:

```
README.md                  purpose, owner, how to build/test/run
.github/workflows/         CI (and CD if any)
.github/CODEOWNERS         once owners are confirmed
.github/pull_request_template.md
<source and tests>         per the repo's technology
```
**Rationale:** predictable names and layout make 300+ assets discoverable and let people and agents navigate any repo.
**The customer must confirm:** prefix scheme and domain/team list; any naming constraints from tooling; topic vocabulary.

## 4. Branching strategy

| Option | Choose when | Trade-offs |
|---|---|---|
| Trunk-based | Fast CI, small frequent changes, strong tests | Needs discipline and feature flags or equivalent |
| GitHub Flow | Most teams; deploy from the main branch | Little structure for parallel supported versions |
| Release branches / GitFlow | Multiple supported versions in parallel | Heavy; drift risk |
| Environment branches | Legacy setups only | What is in PROD becomes unclear; drift |

**Recommended starting point:** GitHub Flow: one long-lived branch, short-lived feature branches, pull request, squash merge. Promote the **same commit** through environments (section 9) instead of using environment branches.
**Rationale:** least process that still gives review and traceability.
**The customer must confirm:** default branch name; merge method; any project needing release branches.

## 5. Pull requests, required checks and branch protection

| Option | Choose when | Trade-offs |
|---|---|---|
| Per-repo branch protection | Few repos | Drifts across repos |
| Organization rulesets | Many repos need the same rules | Availability depends on plan or GHES version *(verify)* |
| No protection | Personal sandboxes only | Unreviewed changes reach the main branch |

**Recommended starting point:** on the main branch of every shared repo: changes only via pull request, at least one approval, required CI check passing, no force pushes or deletion. Use rulesets if available. Add the PR template from `use_cases/generic/.github/pull_request_template.md`.
**Rationale:** the smallest set that gives review and a tested main branch.
**The customer must confirm:** approvals (1 or 2); who may bypass; code owner review required or not; required check names (the example's job is `lint-and-test`); whether signed commits are required.

## 6. CODEOWNERS and repository permissions

| Option | Choose when | Trade-offs |
|---|---|---|
| CODEOWNERS naming teams | Owning teams exist as GitHub teams | Teams must be maintained |
| CODEOWNERS naming individuals | Tiny groups | Breaks when people move |
| No CODEOWNERS | Throwaway repos | No automatic reviewer routing |

**Recommended starting point:** CODEOWNERS naming **teams**, grant access to teams not individuals, least privilege (owners Write, a small platform group Admin, others Read or none). Do not add a CODEOWNERS file until real owners are confirmed. The example ships none for that reason.
**Rationale:** ownership survives staff changes and review routing is automatic.
**The customer must confirm:** the owner of each repo, GitHub team names, who administers repos, default organization permission.

## 7. GitHub Actions and CI standards

**CI** answers "is this change good?": build, lint, test, scan. It runs on pull requests and merges, needs no deployment credentials, and has read-only permissions.

| Baseline (recommended) | Where shown |
|---|---|
| Triggers: `pull_request` (before merge) and push to the main branch (after merge) | `use_cases/generic/.github/workflows/ci.yml` |
| `permissions: contents: read`, widened per job only when needed | same |
| Lint, format check and automated tests using the commands developers run locally | same |
| Job timeout; cancel superseded runs | same |
| No secrets in CI; if needed, use environment secrets and never expose to forked PRs | section 10 |
| Actions pinned (below) | same |
| Checkout without persisted credentials unless the job pushes | same |

### Pinning actions

| Option | Trade-offs |
|---|---|
| Moving tag (`@v7`) | Easy; the tag can be moved, so a compromised or changed upstream flows in silently |
| Exact tag (`@v7.0.1`) | Readable; tags can still be re-pointed |
| Full commit SHA (`@3d3c42e... # v7.0.1`) | Immutable; needs a comment and an update process (for example Dependabot version updates for Actions) |

**Recommended starting point:** full commit SHA for all actions, with the version in a trailing comment, and automated update pull requests. The example does this. Obtain the SHA from the action's official repository releases, and prefer actions from GitHub or vetted publishers.
**The customer must confirm:** whether SHA pinning is policy; who reviews action updates.

### Enterprise allow-lists and GHEC vs GHES

- Organizations and enterprises can restrict which actions may run (for example GitHub-owned only, or an explicit allow-list that can require SHA pinning) *(verify exact options on the customer's plan)*. Recommended starting point: allow GitHub-owned actions plus an explicit, reviewed allow-list; add actions through a request to the platform owner, not ad hoc.
- **GHEC** (cloud): marketplace actions are reachable by default and the hosted runners are available.
- **GHES** (self-hosted server): github.com actions are **not** available unless GitHub Connect or a manual sync is set up; actions may need to be mirrored into the instance, and the action versions must be compatible with the runner software and GHES version *(verify)*. Hosted runners are not provided; runners are self-hosted (section 10).
- Because of this, keep workflows simple, rely on few actions, and keep the real build, lint and test commands in the repo (as the example does) so they run anywhere.
**The customer must confirm:** GHEC or GHES (and version); allow-list policy; Dependabot and Actions update availability; the required Node/runtime support on runners.

## 8. Reusable vs project-specific workflows

| Option | Choose when | Trade-offs |
|---|---|---|
| Project-specific workflow per repo | Pilot, few repos, differing needs | Copies drift |
| Reusable workflow (`workflow_call`) in a central repo | Many repos run the same CI | Central repo needs owner, versioning and access settings; changes affect many repos |
| Enterprise-enforced workflows via rulesets | CI must be forced everywhere | Plan-dependent *(verify)* |

**Recommended starting point:** project-specific copies during the pilot. Extract a reusable workflow only when several repos use it unchanged, version it with tags or SHAs, and keep project workflows as thin callers.
**Rationale:** the pilot shows what is genuinely common; premature abstraction creates coupling.
**The customer must confirm:** the host repo for shared workflows; whether internal repos may call it; owner and change process.

## 9. CI vs CD, and DEV / UAT / PROD governance

| Concern | CI | CD |
|---|---|---|
| Question | Is the change good? | Can and should it be released here? |
| Trigger | PR and merge | Merge, tag or manual approval |
| Credentials | None | Per environment, least privilege |
| Permissions | Read-only | Only what the deployment needs |
| Workflow | Separate file | Separate file |

Keep CI and CD in **separate workflows**. CD is out of scope for this kit and is not implemented in the example.

| Environment governance option | Choose when | Trade-offs |
|---|---|---|
| Automatic to all environments | Excellent tests, low-risk assets | Risky where production data or users are affected |
| Automatic to DEV, approval gate to UAT and PROD | Common default | Needs GitHub Environments *(verify on plan)* and per-environment credentials |
| Manual deployments | Today's state | No audit trail; not an end state |

**Recommended starting point:** build once, promote the same commit or artifact DEV, then UAT, then PROD. Use a GitHub Environment per stage with its own secrets and, for UAT and PROD, required reviewers. Start with CI only and add DEV CD after the pilot.
**Rationale:** traceability from commit to environment and a human gate where risk is highest.
**The customer must confirm:** what DEV, UAT and PROD mean per platform; who approves UAT and PROD; change-management or audit requirements; deployment mechanism per technology.

## 10. Security, secrets and runners

| Topic | Options | Recommended starting point |
|---|---|---|
| Secrets | Repository, environment or organization secrets; external vault; short-lived federated credentials (OIDC) | Environment-scoped secrets for deployments; prefer short-lived credentials where the target supports them *(verify)*; **never commit secrets** |
| Identities | Personal vs service identities | Service identities with least privilege per environment, never personal credentials in workflows |
| Runners | GitHub-hosted; self-hosted | GitHub-hosted if reachable and allowed (GHEC); self-hosted when GHES or network controls require it, with ephemeral runners and a named owner |
| Token permissions | Default read-write vs read-only | Organization default read-only; each workflow declares what it needs |
| Forks and untrusted code | Allow or restrict | Do not give secrets to workflows triggered by untrusted code |
| Scanning | Dependency updates, secret scanning, code scanning | Enable what the license includes *(Advanced Security licensing: verify)* |

**Rationale:** leaked credentials and over-privileged tokens are the common failures, and these steps are cheap.
**The customer must confirm:** secrets store; runner model, location and owner; network restrictions; scanning licenses; rules on sensitive or client data in Git.

---

## First three steps to begin adopting GitHub Enterprise

Do not migrate everything or rebuild CI/CD infrastructure.

1. **Inventory.** Classify a representative subset of existing code repositories, pipelines, applications and related assets (aim for a mix of simple and complex, several owners, and different platforms). For each capture: owner, technology, dependencies, deployment requirements, and where it is stored today (platform workspace, local machine, other repo). A spreadsheet is enough.
2. **Establish repository standards.** Using the inventory, draft initial repository organization (section 1 criteria), naming (3), ownership (6), branching (4), pull request policy (5) and baseline CI checks (7). List which decisions need customer approval; record approved ones in the table below.
3. **Validate through a pilot.** Pick one representative existing project. Organize it per the draft standards, put it in a GitHub Enterprise repo, add CODEOWNERS (with confirmed owners), a PR template and CI, protect the main branch, and run a change through PR, checks and merge. Record what was hard, adjust the standards, then decide the next wave.

## Approved customer policy

Empty by design. Add a row only when a customer owner has approved the decision.

| Decision | Approved value | Approved by | Date |
|---|---|---|---|
| (none yet) | | | |
