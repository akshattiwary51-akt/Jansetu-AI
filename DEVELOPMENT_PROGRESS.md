# Development Progress (28 Nov 2026)

## Phases 1 to 5: code complete; Docker run outstanding

| Check | Result |
|---|---|
| Backend tests (PostgreSQL 16, real Tesseract) | 79 passed |
| Frontend component tests | 12 passed |
| Ruff, ESLint, TypeScript | clean |
| Migrations: upgrade, downgrade one step, upgrade, drift check | passed |
| Browser test of all 12 steps: nginx, gunicorn, PostgreSQL, Redis, ChromaDB server, Celery worker | passed |
| No sideways scrolling at 360px: officer queue and review, admin pages | passed |
| Frontend build | passes with a warning: main bundle is over 500 kB |
| Service creation and editing screens | covered by API tests; in the browser only rule publishing was exercised |
| Scheduled tasks | each run once by hand in Phase 4; timing not observed |
| OCR | clean generated images and PDFs only |
| Hindi OCR, Hindi wording review | **NOT DONE** |
| Ollama, OpenAI adapters | stubbed HTTP only |
| sentence-transformers embeddings, voice | **NOT TESTED** |
| `docker compose config` | passed in Phase 4; rechecked on the packaged copy |
| `docker compose up` | **NOT RUN** (image downloads blocked) |
| Python type checking; independent security review; load testing | **NOT DONE** |

## Built
- Phase 1: schema, authentication, RBAC, audit log, admin users, design system, seed/reset.
- Phase 2: catalogue, eligibility checker, vault, consent, applications, tracking, notifications.
- Phase 3: OCR, extraction, confirmation, policy upload with versions, cited retrieval, assistant.
- Phase 4: verification engine and report, state machine, Celery processing with retry sweep,
  assignment, priority, internal deadlines, escalation flags, correction and resubmission (citizen
  side), read-only officer queue and report (pulled from Phase 5).

- Phase 5: officer decisions, correction requests, comments, reassignment, priority, completion,
  queue filters and workload; admin departments, services, versioned rules; analytics with
  separately flagged simulated data.

## Definition of Done (12 steps)
All 12 pass in one scripted browser journey (`e2e/smoke.py`) on a local, non-Docker stack.
Unauthorised document access is refused (no sign-in: 401; another citizen: 404). Decisions appear in
the audit log.

## Known limitations
- Retrieval matches words, not meaning (e.g. "cost" does not find "fee").
- A "passed" document is readable, not proven to be the right type or genuine.
- Comparison needs labelled text such as "Name:" or "Address:"; other layouts are flagged for review.
- Uploads are not scanned for malware (placeholder only).
- Required documents and form fields are not versioned.
- No supervisor role: any officer can reassign within the department.
- "I inspected the documents" is an attestation, not enforced.
- Officers do not get a priority filter; the queue is ordered by priority.
- Rules support yes/no and number fields only.

## Not built (Phase 6)
Malware scanning, retention and deletion policy, security hardening and review, first-administrator
bootstrap, performance work, deployment documentation.

## Open decisions
1. Storage server for real deployments (currently a private volume).
2. Whether to enable a language model, and which.
3. First-administrator bootstrap for production.
