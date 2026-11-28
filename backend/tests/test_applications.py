from app.extensions import db
from app.models import (
    ApplicationDecision,
    AuditLog,
    Department,
    OfficerProfile,
    Role,
    User,
)

from .test_documents import PDF, second_citizen, upload

FORM = {"applicant_name": "Asha Demo", "address": "1 Sample Street",
        "date_of_birth": "1990-01-01", "resides_in_demo_state": True}


def start(client, headers, slug="residence-certificate"):
    r = client.post("/api/v1/applications", json={"service_slug": slug}, headers=headers)
    assert r.status_code == 201, r.json
    return r.json["application"]


def ready(client, headers):
    """A complete residence draft. Returns (application id, document ids)."""
    app_id = start(client, headers)["id"]
    base = f"/api/v1/applications/{app_id}"
    assert client.patch(base, json={"form_data": FORM}, headers=headers).status_code == 200
    ids = []
    for category in ("identity", "address"):
        r = upload(client, headers, PDF + category.encode(), f"{category}.pdf", category)
        ids.append(r.json["document"]["id"])
        client.post(f"{base}/documents", json={"document_id": ids[-1]}, headers=headers)
    return app_id, ids


def submit(client, headers, app_id, consent=True):
    return client.post(f"/api/v1/applications/{app_id}/submit", json={"consent": consent},
                       headers=headers)


def test_submission_needs_fields_documents_and_consent(client, login):
    h = login("citizen@demo.example")
    draft = start(client, h)
    assert draft["reference"].startswith("JS-1") and draft["status"] == "DRAFT"
    r = submit(client, h, draft["id"])
    assert r.status_code == 422 and "identity" in r.json["error"]["fields"]["documents"]
    app_id, _ = ready(client, h)
    assert app_id == draft["id"]  # one draft per service
    assert submit(client, h, app_id, False).json["error"]["code"] == "consent_required"
    assert client.get("/api/v1/consents", headers=h).json["items"] == []


def test_submit_records_history_consent_notification_and_audit(client, login):
    h = login("citizen@demo.example")
    app_id, docs = ready(client, h)
    result = submit(client, h, app_id).json["application"]
    assert result["status"] == "OFFICER_REVIEW"
    assert [e["status"] for e in result["history"]] == [
        "DRAFT", "SUBMITTED", "AI_VERIFICATION", "OFFICER_REVIEW"]
    assert len(client.get("/api/v1/consents", headers=h).json["items"]) == 2
    assert client.get("/api/v1/notifications", headers=h).json["unread"] == 2
    client.post("/api/v1/notifications/read-all", headers=h)
    assert client.get("/api/v1/notifications", headers=h).json["unread"] == 0
    assert db.session.query(AuditLog).filter_by(action="application.submitted").count() == 1
    assert db.session.query(ApplicationDecision).count() == 0

    base = f"/api/v1/applications/{app_id}"
    assert submit(client, h, app_id).status_code == 409
    assert client.patch(base, json={"form_data": FORM}, headers=h).status_code == 409
    assert client.delete(base, headers=h).status_code == 409
    assert client.delete(f"/api/v1/documents/{docs[0]}", headers=h).status_code == 409


def test_citizen_cannot_touch_another_citizens_application_or_documents(client, login):
    a = login("citizen@demo.example")
    app_id, docs = ready(client, a)
    b = second_citizen(client)
    base = f"/api/v1/applications/{app_id}"
    assert client.get(base, headers=b).status_code == 404
    assert client.patch(base, json={"form_data": {}}, headers=b).status_code == 404
    assert submit(client, b, app_id).status_code == 404
    assert client.delete(base, headers=b).status_code == 404
    own = start(client, b)["id"]
    r = client.post(f"/api/v1/applications/{own}/documents", json={"document_id": docs[0]},
                    headers=b)
    assert r.status_code == 404
    submit(client, a, app_id)
    consent = client.get("/api/v1/consents", headers=a).json["items"][0]["id"]
    assert client.post(f"/api/v1/consents/{consent}/revoke", headers=b).status_code == 404


def test_officer_access_follows_submission_consent_and_department(client, login):
    citizen = login("citizen@demo.example")
    officer = login("officer@demo.example")  # Revenue department
    other = User(email="mun@demo.example", full_name="Municipal Officer", role=Role.OFFICER)
    other.set_password("Synthetic-pass-123")
    municipal = db.session.query(Department).filter_by(code="MUN").one()
    db.session.add(OfficerProfile(user=other, department=municipal, employee_code="M1"))
    db.session.commit()
    outsider = login("mun@demo.example")

    app_id, docs = ready(client, citizen)
    url = f"/api/v1/documents/{docs[0]}/content"
    assert client.get(url, headers=officer).status_code == 404  # still a draft
    submit(client, citizen, app_id)
    assert client.get(url, headers=officer).status_code == 200
    assert client.get(url, headers=outsider).status_code == 404

    consent = next(c for c in client.get("/api/v1/consents", headers=citizen).json["items"]
                   if c["document_id"] == docs[0])
    client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=citizen)
    assert client.get(url, headers=officer).status_code == 404
    client.post(f"/api/v1/consents/{consent['id']}/grant", headers=citizen)
    assert client.get(url, headers=officer).status_code == 200


def test_form_validation_and_expired_documents(client, login):
    h = login("citizen@demo.example")
    app_id = start(client, h)["id"]
    r = client.patch(f"/api/v1/applications/{app_id}", headers=h, json={
        "form_data": {"date_of_birth": "2999-01-01", "resides_in_demo_state": "yes", "x": 1}})
    assert r.status_code == 422
    assert set(r.json["error"]["fields"]) == {"date_of_birth", "resides_in_demo_state", "x"}
    doc = upload(client, h, expires_on="2000-01-01").json["document"]
    assert doc["is_expired"]
    r = client.post(f"/api/v1/applications/{app_id}/documents", headers=h,
                    json={"document_id": doc["id"]})
    missing = r.json["application"]["missing"]
    assert missing["expired"] == ["id.pdf"] and "identity" in missing["documents"]


def test_discard_draft_and_delete_attached_draft_document(client, login):
    h = login("citizen@demo.example")
    app_id, docs = ready(client, h)
    assert client.delete(f"/api/v1/documents/{docs[0]}", headers=h).status_code == 204
    assert client.delete(f"/api/v1/applications/{app_id}", headers=h).status_code == 204
    assert client.get("/api/v1/applications", headers=h).json["items"] == []


def test_only_citizens_use_citizen_endpoints(client, login):
    for email in ("officer@demo.example", "admin@demo.example"):
        h = login(email)
        for path in ("/api/v1/documents", "/api/v1/applications", "/api/v1/consents"):
            assert client.get(path, headers=h).status_code == 403


def test_eligibility_is_deterministic_guidance(client):
    url = "/api/v1/services/welfare-scheme/eligibility-check"

    def check(answers):
        return client.post(url, json={"answers": answers}).json

    ok = check({"resides_in_demo_state": True, "annual_income": 250000})
    assert ok["outcome"] == "conditions_met" and "officer" in ok["note"]
    assert check({"resides_in_demo_state": True,
                  "annual_income": 250001})["outcome"] == "conditions_not_met"
    assert check({"resides_in_demo_state": True})["outcome"] == "more_information_needed"
    assert check({"resides_in_demo_state": "true",
                  "annual_income": "1"})["outcome"] == "more_information_needed"
    assert ok["policy"]["version"] == 1 and ok["is_sample"]
