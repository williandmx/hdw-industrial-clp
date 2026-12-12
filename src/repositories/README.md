# src/repositories — Infrastructure layer

Data access: database, HTTP clients, queues, file system, external APIs. The only layer that talks to storage.

Dependency direction is top → bottom only: api → services → models ← repositories. See CONTRIBUTING.md.
