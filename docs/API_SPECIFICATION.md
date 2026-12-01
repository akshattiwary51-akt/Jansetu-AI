# API Specification

Base path `/api/v1`. JSON. Interactive docs at `/api/docs/` (implemented endpoints).
Errors: `{"error": {"code": "...", "message": "...", "fields": {...}}}`.
Auth: `Authorization: Bearer <access token>`. Refresh and logout use the cookie plus `X-CSRF-TOKEN`.

## Implemented
| Method | Path | Access |
|---|---|---|
| GET | /health, /ready | public |
| POST | /auth/register | public (always creates CITIZEN) |
| POST | /auth/login | public |
| POST | /auth/refresh | refresh cookie |
| POST | /auth/logout | refresh cookie |
| POST | /auth/password/forgot, /auth/password/reset | public |
| GET, PATCH | /me | any signed-in user |
| GET | /services, /services/{slug} | public |
| GET, POST | /admin/users | ADMIN |
| PATCH | /admin/users/{id} | ADMIN (activate / deactivate) |
| GET | /admin/departments | ADMIN |
| GET | /admin/audit-logs | ADMIN |
| POST | /services/{slug}/eligibility-check | public |
| GET, POST | /documents | CITIZEN (own) |
| GET | /documents/{id}/content | owner; OFFICER with live consent, same department |
| DELETE | /documents/{id} | owner |
| GET | /consents | CITIZEN (own) |
| POST | /consents/{id}/grant, /consents/{id}/revoke | CITIZEN (own) |
| GET, POST | /applications | CITIZEN (own) |
| GET, PATCH, DELETE | /applications/{id} | CITIZEN (own; edit and delete drafts only) |
| POST, DELETE | /applications/{id}/documents[/{document_id}] | CITIZEN (own draft) |
| POST | /applications/{id}/submit | CITIZEN (own draft, requires `consent: true`) |
| GET | /notifications | any signed-in user (own) |
| POST | /notifications/read-all | any signed-in user (own) |
| POST | /documents/{id}/extract, /documents/{id}/confirm | owner (not after submission) |
| GET | /documents/{id}/extraction | owner |
| POST | /assistant/messages | CITIZEN |
| GET, POST | /admin/knowledge-documents | ADMIN |
| PATCH | /admin/knowledge-documents/{id} | ADMIN (withdraw / restore) |
| GET | /officer/applications, /officer/applications/{id} | OFFICER (own department, read only) |

## Officer actions (officer of the application's department)
| Method and path | Notes |
|---|---|
| GET /officer/summary | counts by status, workload, services |
| GET /officer/applications | filters: status, service, assigned=me or none, from, to, page |
| GET /officer/applications/{id} | form, documents, report, comments, decisions, history |
| POST .../assign | officer_id (active officer, same department) |
| POST .../priority | 0 normal, 1 needs attention, 2 urgent |
| POST .../comments | body, is_internal (default true) |
| POST .../decision | decision, reason (10+), report_id, documents_reviewed=true; assigned officer only |
| POST .../complete | APPROVED or REJECTED to COMPLETED |

A correction request is a decision of CORRECTION_REQUIRED. 409 codes: not_assigned, stale,
consent_withdrawn, and transitions the state machine does not allow.

## Administration
| Method and path | Notes |
|---|---|
| POST /admin/departments, PUT /admin/departments/{id} | code is fixed once created |
| GET, POST /admin/services; PATCH /admin/services/{slug} | existing form fields cannot be removed or retyped |
| POST /admin/services/{slug}/policies | publishes a new rule version |
| GET /admin/analytics | from, to (up to one year), department_id, include_simulated |

## Planned
- Nothing further planned

## Limits and refusals
409 `too_many_documents`, `service_closed`, `rules_changed`; 503 `busy` when file reading is full.

## Account
POST /me/password (current_password, password): ends all sessions. Uploads return 503
`scanner_unavailable` when scanning is on and cannot answer.
