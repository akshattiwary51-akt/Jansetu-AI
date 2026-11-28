# Development Roadmap

| Phase | Scope | Exit test |
|---|---|---|
| 1 Foundation | structure, Docker, models, migrations, auth, RBAC, design system | each role signs in and is blocked from the others |
| 2 Citizen portal | catalogue, profile, MinIO vault, consent, applications, tracking | citizen B cannot read citizen A's document |
| 3 AI engine | OCR, classification, extraction, RAG with citations, assistant | answers cite sources or decline |
| 4 Verification | rule engine, report, state machine, Celery | passing checks never approves |
| 5 Officer and admin | queue, review, decisions, administration, analytics | every decision has an officer and audit row |
| 6 Quality | notifications, hardening, E2E tests, performance, deployment | the 12-step demo runs from a clean start |

Public catalogue reading (from Phase 2) was pulled into Phase 1 so the public screens use real data.
