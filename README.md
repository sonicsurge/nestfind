# Nestfind

Student housing near Kenyan universities. Monorepo: Django REST API + Next.js + PostgreSQL.

## Prerequisites

- Python 3.12+ (3.14 works locally)
- Node.js 20+
- Docker + Docker Compose

## Quick start

```bash
# 1. Environment
cp .env.example .env

# 2. Postgres
docker compose up -d

# 3. Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py runserver
```

In another terminal:

```bash
# 4. Frontend
cd frontend
npm install
npm run dev
```

- API health: [http://127.0.0.1:8000/api/v1/health/](http://127.0.0.1:8000/api/v1/health/) → `{"status":"ok"}`
- App: [http://localhost:3000](http://localhost:3000)

```bash
curl -s http://127.0.0.1:8000/api/v1/health/
```

## Project layout

| Path | Role |
|------|------|
| `backend/` | Django 5 + DRF (`config/`, `apps/core`) |
| `frontend/` | Next.js App Router (TypeScript + Tailwind) |
| `docker-compose.yml` | PostgreSQL 16 |
| `docs/sdlc/` | SDLC + PR roadmap / tickets |

## Tests & lint

```bash
# Backend
cd backend && source .venv/bin/activate
ruff check .
pytest

# Frontend
cd frontend
npm run lint
npm run typecheck
```

CI runs the same checks on push via `.github/workflows/ci.yml`.

## Docs

Start at [`docs/README.md`](docs/README.md) and the [PR roadmap](docs/sdlc/prs/PR-Roadmap.md).
