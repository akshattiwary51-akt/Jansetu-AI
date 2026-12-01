# Database Design (PostgreSQL)

All tables have an integer primary key and `created_at` / `updated_at` (UTC, timezone aware).
Source of truth: `backend/app/models/` and `backend/migrations/`.

| Table | Key columns / constraints |
|---|---|
| users | email unique; role CITIZEN, OFFICER, ADMIN; is_active; token_version |
| citizen_profiles | user_id unique FK |
| officer_profiles | user_id unique FK; department_id FK; employee_code unique |
| departments | code unique |
| government_services | slug unique; department_id; jurisdiction; form_fields JSON; processing_target_days; fee_amount nullable; fee_source; is_sample; is_active |
| service_policies | unique(service_id, version): a new version never overwrites an old one |
| eligibility_rules | service_id, policy_id; field, operator, value (JSON) |
| documents | citizen_id; sha256; object_key unique; status UPLOADED, EXTRACTED, CITIZEN_CONFIRMED, VERIFIED, REJECTED; verified_by_id required when VERIFIED |
| document_access_consents | document_id, application_id unique together; granted_at; revoked_at |
| applications | reference unique; citizen_id; service_id; department_id; status; priority; form_data JSON; deadline_at; escalated_at; is_simulated; redacted_at |
| application_documents | unique(application_id, document_id) |
| verification_reports | application_id; completeness; recommended_action |
| verification_checks | report_id; name; status passed, failed, review_required; reason |
| officer_assignments | application_id, officer_id; unassigned_at |
| application_comments | application_id, author_id; is_internal |
| application_decisions | application_id; officer_id NOT NULL; decision; reason NOT NULL; report_id (report shown to the officer) |
| application_status_history | application_id; from_status; to_status; actor_id |
| notifications | user_id; read_at |
| audit_logs | actor_id nullable; action; target; ip; details JSON; append only |
| knowledge_documents | department_id, service_id; title; version; sha256 unique; unique(title, version); is_active |
| knowledge_chunks | document_id; page; section; text; flagged (support table; ChromaDB index is derived from it) |
| revoked_tokens | jti unique; expires_at (support table) |
| password_reset_tokens | token_hash unique; expires_at; used_at (support table) |

## Access boundaries
- Citizen rows are scoped by `citizen_id = current user`.
- Officer rows are scoped by `department_id = officer's department`.
- "Tenant" is modelled as department. Multi-state tenancy would add a `tenant_id` and is not built.
