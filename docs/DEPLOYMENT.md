# Deployment

**Status:** the Compose stack passes `docker compose config` but has never been built or run. The
commands below that use `docker compose` are therefore untested. Production mode, first-admin
creation, ClamAV scanning (with test signatures) and PostgreSQL dump/restore were tested without Docker.

Do not use this with real citizen data until the items under "Before real data" are done.

## 1. Settings (.env)
Run `./scripts/make-env.sh`, then change:

| Setting | Production value |
|---|---|
| APP_ENV | production |
| COOKIE_SECURE | true |
| SCANNER | clamav |
| DEMO_PASSWORD | empty |
| LOGIN_RATE_LIMIT | raise if many users share one address |
| RETENTION_CLOSED_DAYS, RETENTION_NOTIFICATION_DAYS | from your approved policy; 0 keeps all |

In production the application refuses to start without secure cookies, Redis, the Celery task mode,
rate limiting and a scanner. `ALLOW_UNSCANNED_UPLOADS=true` overrides the scanner requirement.

## 2. HTTPS
The frontend listens on `127.0.0.1:8080` over plain HTTP. Put a TLS-terminating proxy in front.
**Then fix client addresses:** nginx forwards the address it sees, which would be the proxy's, so
every user would share one rate limit. In `frontend/nginx.conf` add, with your proxy's address:
```
set_real_ip_from 10.0.0.5;
real_ip_header X-Forwarded-For;
```

## 3. Start
```sh
docker compose --profile scan up --build -d
docker compose exec backend flask --app wsgi create-admin
docker compose exec backend flask --app wsgi check-deployment
```
ClamAV downloads signatures on first start; uploads return 503 until it answers.
The API explorer at /api/docs/ is off in production. Production has no demo data. Create departments, services (untick "sample" only for real, sourced
rules), officers and policy documents from the admin screens.

**Password recovery does not work in production:** no mail provider is connected. Implement
`Mailer` in `app/adapters/mailer.py`. Officers should change their temporary password after first
sign-in (click their name).

## 4. Backup and restore
Back up the database and the documents together; encrypt backups and restrict access.
```sh
docker compose stop backend worker
docker compose exec -T postgres pg_dump -U jansetu -Fc jansetu > db.dump
docker compose run --rm --no-deps -T backend tar -C /data/documents -cf - . > documents.tar
docker compose start backend worker
```
Restore into an empty deployment:
```sh
docker compose up -d postgres
docker compose exec -T postgres pg_restore -U jansetu -d jansetu --clean --if-exists < db.dump
docker compose run --rm --no-deps -T backend tar -C /data/documents -xf - < documents.tar
docker compose up -d
docker compose exec backend flask --app wsgi knowledge-reindex
```
Test a restore before relying on it. With S3 storage, back up the bucket instead.

## 5. Retention
The worker applies retention daily, only for periods above 0. Preview first:
```sh
docker compose exec backend flask --app wsgi retention-run          # changes nothing
docker compose exec backend flask --app wsgi retention-run --apply  # irreversible
```
It does not delete vault documents, accounts, decisions, status history, audit logs or backups.
Redaction also stays absent from backups only once old backups expire.

## 6. Updating
Back up, replace the code, `docker compose up --build -d` (migrations run first).

## Before real data
- Independent security assessment and load test.
- Encryption at rest for volumes and backups (the application does not encrypt files itself).
- A mail provider; multi-factor sign-in for officers and administrators (not built).
- Log collection and alerting.
- Approved retention policy, privacy notice and a process for erasure requests (not built).
- Review the ChromaDB advisories in SECURITY.md.
