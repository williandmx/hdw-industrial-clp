# Project name

> One-sentence description of what this project does and who it is for.

## Purpose

Describe the problem this project solves, its main features and where it runs.

## Setup

Prerequisites: Git, Docker, and the runtime for your stack (Python 3.12 and/or Node 20).

```bash
git clone <repo-url>
cd <repo-name>
cp .env.example .env   # fill in local values; never commit .env
```

Python:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

JS / TS:

```bash
npm ci
```

## Run

```bash
docker compose up --build
```

Or run the app directly with your stack's command (for example `python -m src` or `npm run dev`).

## Test

```bash
pytest tests/ --cov=src        # Python
npm test                       # JS / TS
```

## Project structure

```
.
├── .github/            # Workflows, PR and issue templates, labeler config
├── src/
│   ├── api/            # Presentation: routes, controllers, views
│   ├── services/       # Application: use cases, business rules
│   ├── models/         # Domain: entities, schemas
│   ├── repositories/   # Infrastructure: DB, HTTP clients, external APIs
│   └── config/         # Settings from environment variables
├── tests/
│   ├── unit/
│   └── integration/
├── Dockerfile
├── docker-compose.yml
├── CONTRIBUTING.md     # Branching, commits, PR rules
└── AGENTS.md           # Rules for AI coding agents
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).
