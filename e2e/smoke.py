"""Browser smoke test against a running, seeded stack.
Usage: BASE_URL=http://localhost:8080 DEMO_PASSWORD=... python smoke.py
The script signs in often: run the server with LOGIN_RATE_LIMIT="60 per minute".
Needs: pip install playwright && playwright install chromium
"""
import importlib.util
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("BASE_URL", "http://localhost:8080")
PASSWORD = os.environ["DEMO_PASSWORD"]
SHOTS = os.getenv("SHOTS", "/tmp/e2e")
_spec = importlib.util.spec_from_file_location(
    "app_pdf", Path(__file__).parents[1] / "backend" / "app" / "sample_pdf.py")
sys.modules["app_pdf"] = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sys.modules["app_pdf"])


def sign_in(page, email, password=PASSWORD):
    page.goto(f"{BASE}/login")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill(password)
    page.get_by_role("main").get_by_role("button", name="Sign in").click()


def sign_out(page):
    page.get_by_role("button", name="Sign out").click()
    expect(page.get_by_role("link", name="Register")).to_be_visible()


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1200, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: "Content Security Policy" in m.text and errors.append(m.text))

    page.goto(BASE)
    page.screenshot(path=f"{SHOTS}/landing.png", full_page=True)
    page.goto(f"{BASE}/services")
    expect(page.get_by_role("link", name="Income Certificate")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/services.png", full_page=True)
    page.get_by_role("link", name="Income Certificate").click()
    expect(page.get_by_text("Not officially documented")).to_be_visible()

    email = f"smoke{int(time.time())}@demo.example"
    page.goto(f"{BASE}/register")
    page.get_by_label("Full name").fill("Smoke Citizen")
    page.get_by_label("Email").fill(email)
    page.get_by_label("Password").fill("Smoke-pass-12345")
    page.get_by_role("button", name="Create account").click()
    expect(page.get_by_role("heading", name="Welcome, Smoke Citizen")).to_be_visible()
    page.reload()  # session must survive via the refresh cookie
    expect(page.get_by_role("heading", name="Welcome, Smoke Citizen")).to_be_visible()
    page.get_by_role("link", name="Profile", exact=True).click()
    page.get_by_label("Phone").fill("+91 90000 00001")
    page.get_by_role("button", name="Save").click()
    expect(page.get_by_text("Profile saved.")).to_be_visible()
    # Phase 2: eligibility, vault, preview, apply, consent, tracking
    page.goto(f"{BASE}/services/residence-certificate")
    page.get_by_label("I live in the (fictional) Demo State").select_option("true")
    page.get_by_role("button", name="Check").click()
    expect(page.get_by_text("Your answers meet the configured conditions.")).to_be_visible()

    page.get_by_role("navigation").get_by_role("link", name="Documents").click()
    png = page.screenshot()  # a synthetic image to upload
    pdf = b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n%%EOF " + email.encode()
    for category, name, mime, data in (("identity", "id.png", "image/png", png),
                                       ("address", "address.pdf", "application/pdf", pdf)):
        page.get_by_label("File").set_input_files(
            {"name": name, "mimeType": mime, "buffer": data})
        page.get_by_label("Category").select_option(category)
        page.get_by_role("button", name="Upload").click()
        expect(page.get_by_text(name)).to_be_visible()
    for name in ("id.png", "address.pdf"):
        page.get_by_role("listitem").filter(has_text=name).get_by_role(
            "button", name="Preview").click()
        preview = page.get_by_alt_text(f"Preview of {name}").or_(
            page.get_by_title(f"Preview of {name}"))
        expect(preview).to_be_visible()
        if name == "id.png":
            expect(page.locator("img[alt^=Preview]")).not_to_have_js_property("naturalWidth", 0)
        page.get_by_role("button", name="Close preview").click()

    if marker := os.getenv("INFECTED_FILE"):  # a file the running scanner is known to flag
        page.get_by_label("File").set_input_files(marker)
        page.get_by_role("button", name="Upload").click()
        expect(page.get_by_text("failed the security scan")).to_be_visible()

    page.goto(f"{BASE}/services/residence-certificate")
    page.get_by_role("button", name="Apply").click()
    page.get_by_label("Applicant full name").fill("Smoke Citizen")
    page.get_by_label("Residential address").fill("1 Sample Street")
    page.get_by_label("Date of birth").fill("1990-01-01")
    page.get_by_label("I live in the (fictional) Demo State").select_option("true")
    page.get_by_role("button", name="Save details").click()
    expect(page.get_by_text("Details saved.")).to_be_visible()
    for name in ("id.png", "address.pdf"):
        box = page.get_by_label(name)
        box.click()  # the tick appears once the server has saved it
        expect(box).to_be_checked()
    expect(page.get_by_text("Still needed")).to_have_count(0)
    page.get_by_label("I consent").check()
    page.screenshot(path=f"{SHOTS}/draft.png", full_page=True)
    page.get_by_role("button", name="Submit application").click()
    # the Celery worker moves it on; the page polls
    expect(page.get_by_text("Status: With an officer")).to_be_visible(timeout=60000)
    expect(page.get_by_text("Pre-check: complete.")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/tracking.png", full_page=True)
    page.get_by_role("navigation").get_by_role("link", name="Notifications").click()
    expect(page.get_by_text("2 unread")).to_be_visible()
    page.get_by_role("button", name="Mark all as read").click()
    expect(page.get_by_text("0 unread")).to_be_visible()
    page.get_by_role("navigation").get_by_role("link", name="Profile").click()

    # Phase 3: OCR a generated card, confirm, then ask the assistant
    card = browser.new_page(viewport={"width": 1100, "height": 500})
    card.set_content(
        "<body style='font:36px/2 sans-serif;padding:30px;background:#fff;color:#000'>"
        "<div>SYNTHETIC IDENTITY CARD</div><div>Name: Smoke Citizen</div>"
        f"<div>Date of Birth: 01/01/1990</div><div>Ref: {email}</div></body>")
    scan = card.screenshot()
    card.close()
    page.goto(f"{BASE}/citizen/documents")
    page.get_by_label("File").set_input_files(
        {"name": "card.png", "mimeType": "image/png", "buffer": scan})
    page.get_by_role("button", name="Upload").click()
    row = page.get_by_role("listitem").filter(has_text="card.png")
    row.get_by_role("button", name="Read details").click()
    page.get_by_role("button", name="Read document").click()
    expect(page.get_by_label("Name", exact=True)).to_have_value("Smoke Citizen", timeout=60000)
    expect(page.get_by_label("Date of birth")).to_have_value("1990-01-01")
    page.get_by_role("button", name="Confirm these details").click()
    expect(row.get_by_text("Confirmed by you (not verified)")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/extract.png", full_page=True)

    page.get_by_role("navigation").get_by_role("link", name="Assistant").click()

    def ask(question):
        page.get_by_label("Your question").fill(question)
        page.get_by_role("button", name="Ask").click()

    ask("Is there a fee for the income certificate?")
    expect(page.get_by_text("does not state any fee")).to_be_visible()
    page.get_by_text("Sources (").last.click()
    expect(page.get_by_text("Section 3. Fees, page 2").first).to_be_visible()
    ask("Am I eligible for the welfare scheme?")
    page.get_by_role("button", name="Yes").click()
    expect(page.get_by_text("Annual household income (INR)?")).to_be_visible()
    ask("200000")
    expect(page.get_by_text("Your answers meet the configured conditions.")).to_be_visible()
    ask("What is the status of my application?")
    expect(page.get_by_text("Residence Certificate: With an officer")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/assistant.png", full_page=True)

    page.goto(f"{BASE}/admin/users")  # citizen is redirected away
    expect(page).to_have_url(f"{BASE}/citizen")
    sign_out(page)
    page.reload()
    expect(page.get_by_role("link", name="Register")).to_be_visible()

    sign_in(page, "officer@demo.example")
    expect(page.get_by_role("heading", name="Officer workspace")).to_be_visible()
    page.get_by_role("listitem").filter(has_text="Residence Certificate").last.get_by_role(
        "link").click()
    expect(page.get_by_role("heading", name="Pre-verification report")).to_be_visible()
    expect(page.get_by_text("Mandatory Fields")).to_be_visible()
    page.get_by_role("button", name="Open Identity proof").click()
    expect(page.locator("img[alt^=Preview]")).not_to_have_js_property("naturalWidth", 0)
    page.screenshot(path=f"{SHOTS}/report.png", full_page=True)
    review_url = page.url
    sign_out(page)

    sign_in(page, email, "Smoke-pass-12345")
    page.get_by_role("navigation").get_by_role("link", name="Profile").click()
    page.get_by_role("listitem").filter(has_text="id.png").get_by_role(
        "button", name="Revoke").click()
    expect(page.get_by_role("button", name="Grant again")).to_be_visible()
    sign_out(page)

    sign_in(page, "officer@demo.example")
    expect(page.get_by_role("heading", name="Officer workspace")).to_be_visible()
    page.goto(review_url)
    expect(page.get_by_text("Consent withdrawn")).to_be_visible()
    expect(page.get_by_role("button", name="Open Identity proof")).to_have_count(0)
    sign_out(page)

    # Steps 10-12: correction request, resubmission, approval, citizen sees the result
    def regrant():
        sign_in(page, email, "Smoke-pass-12345")
        page.get_by_role("navigation").get_by_role("link", name="Profile").click()
        page.get_by_role("button", name="Grant again").click()
        expect(page.get_by_role("button", name="Grant again")).to_have_count(0)
        sign_out(page)

    def open_review():
        sign_in(page, "officer@demo.example")
        expect(page.get_by_role("heading", name="Officer workspace")).to_be_visible()
        page.goto(review_url)
        expect(page.get_by_role("heading", name="Pre-verification report")).to_be_visible()

    def decide(choice, reason):
        page.get_by_role("radio", name=choice).check()
        page.get_by_label("Reason (at least 10 characters)").fill(reason)
        page.get_by_label("I inspected the verification report").check()
        page.get_by_role("button", name="Record decision").click()

    regrant()
    open_review()
    with page.expect_response(lambda r: "/documents/" in r.url and "/content" in r.url) as seen:
        page.get_by_role("button", name="Open Identity proof").click()
    document_url = seen.value.url
    page.get_by_role("button", name="Close preview").click()
    # the pre-check already assigned it to the least-loaded officer of the department
    expect(page.get_by_text("Assigned to: Ravi Demo")).to_be_visible()
    page.get_by_label("Add a comment").fill("Internal only: compare the address.")
    page.get_by_role("button", name="Add comment").click()
    expect(page.get_by_text("Internal only: compare the address.")).to_be_visible()
    correction = "Synthetic: please confirm the house number in your address."
    decide("Request correction", correction)
    expect(page.get_by_text("Correction needed by Ravi Demo")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/correction.png", full_page=True)
    sign_out(page)

    sign_in(page, email, "Smoke-pass-12345")
    page.get_by_role("navigation").get_by_role("link", name="Notifications").click()
    expect(page.get_by_text("needs a correction")).to_be_visible()
    page.get_by_role("navigation").get_by_role("link", name="My applications").click()
    page.get_by_role("listitem").filter(has_text="Residence Certificate").first.get_by_role(
        "link").click()
    expect(page.get_by_text(correction)).to_be_visible()
    expect(page.get_by_text("Internal only")).to_have_count(0)
    page.get_by_label("Residential address").fill("12 Sample Street")
    page.get_by_role("button", name="Save details").click()
    expect(page.get_by_text("Details saved.")).to_be_visible()
    page.get_by_label("I consent").check()
    page.get_by_role("button", name="Resubmit application").click()
    expect(page.get_by_text("Status: With an officer")).to_be_visible(timeout=60000)
    sign_out(page)

    open_review()
    expect(page.get_by_text("12 Sample Street")).to_be_visible()
    approval = "Synthetic: details and documents inspected and accepted."
    decide("Approve", approval)
    expect(page.get_by_text("Approved by Ravi Demo")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/decision.png", full_page=True)
    sign_out(page)

    sign_in(page, email, "Smoke-pass-12345")
    page.get_by_role("navigation").get_by_role("link", name="My applications").click()
    page.get_by_role("listitem").filter(has_text="Residence Certificate").first.get_by_role(
        "link").click()
    expect(page.get_by_text("Status: Approved")).to_be_visible()
    expect(page.get_by_text(approval)).to_be_visible()
    page.screenshot(path=f"{SHOTS}/approved.png", full_page=True)
    page.goto(f"{BASE}/officer")  # citizens cannot open officer screens
    expect(page).to_have_url(f"{BASE}/citizen")
    sign_out(page)

    # Unauthorised access to an original document
    assert page.request.get(document_url).status == 401
    other = f"other{int(time.time())}@demo.example"
    token = page.request.post(f"{BASE}/api/v1/auth/register", data={
        "email": other, "password": "Smoke-pass-12345", "full_name": "Other Citizen"},
    ).json()["access_token"]
    assert page.request.get(
        document_url, headers={"Authorization": f"Bearer {token}"}).status == 404
    page.context.clear_cookies()

    sign_in(page, "admin@demo.example")
    expect(page.get_by_role("heading", name="Administration")).to_be_visible()
    page.get_by_role("navigation").get_by_role("link", name="Users").click()
    code = str(int(time.time()))
    page.get_by_label("Full name").fill("New Officer")
    page.get_by_label("Email").fill(f"officer{code}@demo.example")
    page.get_by_label("Temporary password").fill("Officer-pass-123")
    page.get_by_label("Employee code").fill(f"E{code}")
    page.get_by_label("Department").select_option(label="Revenue (Sample)")
    page.get_by_role("button", name="Create officer").click()
    expect(page.get_by_text("Officer created.")).to_be_visible()
    page.get_by_role("navigation").get_by_role("link", name="Policies").click()
    expect(page.get_by_text("SAMPLE guideline: Income Certificate")).to_be_visible()
    from app_pdf import make_pdf  # backend/app/sample_pdf.py
    title = f"Smoke policy {code}"
    page.get_by_label("Title").fill(title)
    page.get_by_label("PDF file").set_input_files({
        "name": "s.pdf", "mimeType": "application/pdf",
        "buffer": make_pdf([["Section 1. Smoke", f"Synthetic smoke policy number {code}."]])})
    page.get_by_role("combobox", name="Department", exact=False).first.select_option(
        label="Revenue (Sample)")
    page.get_by_role("button", name="Upload and index").click()
    expect(page.get_by_text("Document indexed.")).to_be_visible()
    expect(page.get_by_text(f"{title} · v1")).to_be_visible()
    page.get_by_role("link", name="Audit log").click()
    expect(page.get_by_role("cell", name="admin.user_created").first).to_be_visible()
    expect(page.get_by_role("cell", name="application.decision").first).to_be_visible()
    page.screenshot(path=f"{SHOTS}/audit.png", full_page=True)

    nav = page.get_by_role("navigation")
    nav.get_by_role("link", name="Analytics").click()
    expect(page.get_by_text("Measured: computed only from")).to_be_visible()
    expect(page.locator(".recharts-bar-rectangle").first).to_be_visible()
    page.screenshot(path=f"{SHOTS}/analytics.png", full_page=True)
    page.get_by_label("Include simulated demo data").check()
    expect(page.get_by_text("SIMULATED DATA INCLUDED")).to_be_visible()
    page.wait_for_timeout(800)
    page.screenshot(path=f"{SHOTS}/analytics-simulated.png", full_page=True)

    nav.get_by_role("link", name="Departments").click()
    suffix = code[-6:]
    page.get_by_label("Code (capital letters and digits)").fill(f"D{suffix}")
    page.get_by_label("Name", exact=True).fill(f"Smoke Department {suffix}")
    page.get_by_role("button", name="Save department").click()
    expect(page.get_by_text(f"Smoke Department {suffix}")).to_be_visible()

    nav.get_by_role("link", name="Rules").click()
    page.get_by_role("button", name="New service").click()
    page.get_by_label("Identifier").fill(f"smoke-{suffix}")
    page.get_by_label("Department").select_option(label=f"Smoke Department {suffix}")
    for label, value in (("Service name", f"Smoke Permit {suffix}"), ("Description", "Synthetic"),
                         ("Jurisdiction", "Demo State"), ("Instructions for citizens", "Apply."),
                         ("Field 1 key", "age"), ("Field 1 label", "Age"),
                         ("Policy title", "SAMPLE smoke rules"),
                         ("Official source", "SAMPLE source")):
        page.get_by_label(label).fill(value)
    page.get_by_label("Field 1 type").select_option("number")
    page.get_by_role("button", name="Add rule").click()
    page.get_by_label("Form field", exact=True).select_option("age")
    page.get_by_label("Condition", exact=True).select_option("gte")
    page.get_by_label("Value").fill("18")
    page.get_by_label("Condition shown to citizens").fill("SAMPLE: at least 18")
    page.get_by_role("button", name="Create service").click()
    page.get_by_role("button", name=f"Edit Smoke Permit {suffix}").click()
    details = page.locator("form").filter(has=page.get_by_role("button", name="Save changes"))
    details.get_by_label("Open to citizens").uncheck()
    details.get_by_role("button", name="Save changes").click()
    expect(page.get_by_role("listitem").filter(has_text=f"Smoke Permit {suffix}")
           ).to_contain_text("Closed")
    page.get_by_role("button", name="Edit Residence Certificate").click()
    publish = page.locator("form").filter(has=page.get_by_role("button", name="Publish version"))
    publish.get_by_label("Official source").fill("SAMPLE smoke revision")
    publish.get_by_role("button", name="Publish version").click()
    expect(page.get_by_text("New version published.")).to_be_visible()
    page.screenshot(path=f"{SHOTS}/rules.png", full_page=True)

    # the new officer replaces the temporary password
    sign_out(page)
    sign_in(page, f"officer{code}@demo.example", "Officer-pass-123")
    page.get_by_role("link", name="New Officer").click()
    page.get_by_label("Current password").fill("Officer-pass-123")
    page.get_by_label("New password").fill("Officer-own-pass-456")
    page.get_by_role("button", name="Change password").click()
    expect(page.get_by_role("button", name="Sign out")).to_have_count(0)
    sign_in(page, f"officer{code}@demo.example", "Officer-own-pass-456")
    expect(page.get_by_role("heading", name="Officer workspace")).to_be_visible()

    phone = browser.new_page(viewport={"width": 360, "height": 740})
    phone.goto(BASE)
    expect(phone.get_by_role("heading", level=1)).to_be_visible()
    assert phone.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    phone.screenshot(path=f"{SHOTS}/phone.png")

    assert not errors, errors
    browser.close()
    print("SMOKE TEST PASSED")
