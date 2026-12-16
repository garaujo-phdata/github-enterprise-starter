# Sample project (reference example)

A deliberately small repository demonstrating generic CI principles: an app, unit tests, lint, a GitHub Actions CI workflow and a pull request template. No deployment, no environments, no infrastructure.

**Python is used only because it is compact to demonstrate. It is not a recommendation of Python for any customer.** The portable parts are the workflow structure (least-privilege permissions, pull request and merge triggers, pinned actions, lint then test, no credentials) and the PR template. Swap the install, lint and test steps for your own stack's commands.

The app cleans order records and totals revenue per customer ([src/sample_pipeline/pipeline.py](src/sample_pipeline/pipeline.py)). Replace it with your own code.

## Run it locally (no AI agent needed)

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .            # lint
ruff format --check .   # formatting
pytest                  # unit tests
python -m sample_pipeline   # run the app
```

These are the same commands [.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every pull request and on pushes to `main`.

## Layout

```
pyproject.toml                       dependencies, pytest and ruff config
src/sample_pipeline/                 application code
tests/                               unit tests
.github/workflows/ci.yml             lint + tests
.github/pull_request_template.md     PR description checklist
```

## Adapting it to a real pipeline

1. Copy this folder's contents to the **root** of a new repository. GitHub only reads `.github/` at the repository root, so the workflow will not run from inside `use_cases/generic/`.
2. Rename the package: the `src/sample_pipeline/` folder, `name` in `pyproject.toml`, and the imports in `tests/`.
3. Replace `pipeline.py` and its tests with your code. Keep at least one test per public function.
4. Add runtime dependencies to `dependencies` in `pyproject.toml`. Keep tooling in the `dev` extra.
5. Set `python-version` in `ci.yml` to the version your project runs on, and `requires-python` in `pyproject.toml`.
6. Do not put credentials in code or workflow files. See DECISION-MATRIX.md, section 10.
7. Settings that live in GitHub, not in files (branch protection, required checks, CODEOWNERS, runners) are not part of this example. See DECISION-MATRIX.md; they need customer decisions.

Choices in `ci.yml` worth knowing: least-privilege `permissions: contents: read`, no secrets, a job timeout, cancellation of superseded runs, and checkout without persisted credentials. Actions are pinned to full commit SHAs with the version in a comment (SHAs read from the actions' official repositories on 2026-12-10; re-verify when updating). The workflow is CI only; deployment would be a separate workflow. If the check should be a required status check, its name is `lint-and-test`. Whether SHA pinning is customer policy, and which actions an enterprise allow-list permits, are open decisions (see DECISION-MATRIX.md section 7). On GitHub Enterprise Server, `actions/*` must be available on the instance and compatible with its runners.

## Validation results

Run locally on 2026-12-10, macOS, Python 3.12.13, in a fresh virtual environment:

| Check | Result |
|---|---|
| `pip install -e ".[dev]"` (via uv) | OK (ruff 0.17.7, pytest 9.2.0) |
| `ruff check .` | All checks passed |
| `ruff format --check .` | All files already formatted |
| `pytest` | 4 passed |
| `python -m sample_pipeline` | prints `C1: 15.0`, `C2: 20.0` |
| `actionlint 1.7.12 .github/workflows/ci.yml` | No errors |

Not verified: the workflow has **not** been run on GitHub Actions (nothing was pushed). Only syntax and the equivalent local commands were checked.
