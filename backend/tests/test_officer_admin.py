from app.extensions import db
from app.models import Application, ApplicationDecision, AuditLog, ServicePolicy, User
from app.services.simulation import simulate

from .test_applications import start, submit
from .test_workflow import prepare

REASON = "Synthetic reason: the address proof is unreadable."


def submitted(client, login):
    citizen, officer = login("citizen@demo.example"), login("officer@demo.example")
    app_id, docs = prepare(client, citizen)
    submit(client, citizen, app_id)
    return citizen, officer, app_id, docs


def review(client, headers, app_id):
    return client.get(f"/api/v1/officer/applications/{app_id}", headers=headers).json[
        "application"]


def act(client, headers, app_id, action, **body):
    return client.post(f"/api/v1/officer/applications/{app_id}/{action}", json=body,
                       headers=headers)


def decide(client, headers, app_id, decision, **extra):
    report = review(client, headers, app_id)["report"]
    return act(client, headers, app_id, "decision", **{
        "decision": decision, "reason": REASON, "report_id": report["id"],
        "documents_reviewed": True, **extra})


def add_officer(client, login, email, code, department=1):
    client.post("/api/v1/admin/users", headers=login("admin@demo.example"), json={
        "email": email, "password": "Officer-pass-123", "full_name": email.split("@")[0],
        "role": "OFFICER", "department_id": department, "employee_code": code})
    return login(email, "Officer-pass-123")


def test_decision_is_attributed_audited_and_visible_to_citizen(client, login):
    citizen, officer, app_id, _ = submitted(client, login)
    r = decide(client, officer, app_id, "APPROVED")
    assert r.status_code == 200 and r.json["application"]["status"] == "APPROVED"
    assert r.json["application"]["decisions"][0]["officer"] == "Ravi Demo"
    row = db.session.query(ApplicationDecision).one()
    assert row.officer_id and row.report_id
    assert db.session.query(AuditLog).filter_by(action="application.decision").one().actor_id
    mine = client.get(f"/api/v1/applications/{app_id}", headers=citizen).json["application"]
    assert mine["status"] == "APPROVED" and mine["decisions"][0]["reason"] == REASON
    assert "officer" not in mine["decisions"][0]
    notes = client.get("/api/v1/notifications", headers=citizen).json["items"]
    assert "approved" in notes[0]["title"]
    assert decide(client, officer, app_id, "REJECTED").status_code == 409
    assert act(client, officer, app_id, "complete").json["application"]["status"] == "COMPLETED"


def test_decision_guards(client, login):
    citizen, officer, app_id, _ = submitted(client, login)
    assert decide(client, officer, app_id, "APPROVED", reason="short").status_code == 422
    assert decide(client, officer, app_id, "APPROVED",
                  documents_reviewed=False).status_code == 422
    assert decide(client, officer, app_id, "APPROVED", report_id=999999).json["error"][
        "code"] == "stale"
    second = add_officer(client, login, "second@demo.example", "R-2")
    assert decide(client, second, app_id, "APPROVED").json["error"]["code"] == "not_assigned"
    outsider = add_officer(client, login, "muni@demo.example", "M-2", department=2)
    others = (citizen, login("admin@demo.example"))
    for action, body in (("assign", {"officer_id": 1}), ("priority", {"priority": 2}),
                         ("comments", {"body": "x"}), ("complete", {}),
                         ("decision", {"decision": "APPROVED", "reason": REASON,
                                       "report_id": 1, "documents_reviewed": True})):
        assert act(client, outsider, app_id, action, **body).status_code == 404
        for headers in others:
            assert act(client, headers, app_id, action, **body).status_code == 403
    assert db.session.query(ApplicationDecision).count() == 0


def test_withdrawn_consent_blocks_approval_and_rejection(client, login):
    citizen, officer, app_id, _ = submitted(client, login)
    consent = client.get("/api/v1/consents", headers=citizen).json["items"][0]
    client.post(f"/api/v1/consents/{consent['id']}/revoke", headers=citizen)
    for choice in ("APPROVED", "REJECTED"):
        assert decide(client, officer, app_id, choice).json["error"][
            "code"] == "consent_withdrawn"
    assert decide(client, officer, app_id, "CORRECTION_REQUIRED").status_code == 200


def test_reassignment_priority_and_workload(client, login):
    _, officer, app_id, _ = submitted(client, login)
    second = add_officer(client, login, "second@demo.example", "R-2")
    target = db.session.query(User).filter_by(email="second@demo.example").one().id
    assert act(client, officer, app_id, "assign", officer_id=target).status_code == 200
    assert decide(client, officer, app_id, "APPROVED").status_code == 409
    queue = client.get("/api/v1/officer/applications?assigned=me", headers=second).json
    assert queue["total"] == 1
    assert act(client, officer, app_id, "assign", officer_id=1).status_code == 422
    assert act(client, second, app_id, "priority", priority=2).json["application"][
        "priority"] == 2
    summary = client.get("/api/v1/officer/summary", headers=officer).json
    assert summary["counts"] == {"OFFICER_REVIEW": 1}
    assert {w["name"]: w["open"] for w in summary["workload"]}["second"] == 1


def test_queue_filters(client, login):
    _, officer, _, _ = submitted(client, login)

    def total(query):
        return client.get(f"/api/v1/officer/applications?{query}", headers=officer).json["total"]

    assert total("status=OFFICER_REVIEW&service=residence-certificate") == 1
    assert total("status=APPROVED") == 0 and total("service=income-certificate") == 0
    assert total("from=2000-01-01") == 1 and total("to=2000-01-01") == 0
    r = client.get("/api/v1/officer/applications?from=yesterday", headers=officer)
    assert r.status_code == 422


def test_messages_and_correction_cycle_end_to_end(client, login):
    citizen, officer, app_id, _ = submitted(client, login)
    act(client, officer, app_id, "comments", body="Internal doubt about page two")
    act(client, officer, app_id, "comments", body="Please keep your phone on",
        is_internal=False)
    decide(client, officer, app_id, "CORRECTION_REQUIRED")
    base = f"/api/v1/applications/{app_id}"
    mine = client.get(base, headers=citizen).json["application"]
    assert mine["status"] == "CORRECTION_REQUIRED"
    assert [m["body"] for m in mine["messages"]] == ["Please keep your phone on"]
    assert "Internal doubt" not in str(mine)
    assert decide_status(client, officer, app_id) == 409
    answer = client.post("/api/v1/assistant/messages", headers=citizen,
                         json={"message": "Why was my application returned for correction?"})
    assert REASON in answer.json["reply"]
    assert submit(client, citizen, app_id).json["application"]["status"] == "OFFICER_REVIEW"
    r = decide(client, officer, app_id, "REJECTED")
    assert [d["decision"] for d in r.json["application"]["decisions"]] == [
        "CORRECTION_REQUIRED", "REJECTED"]


def decide_status(client, officer, app_id):
    report = review(client, officer, app_id)["report"]
    return act(client, officer, app_id, "decision", decision="APPROVED", reason=REASON,
               report_id=report["id"], documents_reviewed=True).status_code


SERVICE = {
    "slug": "demo-permit", "department_id": 1, "name": "Demo Permit",
    "description": "Synthetic permit", "jurisdiction": "Demo State",
    "instructions": "Fill the form", "processing_stages": ["Review"],
    "required_documents": ["identity"],
    "form_fields": [{"name": "age", "label": "Age", "type": "number"}],
    "policy": {"title": "SAMPLE permit rules", "source": "Synthetic",
               "rules": [{"field": "age", "operator": "gte", "value": 18,
                          "message": "SAMPLE: at least 18"}]},
}


def test_service_configuration_and_rule_versions(client, login):
    admin = login("admin@demo.example")
    bad = {**SERVICE, "policy": {**SERVICE["policy"], "rules": [
        {"field": "nope", "operator": "eq", "value": True, "message": "SAMPLE rule"}]}}
    assert client.post("/api/v1/admin/services", json=bad, headers=admin).status_code == 422
    assert client.post("/api/v1/admin/services", json=SERVICE, headers=admin).status_code == 201
    assert client.post("/api/v1/admin/services", json=SERVICE, headers=admin).status_code == 409
    url = "/api/v1/admin/services/demo-permit"
    r = client.patch(url, json={"fee_amount": "10.00"}, headers=admin)
    assert r.json["error"]["code"] == "fee_source_required"
    assert client.patch(url, json={"name": None}, headers=admin).status_code == 422
    assert client.patch(url, json={"form_fields": [
        {"name": "other", "label": "Other", "type": "text"}]}, headers=admin).status_code == 422

    citizen = login("citizen@demo.example")
    old = start(client, citizen, "demo-permit")["id"]
    rules = [{**SERVICE["policy"]["rules"][0], "value": 21, "message": "SAMPLE: at least 21"}]
    r = client.post(f"{url}/policies", headers=admin,
                    json={"title": "SAMPLE permit rules", "source": "Synthetic", "rules": rules})
    assert r.json["version"] == 2

    def check(answer):
        return client.post("/api/v1/services/demo-permit/eligibility-check",
                           json={"answers": {"age": answer}}).json

    assert check(19)["outcome"] == "conditions_not_met" and check(19)["policy"]["version"] == 2
    application = db.session.get(Application, old)  # stays on the version it started with
    assert db.session.get(ServicePolicy, application.policy_id).version == 1
    client.patch(url, json={"is_active": False}, headers=admin)
    assert client.get("/api/v1/services/demo-permit").status_code == 404
    for email in ("citizen@demo.example", "officer@demo.example"):
        assert client.get("/api/v1/admin/services", headers=login(email)).status_code == 403


def test_departments(client, login):
    admin = login("admin@demo.example")
    body = {"code": "NEW", "name": "New Department"}
    r = client.post("/api/v1/admin/departments", json=body, headers=admin)
    assert r.status_code == 201
    assert client.post("/api/v1/admin/departments", json=body,
                       headers=admin).status_code == 409
    url = f"/api/v1/admin/departments/{r.json['id']}"
    assert client.put(url, json={**body, "name": "Renamed"}, headers=admin).json[
        "name"] == "Renamed"
    assert client.put(url, json={**body, "code": "ZZ"}, headers=admin).status_code == 409


def test_analytics_separates_measured_from_simulated(client, login):
    _, officer, app_id, _ = submitted(client, login)
    decide(client, officer, app_id, "APPROVED")
    admin = login("admin@demo.example")

    def metrics(query=""):
        return client.get(f"/api/v1/admin/analytics?{query}", headers=admin).json

    real = metrics()
    assert real["totals"] == {"applications": 1, "pending": 0, "approved": 1, "rejected": 0,
                              "overdue": 0}
    assert real["average_processing_hours"] is not None and real["simulated_count"] == 0
    assert sum(d["count"] for d in real["daily_submissions"]) == 1
    assert simulate(40) == 40 and simulate(40) == 0
    assert metrics()["totals"]["applications"] == 1
    mixed = metrics("include_simulated=true&from=2026-01-01&to=2026-12-31")
    assert mixed["simulated_count"] == 40 and mixed["totals"]["applications"] == 41
    queue = client.get("/api/v1/officer/applications", headers=officer).json
    assert queue["total"] == 1
    assert "Asha" not in str(real["by_service"])
    assert client.get("/api/v1/admin/analytics?from=2020-01-01",
                      headers=admin).status_code == 422
    assert client.get("/api/v1/admin/analytics", headers=officer).status_code == 403
