# AGENTS.md — rules for AI coding agents

These rules apply to every AI agent (Codex, Copilot, Cursor, Claude, Grok, etc.) working in this repository. They complement [CONTRIBUTING.md](CONTRIBUTING.md); when in doubt, follow CONTRIBUTING.md.

## Workflow

1. **One issue = one pull request.** New work discovered along the way becomes a new issue, not a bigger PR.
2. **Short-lived branches** named with a prefix: `feat/`, `fix/`, `refactor/`, `chore/`, `docs/`, `test/`, `hotfix/` (e.g. `feat/123-user-auth`).
3. **Never push to `main`** (or force-push any shared branch) without explicit permission from the repository owner. All changes go through a PR.
4. **Delegate review and squash merge** to a separate subagent that did not author the change. Follow the review policy in CONTRIBUTING.md. The implementing agent must not merge its own work.
5. Reference the issue in the PR body (`Closes #123`) and fill out the PR template completely.

## Commits

- Conventional Commits: `<type>(<scope>): <short description>` with types `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `style`, `perf`.
- Lowercase subject, imperative mood, one logical change per commit.

## Code

- Respect the layers in `src/` (api → services → models ← repositories; config from env vars).
- No business logic in routes/controllers; no DB access outside `repositories/`.
- Add or update tests in `tests/unit` / `tests/integration` with every behavior change.
- Run linters and tests locally before opening the PR; CI must be green.

## Safety

- **Never commit secrets**: no tokens, passwords, keys, `.env` files or credentials in code, commits, issues or PR text. Use environment variables and CI secrets.
- Do not change repository visibility, settings, branch protection, collaborators or workflows' permissions unless explicitly asked.
- Do not delete branches, tags, releases or issues you did not create.

## Language

- Everything on GitHub — code, comments, commit messages, branch names, issues, PRs and reviews — is written in **English**.
