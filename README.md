# JanSetu AI

Prototype of an AI-assisted government services platform. **Phases 1 to 5 of 6.** Synthetic data and
sample policies only; not an official government system.

## Start with Docker Compose
```sh
./scripts/make-env.sh                 # creates .env with random secrets and a demo password
docker compose up --build -d
docker compose exec backend flask --app wsgi seed
```
Open http://localhost:8080 (API docs: http://localhost:8080/api/docs/).

> The Compose setup passes `docker compose config` but has **not been built or run** yet
> (the build workspace could not download images). Treat the first run as a test.

## Sample documents for a demo
```sh
docker compose exec backend flask --app wsgi sample-documents /tmp/samples
docker compose cp backend:/tmp/samples ./samples
```
Apply as "Asha Demo", born 1990-01-01, address "12 Sample Street". Use `address-matching.pdf` for a
clean report, or `address-different.pdf` to show a flagged mismatch.

## Demo accounts
Password: `DEMO_PASSWORD` in `.env`.

| Role | Email |
|---|---|
| Citizen | citizen@demo.example |
| Officer | officer@demo.example |
| Admin | admin@demo.example |

## The full demo journey
1. Citizen: ask the assistant, upload the sample documents, apply, consent, submit.
2. Officer: open the application, read the report, open the original documents, request a correction.
3. Citizen: read the reason, correct, resubmit.
4. Officer: approve or reject with a reason, then mark processing complete.
5. Citizen: see the status and reason. Admin: see the audit log and analytics.

## Analytics demo data
```sh
docker compose exec backend flask --app wsgi seed-analytics
```
Adds 120 **simulated** applications, hidden from analytics unless "Include simulated demo data" is
ticked, and never shown to officers.

## Updating from an earlier package
Keep your `.env`, run `docker compose up --build -d` (runs migrations), then run `seed` again to add
anything missing (form fields, sample rules, sample guidelines).

## Background processing
The `worker` service runs pre-verification (Celery), retries lost submissions every minute and flags
overdue reviews every five minutes. Without a worker, set `TASKS_MODE=inline` for local use.
If applications stay "Submitted", check `docker compose logs worker`.

## Assistant and AI settings
By default no language model is used: the assistant quotes the loaded sources.
- Local model: run Ollama, pull a model, set `LLM_PROVIDER=ollama` and `LLM_MODEL=<name>`. Ollama must
  accept connections from the containers (`OLLAMA_URL`).
- OpenAI: `LLM_PROVIDER=openai`, `LLM_MODEL`, `OPENAI_API_KEY` (sends questions off-site).
- Meaning-based search: install `requirements-ai.txt` in the backend image, set
  `EMBEDDINGS=sentence-transformers`, then run `flask --app wsgi knowledge-reindex`.
If the assistant finds nothing after containers are recreated, run `knowledge-reindex`.

## Document storage
Default: a private Docker volume. For an S3-compatible server set `STORAGE_BACKEND=s3`, `S3_BUCKET`,
`S3_ENDPOINT_URL` and the `AWS_*` keys in `.env`; create the private bucket first.

## Demo reset (erases all data; refused when APP_ENV=production)
```sh
docker compose exec backend flask --app wsgi demo-reset
```

## Development
Needs Python 3.13, Node 22, PostgreSQL 16, Tesseract with `eng` and `hin` data (Redis optional).
```sh
# backend
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt
export TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/jansetu_test
pytest && ruff check .          # tests drop all tables in the _test database

export APP_ENV=development COOKIE_SECURE=false REDIS_URL=memory:// TASKS_MODE=inline \
  DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/jansetu_dev \
  SECRET_KEY=$(openssl rand -hex 32) JWT_SECRET_KEY=$(openssl rand -hex 32) DEMO_PASSWORD=choose-one-1
flask --app wsgi db upgrade && flask --app wsgi seed && flask --app wsgi run

# frontend (second terminal)
cd frontend && npm ci && npm run dev      # proxies /api to 127.0.0.1:5000
npm run typecheck && npm run lint && npm test && npm run build
```
Browser smoke test: `BASE_URL=http://localhost:8080 DEMO_PASSWORD=... python e2e/smoke.py`
(creates test accounts and files; use a demo database).

## Deployment
Before any non-local use: terminate TLS in front of the frontend, set `APP_ENV=production` and
`COOKIE_SECURE=true`, configure a real mail adapter, create the first administrator through a
controlled process (not built yet; demo seeding is disabled in production), back up PostgreSQL,
and work through `docs/SECURITY.md`.

## Documents
See `docs/` and `DEVELOPMENT_PROGRESS.md`.
