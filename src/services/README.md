# src/services — Application layer

Use cases, orchestration and business rules. Calls repositories through interfaces; never imports the ORM or runs raw SQL.

Dependency direction is top → bottom only: api → services → models ← repositories. See CONTRIBUTING.md.
