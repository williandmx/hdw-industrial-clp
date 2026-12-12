# src/config — Configuration layer

Settings loaded from environment variables. No hardcoded secrets, URLs or credentials; use .env locally and secrets in CI.

Dependency direction is top → bottom only: api → services → models ← repositories. See CONTRIBUTING.md.
