import io

from PIL import Image, ImageDraw, ImageFont

from app.sample_pdf import make_pdf
from app.services import extraction

from .test_applications import ready, submit
from .test_documents import second_citizen, upload

LINES = ["SYNTHETIC IDENTITY CARD", "Name: Asha Demo", "Date of Birth: 05/03/1990",
         "Address: 12 Sample Street, Demo City", "Annual Income: Rs. 1,80,000",
         "ID No: 1234 5678 9012"]


def card_png() -> bytes:
    image = Image.new("RGB", (1100, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=36)
    for i, line in enumerate(LINES):
        draw.text((40, 40 + i * 70), line, fill="black", font=font)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def scanned_pdf() -> bytes:
    out = io.BytesIO()
    Image.open(io.BytesIO(card_png())).save(out, "PDF", resolution=150)
    return out.getvalue()


def check(client, headers, data, name, engine):
    doc = upload(client, headers, data, name).json["document"]
    r = client.post(f"/api/v1/documents/{doc['id']}/extract", headers=headers)
    assert r.status_code == 200, r.json
    result = r.json["document"]
    assert result["status"] == "EXTRACTED" and result["extraction"]["engine"] == engine
    return result


def test_real_ocr_on_image_and_scanned_pdf(client, login):
    h = login("citizen@demo.example")
    for data, name in ((card_png(), "id.png"), (scanned_pdf(), "scan.pdf")):
        result = check(client, h, data, name, "tesseract")
        fields = result["extraction"]["ocr"]
        assert fields["name"] == "Asha Demo"
        assert fields["date_of_birth"] == "1990-03-05"
        assert fields["annual_income"] == "180000"
        assert fields["document_number"] == "••••9012"
        assert "1234 5678" not in result["extraction"]["text"]
        assert result["extraction"]["suggested_category"] == "identity"
        assert result["extraction"]["confirmed"] is None


def test_text_pdf_uses_text_layer(client, login):
    h = login("citizen@demo.example")
    check(client, h, make_pdf([LINES]), "t.pdf", "pdf-text-layer")


def test_confirmation_keeps_original_and_never_verifies(client, login):
    h = login("citizen@demo.example")
    doc = upload(client, h, make_pdf([LINES]), "t.pdf").json["document"]["id"]
    url = f"/api/v1/documents/{doc}"
    assert client.post(f"{url}/confirm", json={"fields": {}},
                       headers=h).json["error"]["code"] == "not_extracted"
    client.post(f"{url}/extract", headers=h)
    r = client.post(f"{url}/confirm", headers=h, json={"fields": {"name": "Asha R. Demo"}})
    result = r.json["document"]
    assert result["status"] == "CITIZEN_CONFIRMED"
    assert result["extraction"]["ocr"]["name"] == "Asha Demo"
    assert result["extraction"]["confirmed"] == {"name": "Asha R. Demo"}
    assert client.post(f"{url}/confirm", headers=h,
                       json={"fields": {"status": "VERIFIED"}}).status_code == 422
    b = second_citizen(client)
    for method, path in (("post", "/extract"), ("get", "/extraction")):
        assert getattr(client, method)(url + path, headers=b).status_code == 404
    assert client.post(f"{url}/confirm", json={"fields": {}}, headers=b).status_code == 404


def test_extraction_locked_after_submission(client, login):
    h = login("citizen@demo.example")
    app_id, docs = ready(client, h)
    submit(client, h, app_id)
    r = client.post(f"/api/v1/documents/{docs[0]}/extract", headers=h)
    assert r.status_code == 409


def test_malformed_file_is_a_clean_error(client, login):
    h = login("citizen@demo.example")
    doc = upload(client, h, b"\x89PNG\r\n\x1a\nbroken", "x.png").json["document"]["id"]
    r = client.post(f"/api/v1/documents/{doc}/extract", headers=h)
    assert r.status_code == 422 and r.json["error"]["code"] == "extraction_failed"


def test_extraction_rules():
    text = "Father's Name: Someone\nDate of Birth: 31/02/1990\nनाम: आशा"
    fields = extraction.extract_fields(text)
    assert fields == {"name": "आशा"}
