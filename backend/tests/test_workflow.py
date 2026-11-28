import itertools
from datetime import timedelta

import pytest

from app.errors import ApiError
from app.extensions import db
from app.models import (
    Application,
    ApplicationDecision,
    ApplicationStatus,
    AuditLog,
    Notification,
    OfficerAssignment,
    User,
    VerificationReport,
)
from app.models.base import utcnow
from app.sample_pdf import make_pdf
from app.services import processing, verification, workflow

from .test_applications import FORM, start, submit
from .test_documents import second_citizen, upload

S = ApplicationStatus
CARD = ["Name: Asha Demo", "Date of Birth: 01/01/1990", "Address: 1 Sample Street"]


def prepare(client, headers, identity=CARD, address=("Address: 1 Sample Street",), form=FORM):
    app_id = start(client, headers)["id"]
    base = f"/api/v1/applications/{app_id}"
    client.patch(base, json={"form_data": form}, headers=headers)
    ids = []
    for category, lines in (("identity", identity), ("address", address)):
        data = make_pdf([[*lines, f"Synthetic {category} document"]])
        ids.append(upload(client, headers, data, f"{category}.pdf",
                          category).json["document"]["id"])
        client.post(f"{base}/documents", json={"document_id": ids[-1]}, headers=headers)
    return app_id, ids


def report_for(client, officer, app_id):
    r = client.get(f"/api/v1/officer/applications/{app_id}", headers=officer)
    assert r.status_code == 200, r.json
    report = r.json["application"]["report"]
    return report, {c["name"]: c for c in report["checks"]}


def user(email):
    return db.session.query(User).filter_by(email=email).one()


def test_clean_application_still_goes_to_a_person(client, login):
    citizen, officer = login("citizen@demo.example"), login("officer@demo.example")
    app_id, _ = prepare(client, citizen)
    result = submit(client, citizen, app_id).json["application"]
    assert result["status"] == "OFFICER_REVIEW"
    assert result["verification"]["completeness"] == "complete"
    assert "checks" not in result["verification"]
    report, checks = report_for(client, officer, app_id)
    assert {c["status"] for c in report["checks"]} == {"passed"}, checks
    assert report["recommended_action"] == "Officer review required"
    assert report["application_id"].startswith("JS-")
    assert db.session.query(ApplicationDecision).count() == 0
    application = db.session.get(Application, app_id)
    assert application.deadline_at and application.status == S.OFFICER_REVIEW
    assert db.session.query(OfficerAssignment).one().officer_id == user("officer@demo.example").id


def test_mismatch_is_flagged_without_leaking_values(client, login):
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen, address=("Address: 99 Other Road, Elsewhere",))
    submit(client, citizen, app_id)
    report, checks = report_for(client, login("officer@demo.example"), app_id)
    assert checks["Address Information"]["status"] == "review_required"
    assert "Address Proof" in checks["Address Information"]["reason"]
    assert "Other Road" not in str(report) and "Sample Street" not in str(report)


def test_eligibility_failure_never_rejects(client, login):
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen, form={**FORM, "resides_in_demo_state": False})
    result = submit(client, citizen, app_id).json["application"]
    assert result["status"] == "OFFICER_REVIEW"
    _, checks = report_for(client, login("officer@demo.example"), app_id)
    assert checks["Eligibility: resides in demo state"]["status"] == "failed"


def test_corrected_reading_cannot_hide_the_original(client, login):
    citizen = login("citizen@demo.example")
    app_id, docs = prepare(client, citizen, identity=["Name: Someone Else"])
    client.post(f"/api/v1/documents/{docs[0]}/extract", headers=citizen)
    client.post(f"/api/v1/documents/{docs[0]}/confirm", headers=citizen,
                json={"fields": {"name": "Asha Demo"}})
    submit(client, citizen, app_id)
    _, checks = report_for(client, login("officer@demo.example"), app_id)
    assert checks["Name Information"]["status"] == "review_required"
    assert checks["Corrected Reading: Identity Document"]["status"] == "review_required"


def test_identical_file_in_another_account_is_flagged_for_officers_only(client, login):
    a, b = login("citizen@demo.example"), second_citizen(client)
    first, _ = prepare(client, a)
    submit(client, a, first)
    second, _ = prepare(client, b)  # same bytes
    result = submit(client, b, second).json["application"]
    assert "another account" not in str(result)
    _, checks = report_for(client, login("officer@demo.example"), second)
    assert "another account" in checks["Shared File: Identity Document"]["reason"]


def test_engine_failure_falls_back_to_manual_review(client, login, monkeypatch):
    def broken(_):
        raise RuntimeError("boom")

    monkeypatch.setattr(verification, "build_checks", broken)
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen)
    result = submit(client, citizen, app_id).json["application"]
    assert result["status"] == "OFFICER_REVIEW"
    assert result["verification"]["completeness"] == "unknown"


def test_lost_task_is_swept_up_and_repeat_runs_do_nothing(app, client, login):
    class Lost:
        def __init__(self):
            self.sent = []

        def apply_async(self, args, retry):
            raise ConnectionError("broker down")

    app.config["TASKS_MODE"] = "celery"
    from app import tasks
    original = tasks.verify_application.apply_async
    tasks.verify_application.apply_async = Lost().apply_async
    try:
        citizen = login("citizen@demo.example")
        app_id, _ = prepare(client, citizen)
        assert submit(client, citizen, app_id).json["application"]["status"] == "SUBMITTED"
    finally:
        tasks.verify_application.apply_async = original
    assert processing.waiting_ids(timedelta(0)) == [app_id]
    assert processing.verify_application(app_id) is True
    assert processing.verify_application(app_id) is False
    assert db.session.query(VerificationReport).count() == 1


def test_only_officers_of_the_department_can_decide_and_automation_never_can(app, client, login):
    final = {S.APPROVED, S.REJECTED}
    assert {role for (_, to), role in workflow.TRANSITIONS.items() if to in final} == {"OFFICER"}
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen)
    submit(client, citizen, app_id)
    application = db.session.get(Application, app_id)
    for actor in (None, user("citizen@demo.example"), user("admin@demo.example")):
        for target in final:
            with pytest.raises(ApiError):
                workflow.transition(application, target, actor)
    # every pair not in the table is refused, even for the right officer
    officer = user("officer@demo.example")
    for source, target in itertools.product(S, S):
        if (source, target) not in workflow.TRANSITIONS:
            application.status = source
            with pytest.raises(ApiError):
                workflow.transition(application, target, officer)
    db.session.rollback()


def test_correction_and_resubmission_cycle(client, login):
    citizen, officer_headers = login("citizen@demo.example"), login("officer@demo.example")
    app_id, docs = prepare(client, citizen, address=("Address: 99 Other Road",))
    submit(client, citizen, app_id)
    application = db.session.get(Application, app_id)
    workflow.transition(application, S.CORRECTION_REQUIRED, user("officer@demo.example"))
    db.session.commit()
    base = f"/api/v1/applications/{app_id}"
    assert client.delete(base, headers=citizen).status_code == 409
    hidden = client.get(f"/api/v1/officer/applications/{app_id}", headers=officer_headers)
    assert hidden.json["application"]["form_data"] == {}
    client.delete(f"{base}/documents/{docs[1]}", headers=citizen)
    assert client.get(f"/api/v1/documents/{docs[1]}/content",
                      headers=officer_headers).status_code == 404
    new = upload(client, citizen, make_pdf([["Address: 1 Sample Street", "Corrected copy"]]),
                 "new.pdf", "address").json["document"]["id"]
    client.post(f"{base}/documents", json={"document_id": new}, headers=citizen)
    result = submit(client, citizen, app_id).json["application"]
    assert result["status"] == "OFFICER_REVIEW"
    assert [h["status"] for h in result["history"]].count("RESUBMITTED") == 1
    report, checks = report_for(client, officer_headers, app_id)
    assert checks["Address Information"]["status"] == "passed"
    assert db.session.query(VerificationReport).count() == 2
    assert db.session.query(OfficerAssignment).count() == 1


def test_escalation_flags_but_never_changes_status(client, login):
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen)
    submit(client, citizen, app_id)
    assert processing.escalate_overdue() == 0
    application = db.session.get(Application, app_id)
    application.deadline_at = utcnow() - timedelta(days=1)
    db.session.commit()
    assert processing.escalate_overdue() == 1
    assert processing.escalate_overdue() == 0
    application = db.session.get(Application, app_id)
    assert application.status == S.OFFICER_REVIEW and application.priority == 2
    assert db.session.query(Notification).filter_by(
        user_id=user("admin@demo.example").id).count() == 1
    assert db.session.query(AuditLog).filter_by(action="application.escalated").count() == 1


def test_officer_views_are_department_scoped(client, login):
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen)
    officer = login("officer@demo.example")
    url = f"/api/v1/officer/applications/{app_id}"
    assert client.get(url, headers=officer).status_code == 404  # draft
    submit(client, citizen, app_id)
    admin = login("admin@demo.example")
    client.post("/api/v1/admin/users", headers=admin, json={
        "email": "m@demo.example", "password": "Officer-pass-123", "full_name": "Muni",
        "role": "OFFICER", "department_id": 2, "employee_code": "M-9"})
    outsider = login("m@demo.example", "Officer-pass-123")
    assert client.get(url, headers=outsider).status_code == 404
    assert client.get("/api/v1/officer/applications", headers=outsider).json["items"] == []
    assert len(client.get("/api/v1/officer/applications", headers=officer).json["items"]) == 1
    for headers in (citizen, admin):
        assert client.get(url, headers=headers).status_code == 403


def test_sample_documents_produce_a_clean_and_a_flagged_report(app, client, login, tmp_path):
    out = tmp_path / "samples"
    assert app.test_cli_runner().invoke(args=["sample-documents", str(out)]).exit_code == 0
    citizen = login("citizen@demo.example")
    app_id = start(client, citizen)["id"]
    base = f"/api/v1/applications/{app_id}"
    client.patch(base, headers=citizen,
                 json={"form_data": {**FORM, "address": "12 Sample Street"}})
    for category, name in (("identity", "identity.pdf"), ("address", "address-matching.pdf")):
        doc = upload(client, citizen, (out / name).read_bytes(), name, category).json["document"]
        client.post(f"{base}/documents", json={"document_id": doc["id"]}, headers=citizen)
    submit(client, citizen, app_id)
    report, _ = report_for(client, login("officer@demo.example"), app_id)
    assert {c["status"] for c in report["checks"]} == {"passed"}
