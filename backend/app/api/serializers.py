from datetime import date

from ..models import User


def user_json(user: User) -> dict:
    data = {"id": user.id, "email": user.email, "full_name": user.full_name,
            "role": user.role.value, "is_active": user.is_active}
    if user.citizen_profile:
        p = user.citizen_profile
        data["profile"] = {
            "phone": p.phone, "address": p.address,
            "date_of_birth": p.date_of_birth.isoformat() if p.date_of_birth else None,
            "preferred_language": p.preferred_language,
        }
    if user.officer_profile:
        o = user.officer_profile
        data["officer"] = {"employee_code": o.employee_code, "department_id": o.department_id,
                           "department": o.department.name}
    return data


def document_json(d) -> dict:
    return {"id": d.id, "category": d.category, "filename": d.filename, "mime_type": d.mime_type,
            "size_bytes": d.size_bytes, "status": d.status.value,
            "expires_on": d.expires_on.isoformat() if d.expires_on else None,
            "is_expired": bool(d.expires_on and d.expires_on < date.today()),
            "uploaded_at": d.created_at.isoformat(),
            "extraction": {k: v for k, v in d.extracted_fields.items() if k != "text"} or None}


def service_json(s, *, detail: bool = False) -> dict:
    data = {"slug": s.slug, "name": s.name, "description": s.description,
            "department": s.department.name, "department_code": s.department.code,
            "jurisdiction": s.jurisdiction, "is_sample": s.is_sample}
    if detail:
        policy = s.policies[-1] if s.policies else None
        data.update(
            eligibility=s.eligibility, required_documents=s.required_documents,
            instructions=s.instructions, processing_stages=s.processing_stages,
            fee_amount=str(s.fee_amount) if s.fee_amount is not None else None,
            is_active=s.is_active,
            fee_source=s.fee_source,
            form_fields=s.form_fields,
            policy={"title": policy.title, "source": policy.source, "version": policy.version}
            if policy else None,
        )
    return data
