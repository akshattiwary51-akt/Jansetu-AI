from io import BytesIO
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from app.adapters.storage import FilesystemStorage, S3Storage
from app.extensions import db
from app.models import AuditLog, Document

PDF = b"%PDF-1.4\nsynthetic test document\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"synthetic"


def upload(client, headers, data=PDF, name="id.pdf", category="identity", **extra):
    return client.post("/api/v1/documents", headers=headers, content_type="multipart/form-data",
                       data={"file": (BytesIO(data), name), "category": category, **extra})


def second_citizen(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "b@demo.example", "password": "Second-pass-123", "full_name": "Citizen B"})
    return {"Authorization": f"Bearer {r.json['access_token']}"}


def test_upload_is_unverified_and_hides_storage_details(app, client, login):
    r = upload(client, login("citizen@demo.example"))
    assert r.status_code == 201
    document = r.json["document"]
    assert document["status"] == "UPLOADED"
    assert "object_key" not in document and "sha256" not in document
    stored = Path(app.config["STORAGE_PATH"]) / db.session.query(Document).one().object_key
    assert stored.read_bytes() == PDF and stored.stat().st_mode & 0o077 == 0


def test_type_is_taken_from_content_not_name(client, login):
    h = login("citizen@demo.example")
    assert upload(client, h, b"<script>alert(1)</script>", "evil.pdf").status_code == 415
    r = upload(client, h, PNG, "photo.pdf")
    assert r.json["document"]["mime_type"] == "image/png"


def test_size_category_and_filename_validation(app, client, login):
    h = login("citizen@demo.example")
    app.config["MAX_DOCUMENT_BYTES"] = 20
    assert upload(client, h).status_code == 413
    app.config["MAX_DOCUMENT_BYTES"] = 10_000
    assert upload(client, h, category="nonsense").status_code == 422
    r = upload(client, h, name="../../etc/passwd")
    assert r.json["document"]["filename"] == "passwd"


def test_duplicates_are_per_citizen(client, login):
    a = login("citizen@demo.example")
    assert upload(client, a).status_code == 201
    assert upload(client, a, name="again.pdf").status_code == 409
    assert upload(client, second_citizen(client)).status_code == 201


def test_scanner_can_reject(app, client, login):
    class Reject:
        def scan(self, data):
            return False

    app.extensions["scanner"] = Reject()
    assert upload(client, login("citizen@demo.example")).status_code == 422
    assert db.session.query(Document).count() == 0


def test_other_users_cannot_read_or_delete(client, login):
    a = login("citizen@demo.example")
    doc = upload(client, a).json["document"]["id"]
    url = f"/api/v1/documents/{doc}/content"
    own = client.get(url, headers=a)
    assert own.data == PDF and own.headers["Cache-Control"] == "no-store"

    b = second_citizen(client)
    assert client.get(url, headers=b).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc}", headers=b).status_code == 404
    assert client.get("/api/v1/documents", headers=b).json["items"] == []
    assert client.get(url).status_code == 401
    assert client.get(url, headers=login("officer@demo.example")).status_code == 404
    assert client.get(url, headers=login("admin@demo.example")).status_code == 403
    assert db.session.query(AuditLog).filter_by(action="document.access_denied").count() == 2


def test_delete_removes_stored_file(app, client, login):
    h = login("citizen@demo.example")
    doc = upload(client, h).json["document"]["id"]
    assert client.delete(f"/api/v1/documents/{doc}", headers=h).status_code == 204
    root = Path(app.config["STORAGE_PATH"]) / "documents"
    assert [p for p in root.rglob("*") if p.is_file()] == []


def test_filesystem_storage_blocks_traversal_and_overwrite(tmp_path):
    store = FilesystemStorage(str(tmp_path / "root"))
    with pytest.raises(ValueError):
        store.put("../outside", b"x", "text/plain")
    store.put("a/b", b"1", "text/plain")
    with pytest.raises(FileExistsError):
        store.put("a/b", b"2", "text/plain")


def test_s3_storage_round_trip():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="test-bucket")
        store = S3Storage("test-bucket", client=client)
        store.put("k", b"data", "application/pdf")
        assert store.get("k") == b"data"
        store.delete("k")
        assert client.list_objects_v2(Bucket="test-bucket")["KeyCount"] == 0
