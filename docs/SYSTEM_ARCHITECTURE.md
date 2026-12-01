# JanSetu AI: System Architecture

"Verify Once. Apply Anywhere. Process Intelligently."

Status key: **[built]** exists and is tested; **[planned]** design only.

## Components
```
Browser (React SPA) --/api--> nginx --> Flask API --> PostgreSQL        [built]
                                           |--> Redis (rate limits)     [built]
                                           |--> Redis (Celery broker) --> Celery worker  [built]
                                           |--> private volume or S3 (documents) [built]
                                           |--> ChromaDB (server in Compose) [built]
                                           |--> Tesseract OCR; optional LLM  [built; LLMs tested with stubs only]
```

## Backend layout
```
app/
  api/        HTTP blueprints: parse, authorise, call a service, serialise
  services/   business logic (auth, audit)
  models/     SQLAlchemy models
  schemas/    Pydantic request models
  security/   RBAC decorators and resource-level access rules
  adapters/   external systems behind interfaces (mailer; storage, scanner; later OCR, LLM, DigiLocker)
```

## Decisions
| # | Decision | Reason |
|---|----------|--------|
| 1 | Access token held in browser memory; refresh token in an httpOnly cookie with CSRF double-submit | Scripts cannot read the long-lived credential |
| 2 | Refresh tokens rotate; used ones are revoked | Limits replay |
| 3 | `token_version` on each user | Password reset or deactivation ends every session immediately |
| 4 | Role is read from the database on each request, not trusted from the token | Role changes apply at once |
| 5 | Zustand for session state, React Query for server data | Less boilerplate than Redux here |
| 6 | shadcn-style components kept in the repo | shadcn's model is owned source code |
| 7 | Deterministic rule engine decides eligibility; LLMs only extract and explain | Explainable and testable |
| 8 | No code path lets AI set APPROVED or REJECTED | Official decisions need an attributable officer |
| 10 | Document storage behind an adapter: private volume by default, any S3 server optionally | Upstream MinIO was archived in Feb 2026 |
| 9 | External integrations are adapters; unavailable ones are labelled mocks | No false claims of live integration |

## AI layer [built]
| Concern | Default | Alternative | Switch |
|---|---|---|---|
| OCR | Tesseract (eng+hin); PDF text layer first | another class with `read()` | code |
| Embeddings | lexical hashing (word match) | sentence-transformers (**untested**) | EMBEDDINGS, then `knowledge-reindex` |
| Answer wording | none: quotes passages | Ollama or OpenAI (**stub tested**) | LLM_PROVIDER, LLM_MODEL |
| Speech | browser Web Speech API | server adapter not built | n/a |

Intent detection, service matching and field extraction are keyword and pattern rules.
Eligibility uses the rule engine. LangChain is not used: the pipeline is small enough to own.
A model answer is accepted only if it cites supplied sources and every number in it appears in them.
This does **not** prove the wording is faithful, so sources are shown with model answers.

## Application lifecycle [built; including officer actions]
`DRAFT -> SUBMITTED -> AI_VERIFICATION -> OFFICER_REVIEW`
`OFFICER_REVIEW -> CORRECTION_REQUIRED -> RESUBMITTED -> AI_VERIFICATION`
`OFFICER_REVIEW -> APPROVED | REJECTED -> COMPLETED`
`services/workflow.py` is the only table of transitions. Officer transitions require an active
officer of the application's department; automation can never reach APPROVED or REJECTED.

Verification runs in one transaction with the application row locked, so repeats do nothing.
A lost task is re-queued every minute. If the checks themselves fail, the application still reaches
an officer with completeness "unknown". Assignment picks the least loaded officer of the department.
Overdue reviews are flagged (never decided). The 15 day target on sample services is invented
demo data, not a legal deadline.

## Administration and analytics [built]
Rules are immutable per policy version; a submitted application keeps its version, and a draft
must move to the current one before it can be sent. Required
documents and form fields are **not** versioned, so existing fields cannot be removed or retyped.
Analytics are computed on request from stored records over applications first submitted in the
period. Average time is first submission to final decision, including time waiting for the citizen.
Document status counts cover the whole vault. Rows with `is_simulated` are excluded unless asked
for, and are always excluded from officer queues, assignment, escalation and retries.

## Operations [built]
Uploads pass a scanner adapter (`clamd` protocol). A daily task applies opt-in retention. Staff pages
are loaded on demand. Chroma sits on an internal network of its own.
