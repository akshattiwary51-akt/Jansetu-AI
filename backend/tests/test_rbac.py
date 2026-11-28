import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import Document, DocumentStatus, User

ADMIN_ROUTES = ["/api/v1/admin/users", "/api/v1/admin/departments", "/api/v1/admin/audit-logs"]


@pytest.mark.parametrize("path", ADMIN_ROUTES)
def test_admin_routes_are_admin_only(client, login, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers=login("citizen@demo.example")).status_code == 403
    assert client.get(path, headers=login("officer@demo.example")).status_code == 403
    assert client.get(path, headers=login("admin@demo.example")).status_code == 200


def test_admin_creates_officer_and_action_is_audited(client, login):
    admin = login("admin@demo.example")
    body = {"email": "o2@demo.example", "password": "Officer-pass-123", "full_name": "Officer Two",
            "role": "OFFICER", "department_id": 1, "employee_code": "DEMO-002"}
    r = client.post("/api/v1/admin/users", json=body, headers=admin)
    assert r.status_code == 201 and r.json["user"]["officer"]["employee_code"] == "DEMO-002"
    actions = [a["action"] for a in
               client.get("/api/v1/admin/audit-logs", headers=admin).json["items"]]
    assert "admin.user_created" in actions
    login("o2@demo.example", "Officer-pass-123")


def test_citizen_cannot_create_users(client, login):
    r = client.post("/api/v1/admin/users", json={}, headers=login("citizen@demo.example"))
    assert r.status_code == 403


def test_deactivation_ends_session_immediately(client, login):
    citizen = login("citizen@demo.example")
    admin = login("admin@demo.example")
    uid = client.get("/api/v1/me", headers=citizen).json["user"]["id"]
    r = client.patch(f"/api/v1/admin/users/{uid}", json={"is_active": False}, headers=admin)
    assert r.status_code == 200
    assert client.get("/api/v1/me", headers=citizen).status_code == 401


def test_profile_update_touches_only_own_account(client, login):
    headers = login("citizen@demo.example")
    r = client.patch("/api/v1/me", json={"phone": "+91 90000 00000"}, headers=headers)
    assert r.status_code == 200 and r.json["user"]["profile"]["phone"] == "+91 90000 00000"
    assert client.patch("/api/v1/me", json={"role": "ADMIN"}, headers=headers).status_code == 422
    assert client.patch("/api/v1/me", json={"full_name": None},
                        headers=headers).status_code == 422


def test_database_refuses_verified_document_without_verifier(app):
    citizen = db.session.query(User).filter_by(email="citizen@demo.example").one()
    db.session.add(Document(citizen_id=citizen.id, category="identity", filename="a.pdf",
                            mime_type="application/pdf", size_bytes=1, sha256="0" * 64,
                            object_key="k", status=DocumentStatus.VERIFIED))
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()
