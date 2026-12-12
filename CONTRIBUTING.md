# Contributing

This repository follows the **Development Best Practices** guide (Git workflow, code standards and CI/CD). This file is a condensed version of it.

## 1. Branching — GitHub Flow

One long-lived branch, `main`, which is always deployable. All work happens in short-lived branches (at most 3–5 days). Break large features into smaller PRs behind a feature flag.

| Prefix | Purpose | Example |
|---|---|---|
| `feat/` | New feature | `feat/user-auth` |
| `fix/` | Bug fix | `fix/api-timeout` |
| `refactor/` | Code improvement (no behavior change) | `refactor/extract-service` |
| `chore/` | Tooling, deps, config | `chore/update-deps` |
| `docs/` | Documentation only | `docs/api-readme` |
| `test/` | Adding or fixing tests | `test/auth-unit-tests` |
| `hotfix/` | Critical production fix | `hotfix/null-pointer-crash` |

`main` is protected: pull request required (no direct push), at least 1 approval, status checks must pass, branch up to date with `main`, linear history (squash merge).

## 2. Commits — Conventional Commits

```
<type>(<scope>): <short description>

[optional body]

[optional footer(s)]
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `style`, `perf`.

```
feat(auth): add JWT refresh token rotation
fix(api): handle null response from carbon-credit endpoint
chore(deps): bump react from 18.2 to 18.3
```

Each commit is one logical change — if you need the word "and", it is probably two commits. Avoid messages like `fix stuff`, `WIP`, `changes`, `update`.

## 3. Project structure — layer segregation

Presentation → Application → Domain ← Infrastructure. Each layer has one responsibility and depends only on the layers below it.

Non-negotiable rules:

- No business logic in controllers/routes: receive the request, call a service, return the response.
- No database queries outside the repository/DAO layer.
- One file, one responsibility.
- Shared code goes in `utils/` or `common/`; never duplicate logic across features.
- Configuration lives in environment variables, not hardcoded strings (`.env` locally, secrets in CI).
- All public functions and API endpoints are documented (docstrings, JSDoc, TLPP comments).
- Dependencies flow inward: the domain layer never imports from infrastructure.

## 4. Pull requests & code review

- PR title follows Conventional Commits (checked by CI) and the PR template is filled out.
- Reviewers check, in order: correctness, architecture, security, tests, readability, performance.
- Merge requires: 1 approval, all CI checks green, description filled, no unresolved comments, branch up to date. Merge with **squash**.

## 5. CI/CD

| Workflow | Runs when |
|---|---|
| `pr-validation.yml` | Every PR — title and description |
| `python-ci.yml` | Python files change (skipped until the repo has Python code) |
| `js-ci.yml` | JS/TS files change (skipped until `package.json` + lockfile exist) |
| `docker-validate.yml` | `Dockerfile` / compose files change |
| `auto-label.yml` | Every PR — labels by path (`.github/labeler.yml`) |

## 6. Quick-reference checklist

**Before starting work**
- [ ] Pull the latest `main`
- [ ] Create a branch with the correct prefix
- [ ] Link the issue for your task

**While coding**
- [ ] Business logic out of controllers/routes; DB access only in repositories
- [ ] Write tests alongside your code
- [ ] Commit small and often with Conventional Commit messages
- [ ] No secrets, no hardcoded URLs, no `console.log` / `print()`

**Before opening a PR**
- [ ] Run the linter and tests locally
- [ ] Rebase on top of `main` if behind
- [ ] Fill out the PR template; self-review the diff

**As a reviewer**
- [ ] Check architecture and layer separation first
- [ ] Verify tests cover the new behavior
- [ ] Look for security issues (exposed secrets, unvalidated input)
- [ ] Be constructive; approve only when CI is green
