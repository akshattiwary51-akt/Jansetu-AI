# Security

## In place (Phase 1)
- Passwords hashed with Werkzeug scrypt; minimum 10 characters with a letter and a digit.
- Short-lived access tokens; rotating httpOnly refresh cookie with CSRF protection.
- Server-side role checks on every protected route; self-registration cannot choose a role.
- Same response for unknown email and wrong password; same for password-recovery requests.
- Rate limits on auth endpoints.
- SQLAlchemy parameterised queries; React escapes output; security headers and CSP from nginx.
- Audit log for registration, sign-in success and failure, sign-out, password and account changes.
- Secrets come from the environment; production refuses to start with missing or weak secrets.
- Synthetic data only. Demo accounts are created only by the explicit seed command.

## Required before real use
- TLS termination (set `COOKIE_SECURE=true`). The Compose file serves plain HTTP for local use.
- Real email or SMS adapter for recovery. The current mailer is a **mock** that logs in development.
- MFA for officer and admin accounts.
- Database-level protection making audit_logs append only.
- Independent security assessment and compliance review (for India, the DPDP Act 2023).

## Known limitations
- Registration reveals whether an email already has an account (409). Email verification would fix this.
- Sign-in is throttled per address and, for failed attempts, per account.
- Signing out ends every session of the account, on all devices.
- Officer access is department-scoped on every officer endpoint.

## Documents and consent (Phase 2)
- Type is decided by file signature; 10 MB limit; random object keys; files readable only by the app user.
- Content is served only through an authorised endpoint, with `no-store`, `nosniff` and sandbox headers.
- Unauthorised requests get the same 404 as missing documents; denials are audited.
- Officers need: submitted application, their department, document attached, consent not revoked.
- Administrators cannot open citizen documents.
- Attaching grants nothing; consent is recorded at submission and can be revoked.
- Limitations: malware scanning only when `SCANNER=clamav`; no application-level encryption at
  rest (use encrypted disks or server-side encryption); the signature check does not prove a file is
  well formed; revocation cannot recall a copy already downloaded; retention is opt-in (see DEPLOYMENT.md).

## AI (Phase 3)
- OCR output is never treated as proof of authenticity; citizen confirmation is not verification.
- Long ID numbers are masked in stored extracted text and fields (pattern based, can miss formats).
  The original uploaded file still contains them.
- Policy passages matching injection patterns are excluded. This is a heuristic; the main defences
  are that the model has no tools, treats passages as data, and its output is checked.
- Only administrators upload policy documents; versions are never overwritten.
- Conversations are not stored.
- LLM_PROVIDER=openai sends questions (which may contain personal data) to an external service.
- Browser voice input may send audio to the browser vendor.
- OCR runs inside the web request with page, pixel and time limits; move it to Celery before load.

## Verification (Phase 4)
- Report reasons say what differs, never the values.
- Citizens see completeness and missing documents only; duplicate and shared-file flags are for
  officers. Officers see only their department; every view is audited.
- Documents with withdrawn consent are not read or shown. Submitted form details remain visible.
- While a correction is open, officers do not see the citizen's unsent edits.
- "Passed" for a document means uploaded and readable. It does not show it is the right kind of
  document or genuine.

## Official decisions
- Only an active officer of the department who is assigned to the application can decide.
- Reason, officer, time and the report shown are stored; the action is audited.
- A decision based on an outdated report is refused.
- If consent for an attached document is withdrawn, only a correction request is possible.
- The "I inspected" box is an attestation. The system does not prove documents were opened.
- Any officer of a department can reassign its applications (audited). There is no supervisor role.
- Citizens see decision, reason and messages addressed to them, never internal notes or officer names.
- Administrators see aggregates and configuration, not application contents or documents.

## Upload scanning
`SCANNER=clamav` fails closed. `SCANNER=none` does not scan. Scanning does not prove a file is safe.

## Hardening
- API responses are `no-store` and `nosniff`; HSTS in production.
- Default limit 600 requests a minute per address; sign-in per address (configurable) plus 30 failed
  attempts an hour per account. Someone who knows an email can therefore lock that account for up
  to an hour.
- Containers for backend and worker drop all capabilities.

## Known unfixed dependency advisories (checked 1 Dec 2026)
ChromaDB 1.5.9 server: CVE-2026-45829 and -45833 (code execution), -45830 and -45831 (missing
authorisation checks). pip-audit lists no fixed version. Mitigation: no published port; its network
is internal and shared only with backend and worker; it holds only search vectors and IDs for policy documents, no citizen
records. This reduces exposure but does not remove the flaws. Re-check with
`pip-audit -r requirements.txt` and upgrade when a fix is released, or replace it.
`npm audit` reported no vulnerabilities.

## Review on 1 Dec 2026
A second AI agent, not shown the author's conclusions, reviewed the code. This is **not** an
independent human audit or penetration test. It reported six problems, all now fixed with tests:
extreme PDF page sizes exhausting memory; slow patterns and file reading blocking the API;
unbounded verification retries; reset tokens logged by default Compose settings; undetected reuse
of a rotated refresh token; drafts accepted by closed services.

Controls added: page size and aspect limits, 45 s per file, 10 documents per application,
at most 2 files read at once per web process, file reading skipped after 3 failed attempts,
2 GB container memory limit, session maximum of `SESSION_MAX_DAYS`.

Still open: text extraction from a hostile PDF runs inside the web process and the PDF library has
no memory or time limit of its own. Moving it to an isolated worker is recommended.

## Not built
Multi-factor sign-in, encryption of files by the application, account erasure requests.
