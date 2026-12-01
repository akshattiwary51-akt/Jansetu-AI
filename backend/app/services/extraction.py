"""Rule-based field extraction and category suggestion from OCR text."""
import re
from datetime import date, datetime

LABELS = {
    "name": r"(?:full\s+name|applicant\s+name|name|नाम)",
    "date_of_birth": r"(?:date\s+of\s+birth|dob|जन्म\s*तिथि)",
    "address": r"(?:residential\s+address|address|पता)",
    "annual_income": r"(?:annual\s+(?:household\s+)?income|वार्षिक\s*आय)",
    "document_number": r"(?:(?:document|certificate|id)\s*(?:no\.?|number))",
}
CATEGORY_WORDS = {
    "identity": ["identity", "id card", "पहचान"],
    "address": ["address proof", "utility bill", "electricity", "पता प्रमाण"],
    "income": ["income", "salary", "आय"],
    "birth": ["birth certificate", "place of birth", "जन्म प्रमाण"],
    "education": ["school", "university", "marksheet", "examination"],
}


def _date(raw: str) -> str | None:
    match = re.search(r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}", raw)
    if not match:
        return None
    value = match.group().replace(".", "-").replace("/", "-")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d" if value[4] == "-" else "%d-%m-%Y").date()
    except ValueError:
        return None
    return parsed.isoformat() if parsed <= date.today() else None


def _clean(field: str, raw: str) -> str | None:
    raw = raw.strip(" .|_")
    if field == "date_of_birth":
        return _date(raw)
    if field == "annual_income":
        match = re.search(r"\d[\d,]*", raw)
        return match.group().replace(",", "") if match else None
    if field == "document_number":
        compact = re.sub(r"[^A-Za-z0-9]", "", raw)
        # Identity numbers are sensitive: keep only the last four characters.
        return "••••" + compact[-4:] if len(compact) >= 6 else None
    return raw[:300] or None


def extract_fields(text: str) -> dict:
    fields = {}
    for field, label in LABELS.items():
        match = re.search(rf"(?im)^[ \t\r\f\v\xa0|]*{label}\s*[:\-–]\s*(.+)$", text)
        if match and (value := _clean(field, match.group(1))):
            fields[field] = value
    return fields


def mask_numbers(text: str) -> str:
    """Hide long identifiers (for example 12-digit ID numbers) before text is stored."""

    def mask(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group())
        return "••••" + digits[-4:] if len(digits) >= 12 else match.group()

    # Each run of digits is matched once, so the time stays proportional to the text.
    return re.sub(r"(?<!\d)\d(?:[ -]?\d)*", mask, text)


def suggest_category(text: str) -> str | None:
    low = text.lower()
    scores = {c: sum(low.count(w) for w in words) for c, words in CATEGORY_WORDS.items()}
    best = max(scores, key=lambda c: scores[c])
    return best if scores[best] else None
