import socketserver
import struct
import threading
from datetime import timedelta

import pytest

from app import create_app
from app.adapters.scanner import ClamAvScanner, ScannerUnavailable
from app.extensions import db
from app.models import (
    Application,
    ApplicationDecision,
    ApplicationDocument,
    ApplicationStatusHistory,
    AuditLog,
    Notification,
    User,
)
from app.models.base import utcnow
from app.services import retention

from .conftest import PASSWORD
from .test_documents import PDF, upload
from .test_officer_admin import act, decide, submitted


class FakeClamd(socketserver.BaseRequestHandler):
    """Speaks the INSTREAM framing; 'finds' any stream containing the marker."""

    def handle(self):
        stream = self.request.makefile("rb")
        assert stream.read(10) == b"zINSTREAM\0"
        data = b""
        while size := struct.unpack("!I", stream.read(4))[0]:
            data += stream.read(size)
        reply = b"stream: Test-Signature FOUND\0" if b"BAD-MARKER" in data else b"stream: OK\0"
        self.request.sendall(self.server.reply or reply)


@pytest.fixture()
def clamd():
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeClamd)
    server.reply, server.daemon_threads = None, True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_scanner_protocol_and_fail_closed(clamd):
    scanner = ClamAvScanner(*clamd.server_address, timeout=2)
    assert scanner.scan(b"x" * 200_000) is True
    assert scanner.scan(b"x BAD-MARKER") is False
    clamd.reply = b"INSTREAM size limit exceeded. ERROR\0"
    with pytest.raises(ScannerUnavailable):
        scanner.scan(b"x")
    with pytest.raises(ScannerUnavailable):
        ClamAvScanner("127.0.0.1", 1, timeout=1).scan(b"x")


def test_upload_refused_when_infected_or_unscannable(app, client, login, clamd, tmp_path):
    citizen = login("citizen@demo.example")
    app.extensions["scanner"] = ClamAvScanner(*clamd.server_address, timeout=2)
    r = upload(client, citizen, PDF + b"BAD-MARKER")
    assert r.status_code == 422 and r.json["error"]["code"] == "file_rejected"
    app.extensions["scanner"] = ClamAvScanner("127.0.0.1", 1, timeout=1)
    assert upload(client, citizen, PDF).status_code == 503
    assert client.get("/api/v1/documents", headers=citizen).json["items"] == []
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and "documents" in p.parts]


def test_production_refuses_unsafe_settings(app, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError, match="COOKIE_SECURE.*TASKS_MODE|COOKIE_SECURE"):
        create_app({"TASKS_MODE": "inline"})
    safe = {"JWT_COOKIE_SECURE": True, "TASKS_MODE": "celery", "SCANNER": "clamav",
            "REDIS_URL": "redis://localhost:1/0", "RATELIMIT_ENABLED": True,
            "STORAGE_PATH": app.config["STORAGE_PATH"], "CHROMA_PATH": ""}
    assert create_app(safe).test_client().get("/api/docs/apispec.json").status_code == 404
    with pytest.raises(RuntimeError, match="SCANNER"):
        create_app({**safe, "SCANNER": "none"})


def test_create_admin_and_deployment_check(app):
    runner = app.test_cli_runner()
    args = ["create-admin", "--email", "boss@example.org", "--name", "Real Boss",
            "--password", "Long-passphrase-9"]
    assert "already exists" in runner.invoke(args=args).output
    assert runner.invoke(args=[*args, "--additional"]).exit_code == 0
    assert db.session.query(User).filter_by(email="boss@example.org").one().role == "ADMIN"
    weak = ["create-admin", "--email", "w@example.org", "--name", "W W", "--password", "short",
            "--additional"]
    assert runner.invoke(args=weak).exit_code != 0
    report = runner.invoke(args=["check-deployment"])
    assert report.exit_code == 1 and "demo account" in report.output


def test_password_change_ends_sessions(client, login):
    officer = login("officer@demo.example")

    def change(current, new):
        return client.post("/api/v1/me/password", headers=officer,
                           json={"current_password": current, "password": new})

    assert change("wrong-password-1", "Brand-new-pass-1").status_code == 400
    assert change(PASSWORD, "short").status_code == 422
    assert change(PASSWORD, "Brand-new-pass-1").status_code == 200
    assert client.get("/api/v1/me", headers=officer).status_code == 401
    login("officer@demo.example", "Brand-new-pass-1")


def test_failed_logins_are_limited_per_account_across_addresses(client):
    def attempt(number, password="wrong-pass-123", email="citizen@demo.example"):
        return client.post("/api/v1/auth/login", json={"email": email, "password": password},
                           environ_base={"REMOTE_ADDR": f"10.0.{number // 5}.1"}).status_code

    assert [attempt(n) for n in range(30)] == [401] * 30
    assert attempt(31, PASSWORD) == 429
    assert attempt(32, PASSWORD, "officer@demo.example") == 200


def test_api_responses_carry_security_headers(client):
    r = client.get("/api/v1/services")
    assert r.headers["Cache-Control"] == "no-store"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_retention_is_off_by_default_then_redacts_closed_applications(app, client, login):
    citizen, officer, app_id, docs = submitted(client, login)
    act(client, officer, app_id, "comments", body="Synthetic internal note")
    decide(client, officer, app_id, "APPROVED")
    for row in db.session.query(ApplicationStatusHistory):
        row.created_at = utcnow() - timedelta(days=100)
    db.session.commit()
    assert retention.run(apply=True)["applications"] == 0  # off
    app.config["RETENTION_CLOSED_DAYS"] = 30
    assert retention.run(apply=True)["applications"] == 0  # approved is not closed yet
    act(client, officer, app_id, "complete")
    assert retention.run(apply=True)["applications"] == 0  # closed just now
    for row in db.session.query(ApplicationStatusHistory):
        row.created_at = utcnow() - timedelta(days=100)
    db.session.commit()
    assert retention.run()["applications"] == 1
    assert db.session.get(Application, app_id).form_data  # dry run changed nothing
    assert retention.run(apply=True)["applications"] == 1
    assert retention.run(apply=True)["applications"] == 0
    assert db.session.get(Application, app_id).form_data == {}
    assert db.session.query(ApplicationDocument).count() == 0
    assert db.session.query(ApplicationDecision).count() == 1
    assert db.session.query(AuditLog).filter_by(
        action="retention.application_redacted").count() == 1
    review = client.get(f"/api/v1/officer/applications/{app_id}", headers=officer).json[
        "application"]
    assert review["redacted"] and review["documents"] == [] and review["comments"] == []
    document_id = client.get("/api/v1/documents", headers=citizen).json["items"][0]["id"]
    assert client.get(f"/api/v1/documents/{document_id}/content",
                      headers=officer).status_code == 404
    assert client.delete(f"/api/v1/documents/{document_id}",
                         headers=citizen).status_code in (200, 204)
    app.config["RETENTION_NOTIFICATION_DAYS"] = 30
    for row in db.session.query(Notification):
        row.created_at = utcnow() - timedelta(days=100)
    db.session.commit()
    assert retention.run(apply=True)["notifications"] > 0
    assert db.session.query(Notification).count() == 0
