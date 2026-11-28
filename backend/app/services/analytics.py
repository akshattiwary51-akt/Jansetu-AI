"""Aggregates computed from stored records. No personal data leaves this module.

`include_simulated` adds rows created by `flask seed-analytics`; they are off by default.
"""
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select

from ..extensions import db
from ..models import (
    Application,
    ApplicationDecision,
    ApplicationStatus,
    ApplicationStatusHistory,
    Department,
    Document,
    GovernmentService,
    OfficerAssignment,
    OfficerProfile,
    User,
    VerificationCheck,
    VerificationReport,
)
from ..models.base import utcnow

S = ApplicationStatus
PENDING = [S.SUBMITTED, S.RESUBMITTED, S.AI_VERIFICATION, S.OFFICER_REVIEW,
           S.CORRECTION_REQUIRED]


def report(start: date, end: date, department_id: int | None, include_simulated: bool) -> dict:
    """The cohort is applications first submitted within [start, end] (UTC dates)."""
    first = (select(ApplicationStatusHistory.application_id,
                    func.min(ApplicationStatusHistory.created_at).label("at"))
             .where(ApplicationStatusHistory.to_status == S.SUBMITTED)
             .group_by(ApplicationStatusHistory.application_id).subquery())
    query = (select(Application, GovernmentService.name, first.c.at)
             .join(first, first.c.application_id == Application.id)
             .join(GovernmentService, GovernmentService.id == Application.service_id)
             .where(first.c.at >= datetime.combine(start, time.min, UTC),
                    first.c.at < datetime.combine(end + timedelta(days=1), time.min, UTC)))
    if department_id:
        query = query.where(Application.department_id == department_id)
    if not include_simulated:
        query = query.where(~Application.is_simulated)
    rows = db.session.execute(query).all()
    applications = {a.id: a for a, _, _ in rows}
    ids = list(applications)
    submitted = {a.id: at for a, _, at in rows}

    decisions = db.session.scalars(select(ApplicationDecision).where(
        ApplicationDecision.application_id.in_(ids)).order_by(ApplicationDecision.id)).all()
    final, corrected = {}, set()
    for d in decisions:
        if d.decision.value == "CORRECTION_REQUIRED":
            corrected.add(d.application_id)
        else:
            final[d.application_id] = d
    hours = [(d.created_at - submitted[i]).total_seconds() / 3600 for i, d in final.items()]

    latest = (select(func.max(VerificationReport.id))
              .where(VerificationReport.application_id.in_(ids))
              .group_by(VerificationReport.application_id))
    flags: dict[str, Counter] = defaultdict(Counter)
    for name, status in db.session.execute(select(
            VerificationCheck.name, VerificationCheck.status)
            .where(VerificationCheck.report_id.in_(latest))):
        if status.value != "passed":
            flags[name][status.value] += 1

    by_service = Counter(name for _, name, _ in rows)
    daily = Counter(at.astimezone(UTC).date() for at in submitted.values())
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    now = utcnow()
    return {
        "includes_simulated": include_simulated,
        "simulated_count": sum(a.is_simulated for a in applications.values()),
        "totals": {
            "applications": len(ids),
            "pending": sum(a.status in PENDING for a in applications.values()),
            "approved": sum(d.decision.value == "APPROVED" for d in final.values()),
            "rejected": sum(d.decision.value == "REJECTED" for d in final.values()),
            "overdue": sum(bool(a.status == S.OFFICER_REVIEW and a.deadline_at
                                and a.deadline_at < now) for a in applications.values()),
        },
        "average_processing_hours": round(sum(hours) / len(hours), 1) if hours else None,
        "correction_rate": round(len(corrected) / len(ids), 3) if ids else None,
        "by_service": [{"name": n, "count": c} for n, c in by_service.most_common()],
        "backlog_by_status": [
            {"name": s.value, "count": sum(a.status == s for a in applications.values())}
            for s in PENDING],
        "daily_submissions": [{"date": d.isoformat(), "count": daily[d]} for d in days],
        "flags": [{"name": n, "failed": c["failed"], "review_required": c["review_required"]}
                  for n, c in sorted(flags.items(), key=lambda i: -sum(i[1].values()))],
        # Documents are not tied to a department or date range: this is the whole vault today.
        "documents": [{"name": s.value, "count": c} for s, c in db.session.execute(
            select(Document.status, func.count()).group_by(Document.status))],
        "officer_workload": workload(department_id),
    }


def workload(department_id: int | None = None) -> list[dict]:
    """Open applications currently assigned to each active officer."""
    open_count = (select(func.count()).select_from(OfficerAssignment)
                  .join(Application, Application.id == OfficerAssignment.application_id)
                  .where(OfficerAssignment.officer_id == User.id,
                         OfficerAssignment.unassigned_at.is_(None),
                         Application.status.in_(PENDING), ~Application.is_simulated)
                  .correlate(User).scalar_subquery())
    query = (select(User.id, User.full_name, Department.name, open_count)
             .join(OfficerProfile, OfficerProfile.user_id == User.id)
             .join(Department, Department.id == OfficerProfile.department_id)
             .where(User.is_active).order_by(User.full_name))
    if department_id:
        query = query.where(OfficerProfile.department_id == department_id)
    return [{"officer_id": i, "name": n, "department": d, "open": c}
            for i, n, d, c in db.session.execute(query)]
