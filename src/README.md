# src

Pre-configured layered structure. Rename layers to match your stack (for example `api/` → `components/` in a React app), but keep one responsibility per layer.

| Folder | Layer | Responsibility |
|---|---|---|
| `api/` | Presentation | Routes, controllers, views, CLI |
| `services/` | Application | Use cases and business rules |
| `models/` | Domain | Entities, schemas, domain logic |
| `repositories/` | Infrastructure | DB, HTTP clients, queues, external APIs |
| `config/` | Configuration | Settings from environment variables |

Dependencies flow top → bottom, never upward.
