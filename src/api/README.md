# src/api — Presentation layer

Routes / controllers, middleware, CLI or UI entrypoints. Receives the request, calls a service, returns the response. No business logic and no database access here.

Dependency direction is top → bottom only: api → services → models ← repositories. See CONTRIBUTING.md.
