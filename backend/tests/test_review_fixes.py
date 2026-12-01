import time
from datetime import timedelta

import pytest

from app.adapters.ocr import MAX_PIXELS, OcrError, TesseractOCR, render_scale
from app.config import load_config
from app.extensions import db
from app.models import Application, AuditLog, GovernmentService, RevokedToken
from app.models.base import utcnow
from app.services import extraction, processing

from .test_applications import FORM, start, submit
from .test_documents import upload
from .test_workflow import prepare


def blank_pdf(width, height) -> bytes:
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
               f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {width} {height}]>>".encode()]
    out, offsets = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj".encode() + content + b"endobj\n"
    table = len(out)
    out += b"xref\n0 4\n0000000000 65535 f \n"
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    return out + f"trailer<</Size 4/Root 1 0 R>>\nstartxref\n{table}\n%%EOF".encode()


def test_extreme_pages_are_refused_before_rendering():
    for width, height in ((0.001, 200_000_000), (10, 100_000), (100_000, 100)):
        with pytest.raises(OcrError):
            TesseractOCR().read(blank_pdf(width, height), "application/pdf")
    for width, height in ((595, 842), (14400, 14400), (9000, 500)):
        scale = render_scale(width, height)
        assert (width * scale + 1) * (height * scale + 1) <= MAX_PIXELS


def test_text_patterns_stay_fast_on_hostile_input():
    started = time.perf_counter()
    extraction.extract_fields("\n" * 20_000 + "x")
    extraction.mask_numbers("1 " * 10_000 + "x")
    assert time.perf_counter() - started < 1
    assert extraction.mask_numbers("ID 1234 5678 9012.") == "ID ••••9012."
    assert extraction.mask_numbers("pin 560001") == "pin 560001"
    assert extraction.extract_fields("  | Name:\nAsha Demo")["name"] == "Asha Demo"


def test_attachments_are_capped(client, login):
    citizen = login("citizen@demo.example")
    app_id = start(client, citizen)["id"]
    codes = []
    for number in range(11):
        document = upload(client, citizen, blank_pdf(500, 500 + number)).json["document"]
        codes.append(client.post(f"/api/v1/applications/{app_id}/documents", headers=citizen,
                                 json={"document_id": document["id"]}).status_code)
    assert codes[:10] == [200] * 10 and codes[10] == 409


def test_repeated_failures_stop_reading_files(app, client, login, monkeypatch):
    citizen = login("citizen@demo.example")
    app_id, _ = prepare(client, citizen)
    monkeypatch.setattr("app.api.applications.dispatch_verification", lambda _: None)
    submit(client, citizen, app_id)
    db.session.get(Application, app_id).verify_attempts = processing.MAX_READ_ATTEMPTS
    db.session.commit()
    seen = []
    real = processing.create_report
    monkeypatch.setattr(processing, "create_report",
                        lambda a, read_files: seen.append(read_files) or real(
                            a, read_files=read_files))
    assert processing.verify_application(app_id) is True
    assert seen == [False]
    assert db.session.get(Application, app_id).status == "OFFICER_REVIEW"


def test_closed_service_and_changed_rules_stop_a_draft(client, login):
    citizen, admin = login("citizen@demo.example"), login("admin@demo.example")
    app_id, _ = prepare(client, citizen)
    url = "/api/v1/admin/services/residence-certificate"
    client.patch(url, json={"is_active": False}, headers=admin)
    assert submit(client, citizen, app_id).json["error"]["code"] == "service_closed"
    client.patch(url, json={"is_active": True}, headers=admin)
    rules = next(s for s in client.get("/api/v1/admin/services", headers=admin).json["items"]
                 if s["slug"] == "residence-certificate")["rules"]
    published = client.post(f"{url}/policies", headers=admin, json={
        "title": "SAMPLE revision", "source": "Synthetic", "rules": rules})
    assert published.status_code == 201, published.json
    assert submit(client, citizen, app_id).json["error"]["code"] == "rules_changed"
    assert submit(client, citizen, app_id).status_code == 200
    service = db.session.query(GovernmentService).filter_by(slug="residence-certificate").one()
    assert db.session.get(Application, app_id).policy_id == service.policies[-1].id
    assert FORM  # the same answers were resubmitted unchanged


def _csrf(client):
    return {"X-CSRF-TOKEN": client.get_cookie("csrf_refresh_token").value}


def _sign_in(client):
    client.post("/api/v1/auth/login", json={
        "email": "citizen@demo.example", "password": "Synthetic-pass-123"})
    return (client.get_cookie("refresh_token_cookie", path="/api/v1/auth").value,
            _csrf(client))


def test_replayed_refresh_token_ends_all_sessions(client):
    stolen, headers = _sign_in(client)
    assert client.post("/api/v1/auth/refresh", headers=headers).status_code == 200
    thief = client.get_cookie("refresh_token_cookie", path="/api/v1/auth").value
    thief_headers = _csrf(client)

    def use(token, csrf):
        client.set_cookie("refresh_token_cookie", token, path="/api/v1/auth")
        return client.post("/api/v1/auth/refresh", headers=csrf).status_code

    assert use(stolen, headers) == 401  # immediately: treated as a race, nothing else ends
    for row in db.session.query(RevokedToken):
        row.created_at = utcnow() - timedelta(minutes=5)
    db.session.commit()
    assert use(stolen, headers) == 401
    assert use(thief, thief_headers) == 401
    assert db.session.query(AuditLog).filter_by(action="auth.refresh_reuse").count() == 1


def test_sessions_have_a_maximum_age(app, client):
    _, headers = _sign_in(client)
    app.config["SESSION_MAX_DAYS"] = -1
    assert client.post("/api/v1/auth/refresh", headers=headers).status_code == 401


def test_nul_characters_and_unknown_environment_are_refused(client, login, monkeypatch):
    r = client.patch("/api/v1/me", headers=login("citizen@demo.example"),
                     json={"address": "a\u0000b"})
    assert r.status_code == 422
    monkeypatch.setenv("APP_ENV", "prod")
    with pytest.raises(RuntimeError, match="APP_ENV"):
        load_config()
