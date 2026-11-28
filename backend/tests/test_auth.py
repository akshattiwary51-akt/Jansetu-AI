from datetime import timedelta

from flask_jwt_extended import create_access_token

from app.extensions import db
from app.models import AuditLog, PasswordResetToken, User

from .conftest import PASSWORD

NEW = {"email": "New.Person@demo.example", "password": "Another-pass-456",
       "full_name": "New Person"}


def csrf(client):
    return {"X-CSRF-TOKEN": client.get_cookie("csrf_refresh_token", path="/").value}


def test_register_creates_citizen_with_hashed_password(client):
    r = client.post("/api/v1/auth/register", json=NEW)
    assert r.status_code == 201
    assert r.json["user"]["role"] == "CITIZEN"
    user = db.session.query(User).filter_by(email="new.person@demo.example").one()
    assert user.password_hash != NEW["password"]
    cookie = next(c for c in r.headers.getlist("Set-Cookie") if c.startswith("refresh_token"))
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie


def test_register_cannot_choose_role(client):
    r = client.post("/api/v1/auth/register", json={**NEW, "role": "ADMIN"})
    assert r.status_code == 422


def test_register_rejects_weak_password_and_duplicates(client):
    assert client.post("/api/v1/auth/register",
                       json={**NEW, "password": "short"}).status_code == 422
    assert client.post("/api/v1/auth/register",
                       json={**NEW, "email": "citizen@demo.example"}).status_code == 409


def test_unknown_email_and_wrong_password_look_the_same(client):
    a = client.post("/api/v1/auth/login",
                    json={"email": "citizen@demo.example", "password": "wrong-pass-1"})
    b = client.post("/api/v1/auth/login",
                    json={"email": "nobody@demo.example", "password": "wrong-pass-1"})
    assert a.status_code == b.status_code == 401
    assert a.json == b.json
    assert db.session.query(AuditLog).filter_by(action="auth.login_failed").count() == 2


def test_login_is_rate_limited(client):
    body = {"email": "citizen@demo.example", "password": "wrong-pass-1"}
    codes = [client.post("/api/v1/auth/login", json=body).status_code for _ in range(11)]
    assert codes[-1] == 429


def test_refresh_needs_csrf_and_rotates(client, login):
    login("citizen@demo.example")
    assert client.post("/api/v1/auth/refresh").status_code == 401
    old = client.get_cookie("refresh_token_cookie", path="/api/v1/auth").value
    old_csrf = csrf(client)
    assert client.post("/api/v1/auth/refresh", headers=old_csrf).status_code == 200
    client.set_cookie("refresh_token_cookie", old, path="/api/v1/auth")
    replay = client.post("/api/v1/auth/refresh", headers=old_csrf)
    assert replay.status_code == 401


def test_logout_ends_access_token_too(client, login):
    headers = login("citizen@demo.example")
    assert client.post("/api/v1/auth/logout", headers=csrf(client)).status_code == 200
    assert client.get("/api/v1/me", headers=headers).status_code == 401


def test_expired_access_token_is_rejected(client, app):
    user = db.session.query(User).filter_by(email="citizen@demo.example").one()
    token = create_access_token(identity=user, expires_delta=timedelta(seconds=-1))
    r = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and r.json["error"]["code"] == "token_expired"


def test_password_recovery_is_single_use_and_ends_sessions(app, client, login):
    sent = []

    class Capture:
        def send_password_reset(self, email, token):
            sent.append(token)

    app.extensions["mailer"] = Capture()
    old_headers = login("citizen@demo.example")
    known = client.post("/api/v1/auth/password/forgot", json={"email": "citizen@demo.example"})
    unknown = client.post("/api/v1/auth/password/forgot", json={"email": "no@demo.example"})
    assert known.status_code == unknown.status_code == 202 and known.json == unknown.json
    assert len(sent) == 1
    assert db.session.query(PasswordResetToken).one().token_hash != sent[0]
    body = {"token": sent[0], "password": "Brand-new-pass-789"}
    assert client.post("/api/v1/auth/password/reset", json=body).status_code == 200
    assert client.post("/api/v1/auth/password/reset", json=body).status_code == 400
    assert client.get("/api/v1/me", headers=old_headers).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": "citizen@demo.example", "password": PASSWORD}).status_code == 401
    login("citizen@demo.example", "Brand-new-pass-789")
