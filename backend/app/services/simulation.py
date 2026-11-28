"""Clearly marked fake history for analytics demonstrations (`flask seed-analytics`)."""
import random
from datetime import timedelta

from sqlalchemy import select

from ..extensions import db
from ..models import (
    Application,
    ApplicationDecision,
    ApplicationStatus,
    ApplicationStatusHistory,
    CitizenProfile,
    Decision,
    GovernmentService,
    OfficerProfile,
    Role,
    User,
)
from ..models.base import utcnow

S = ApplicationStatus
EMAIL = "simulated@demo.invalid"


def simulate(count: int = 120, seed: int = 7) -> int:
    """Idempotent. Rows are flagged is_simulated and never reach officer queues."""
    if db.session.scalar(select(Application.id).where(Application.is_simulated).limit(1)):
        return 0
    rng = random.Random(seed)
    citizen = db.session.scalar(select(User).where(User.email == EMAIL))
    if not citizen:  # inactive: nobody can sign in as it
        citizen = User(email=EMAIL, full_name="Simulated records", role=Role.CITIZEN,
                       is_active=False, password_hash="!")
        db.session.add_all([citizen, CitizenProfile(user=citizen)])
        db.session.flush()
    services = [s for s in db.session.scalars(select(GovernmentService)) if s.policies]
    officers = {p.department_id: p.user_id for p in db.session.scalars(select(OfficerProfile))}
    for number in range(count):
        service = rng.choice(services)
        officer = officers.get(service.department_id) or next(iter(officers.values()))
        submitted = utcnow() - timedelta(days=rng.uniform(1, 60))
        status = rng.choices([S.OFFICER_REVIEW, S.APPROVED, S.REJECTED], [3, 5, 2])[0]
        application = Application(
            reference=f"SIM-{number:05d}", citizen_id=citizen.id, service_id=service.id,
            department_id=service.department_id, policy_id=service.policies[-1].id,
            status=status, submitted_at=submitted, is_simulated=True)
        db.session.add(application)
        db.session.flush()
        db.session.add(ApplicationStatusHistory(
            application_id=application.id, from_status=S.DRAFT, to_status=S.SUBMITTED,
            created_at=submitted))
        if status != S.OFFICER_REVIEW:
            decided = min(utcnow(), submitted + timedelta(hours=rng.uniform(4, 200)))
            db.session.add(ApplicationDecision(
                application_id=application.id, officer_id=officer,
                decision=Decision(status.value), reason="SIMULATED record",
                created_at=decided))
    db.session.commit()
    return count
