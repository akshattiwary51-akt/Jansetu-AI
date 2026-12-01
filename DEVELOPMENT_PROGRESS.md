# Development Progress (1 Dec 2026)

## All six phases built; Docker has never been run

| Check | Result |
|---|---|
| Backend tests (PostgreSQL 16, real Tesseract) | 95 passed |
| Frontend component tests | 12 passed |
| Ruff, mypy, ESLint, TypeScript | clean |
| Migrations: upgrade, downgrade one step, upgrade, drift check | passed |
| Browser journey, all 12 steps, without Docker (real ClamAV daemon with test signatures) | passed |
| Production mode: refuses unsafe settings, first-admin command, secure cookies | passed |
| PostgreSQL dump and restore | row counts matched for users, applications, audit logs |
| Timing, one user, 5,000 generated applications | queue 14 ms, analytics 385 ms (before review fixes) |
| `npm audit` | 0 after patching one development dependency |
| `pip-audit` | **ChromaDB has unfixed advisories** (see docs/SECURITY.md) |
| Security review by a second AI agent | 6 findings, fixed; fixes not re-reviewed |
| `docker compose config` | passed |
| `docker compose up`, backup commands through Compose | **NOT RUN** (image downloads blocked) |
| ClamAV with real virus signatures | **NOT TESTED** |
| Hindi OCR and wording, Ollama/OpenAI live, sentence-transformers, voice | **NOT TESTED** |
| Independent human security audit, load test | **NOT DONE** |

## Built
- Phases 1 to 4: accounts and roles, catalogue, document vault and consent, applications, OCR,
  cited assistant, verification report, background processing.
- Phase 5: officer decisions and corrections, queue, admin configuration, rule versions, analytics.
- Phase 6: malware scanning (fail closed), opt-in retention, first-admin and deployment-check
  commands, password change, production safety checks, rate limits, query and bundle improvements,
  type checking, deployment and backup guide, security review fixes.

## Definition of Done (12 steps)
All pass in `e2e/smoke.py` on a local non-Docker stack. Unauthorised document access is refused
and official decisions are in the audit log.

## Known limitations
- Retrieval matches words, not meaning.
- A "passed" document is readable, not proven to be the right type or genuine.
- Comparison needs labelled text; other layouts are flagged for review.
- No email provider, so password recovery does not work outside a local demo.
- No multi-factor sign-in, no account erasure process, no application-level file encryption.
- PDF text extraction still runs in the web process; isolate it before real use.
- Required documents are not versioned; no supervisor role; document inspection is an attestation.
- Metrics and alerting are not set up.

## Open decisions
1. Mail or SMS provider.
2. Whether to enable a language model, and which.
3. Retention periods (from an approved policy) and storage server.
4. Whether to keep ChromaDB or replace it while its advisories are unfixed.
