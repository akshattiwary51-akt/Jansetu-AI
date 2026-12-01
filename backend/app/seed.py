"""Synthetic demo data. Every service and policy here is a SAMPLE, not a government rule."""
from sqlalchemy import select

from .extensions import db
from .models import (
    CitizenProfile,
    Department,
    EligibilityRule,
    GovernmentService,
    KnowledgeDocument,
    OfficerProfile,
    Role,
    ServicePolicy,
    User,
)
from .sample_pdf import make_pdf
from .services import knowledge

DEPARTMENTS = {"REV": "Revenue (Sample)", "MUN": "Municipal Services (Sample)",
               "SW": "Social Welfare (Sample)"}

SERVICES = [
    ("income-certificate", "Income Certificate", "REV",
     "Request a certificate stating household income.", ["identity", "address", "income"]),
    ("residence-certificate", "Residence Certificate", "REV",
     "Request a certificate of residence.", ["identity", "address"]),
    ("caste-certificate", "Caste Certificate", "REV",
     "Request a community or caste certificate.", ["identity", "address", "supporting"]),
    ("birth-certificate", "Birth Certificate", "MUN",
     "Request a birth certificate.", ["identity", "birth"]),
    ("business-licence", "Business Licence", "MUN",
     "Apply for a licence to operate a small business.", ["identity", "address", "supporting"]),
    ("welfare-scheme", "Welfare Scheme Application", "SW",
     "Apply to an illustrative welfare scheme.", ["identity", "address", "income"]),
]

DEMO_ACCOUNTS = [
    ("citizen@demo.example", "Asha Demo", Role.CITIZEN),
    ("officer@demo.example", "Ravi Demo", Role.OFFICER),
    ("admin@demo.example", "Meera Demo", Role.ADMIN),
]


def _f(name, label, kind="text", required=True):
    return {"name": name, "label": label, "type": kind, "required": required}


BASE_FIELDS = [
    _f("applicant_name", "Applicant full name"),
    _f("address", "Residential address"),
    _f("date_of_birth", "Date of birth", "date"),
    _f("resides_in_demo_state", "I live in the (fictional) Demo State", "boolean"),
]
EXTRA_FIELDS = {
    "income-certificate": [_f("annual_income", "Annual household income (INR)", "number")],
    "welfare-scheme": [_f("annual_income", "Annual household income (INR)", "number")],
    "business-licence": [_f("business_name", "Business name"),
                         _f("applicant_age", "Applicant age", "number")],
}
RESIDENCE_RULE = ("resides_in_demo_state", "eq", True,
                  "SAMPLE: applicant resides in the fictional Demo State.")
EXTRA_RULES = {
    "welfare-scheme": [("annual_income", "lte", 250000,
                        "SAMPLE: annual household income is at most INR 250,000.")],
    "business-licence": [("applicant_age", "gte", 18, "SAMPLE: applicant is at least 18.")],
}


def _configure_sample_services() -> None:
    for service in db.session.scalars(select(GovernmentService).where(
            GovernmentService.slug.in_([s[0] for s in SERVICES]), GovernmentService.is_sample)):
        if service.processing_target_days is None:
            service.processing_target_days = 15  # SAMPLE internal target
        if not service.form_fields:
            service.form_fields = BASE_FIELDS + EXTRA_FIELDS.get(service.slug, [])
        policy = service.policies[-1] if service.policies else None
        if policy and not db.session.scalar(select(EligibilityRule.id).where(
                EligibilityRule.policy_id == policy.id).limit(1)):
            rules = [RESIDENCE_RULE, *EXTRA_RULES.get(service.slug, [])]
            for field, operator, value, message in rules:
                db.session.add(EligibilityRule(service_id=service.id, policy_id=policy.id,
                                               field=field, operator=operator, value=value,
                                               message=message))
            service.eligibility = [r[3] for r in rules]


def _sample_guideline(service) -> list[list[str]]:
    documents = ", ".join(service.required_documents)
    return [[
        f"SAMPLE guideline for {service.name}. Fictional text, not a government rule.",
        "Section 1. Eligibility",
        *[r.removeprefix("SAMPLE: ") for r in service.eligibility],
        "Section 2. Required documents",
        f"Applicants attach these document categories: {documents}.",
    ], [
        "Section 3. Fees",
        "This sample guideline does not state any fee.",
        "Section 4. Decisions",
        "Only an authorised officer may approve or reject an application.",
        "Automated checks are advisory and never decide an application.",
    ]]


def _sample_knowledge() -> None:
    admin = db.session.execute(
        select(User).where(User.email == "admin@demo.example")).scalar_one()
    for service in db.session.scalars(select(GovernmentService).where(
            GovernmentService.slug.in_([s[0] for s in SERVICES]))).all():
        title = f"SAMPLE guideline: {service.name}"
        if db.session.scalar(select(KnowledgeDocument.id).where(KnowledgeDocument.title == title)):
            continue
        knowledge.ingest(admin, make_pdf(_sample_guideline(service)),
                         filename=f"sample-{service.slug}.pdf", title=title,
                         department_id=service.department_id, service_id=service.id,
                         is_sample=True)


def seed(password: str) -> None:
    """Idempotent: creates only what is missing."""
    departments = {}
    for code, name in DEPARTMENTS.items():
        dep = db.session.scalar(select(Department).where(Department.code == code))
        if not dep:
            dep = Department(code=code, name=name)
            db.session.add(dep)
        departments[code] = dep
    db.session.flush()

    for slug, name, code, description, documents in SERVICES:
        if db.session.scalar(select(GovernmentService.id).where(GovernmentService.slug == slug)):
            continue
        service = GovernmentService(
            slug=slug, name=name, description=description, department=departments[code],
            jurisdiction="Demo State (fictional)",
            eligibility=["SAMPLE: applicant resides in the fictional Demo State."],
            required_documents=documents,
            instructions="SAMPLE: complete the form, attach the listed documents and submit.",
            processing_stages=["Submitted", "Pre-verification", "Officer review", "Decision"],
            is_sample=True,
        )
        db.session.add(service)
        db.session.flush()
        db.session.add(ServicePolicy(service_id=service.id, version=1,
                                     title=f"SAMPLE policy: {name}",
                                     source="Synthetic prototype data; not a government source"))

    for email, name, role in DEMO_ACCOUNTS:
        if db.session.scalar(select(User.id).where(User.email == email)):
            continue
        user = User(email=email, full_name=name, role=role)
        user.set_password(password)
        db.session.add(user)
        if role == Role.CITIZEN:
            db.session.add(CitizenProfile(user=user))
        if role == Role.OFFICER:
            db.session.add(OfficerProfile(user=user, department=departments["REV"],
                                          employee_code="DEMO-001"))
    db.session.flush()
    _configure_sample_services()
    db.session.commit()
    _sample_knowledge()
