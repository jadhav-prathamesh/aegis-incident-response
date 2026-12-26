"""Persistent incident repository backed by SQLAlchemy (SQLite default / PostgreSQL ready)."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import delete, select

from src.core.audit import record_audit_event
from src.core.database import get_sync_db
from src.core.db_models import IncidentRecord
from src.core.metrics import INCIDENTS_CREATED_TOTAL
from src.core.models import (
    Incident,
    IncidentCategory,
    IncidentSeverity,
    IncidentStatus,
    TicketPriority,
)
from src.core.utils import enum_val


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _record_to_model(rec: IncidentRecord) -> Incident:
    return Incident(
        id=UUID(rec.id),
        title=rec.title,
        description=rec.description,
        severity=IncidentSeverity(rec.severity),
        status=IncidentStatus(rec.status),
        category=IncidentCategory(rec.category),
        priority=TicketPriority(rec.priority),
        source=rec.source,
        source_id=rec.source_id,
        affected_services=list(rec.affected_services or []),
        affected_resources=list(rec.affected_resources or []),
        assigned_to=rec.assigned_to,
        assigned_team=rec.assigned_team,
        root_cause=rec.root_cause,
        resolution=rec.resolution,
        tags=list(rec.tags or []),
        metadata=dict(rec.extra_metadata or {}),
        created_at=_ensure_utc(rec.created_at) or datetime.now(UTC),
        updated_at=_ensure_utc(rec.updated_at) or datetime.now(UTC),
        detected_at=_ensure_utc(rec.detected_at) or datetime.now(UTC),
        acknowledged_at=_ensure_utc(rec.acknowledged_at),
        resolved_at=_ensure_utc(rec.resolved_at),
        closed_at=_ensure_utc(rec.closed_at),
    )


def save_incident(incident: Incident) -> Incident:
    """Create or update an incident in the configured SQLAlchemy database."""
    inc_id = str(incident.id)
    now = datetime.now(UTC)
    is_new = False
    with get_sync_db() as session:
        existing = session.get(IncidentRecord, inc_id)
        if existing is None:
            is_new = True
            existing = IncidentRecord(id=inc_id)
            session.add(existing)

        existing.title = incident.title
        existing.description = incident.description
        existing.severity = enum_val(incident.severity)
        existing.status = enum_val(incident.status)
        existing.category = enum_val(incident.category)
        existing.priority = enum_val(incident.priority)
        existing.source = incident.source
        existing.source_id = incident.source_id
        existing.affected_services = list(incident.affected_services)
        existing.affected_resources = list(incident.affected_resources)
        existing.assigned_to = incident.assigned_to
        existing.assigned_team = incident.assigned_team
        existing.root_cause = incident.root_cause
        existing.resolution = incident.resolution
        existing.tags = list(incident.tags)
        existing.extra_metadata = dict(incident.metadata)
        existing.created_at = _ensure_utc(incident.created_at) or now
        existing.updated_at = now
        existing.detected_at = _ensure_utc(incident.detected_at) or now
        existing.acknowledged_at = _ensure_utc(incident.acknowledged_at)
        existing.resolved_at = _ensure_utc(incident.resolved_at)
        existing.closed_at = _ensure_utc(incident.closed_at)

    if is_new:
        INCIDENTS_CREATED_TOTAL.labels(
            severity=enum_val(incident.severity),
            source=incident.source,
        ).inc()
        record_audit_event(
            event_type="incident.created",
            actor=incident.source,
            incident_id=inc_id,
            details={"title": incident.title, "severity": enum_val(incident.severity)},
        )
    else:
        record_audit_event(
            event_type="incident.updated",
            actor="system",
            incident_id=inc_id,
            details={"status": enum_val(incident.status), "severity": enum_val(incident.severity)},
        )
    return incident


def get_incident(incident_id: UUID | str) -> Incident | None:
    """Fetch an incident by UUID."""
    try:
        normalized_id = str(incident_id if isinstance(incident_id, UUID) else UUID(str(incident_id)))
    except ValueError:
        return None
    with get_sync_db() as session:
        rec = session.get(IncidentRecord, normalized_id)
        return _record_to_model(rec) if rec is not None else None


def get_incident_by_source_id(source: str, source_id: str) -> Incident | None:
    """Fetch the most recent incident matching a source + external source_id."""
    with get_sync_db() as session:
        stmt = (
            select(IncidentRecord)
            .where(IncidentRecord.source == source, IncidentRecord.source_id == source_id)
            .order_by(IncidentRecord.created_at.desc())
        )
        rec = session.scalars(stmt).first()
        return _record_to_model(rec) if rec is not None else None


def list_incidents() -> list[Incident]:
    """Return all persisted incidents ordered newest-first."""
    with get_sync_db() as session:
        stmt = select(IncidentRecord).order_by(IncidentRecord.created_at.desc())
        rows = session.scalars(stmt).all()
        return [_record_to_model(r) for r in rows]


def delete_incident(incident_id: UUID | str) -> bool:
    """Delete an incident by UUID; returns True if a row was deleted."""
    try:
        normalized_id = str(incident_id if isinstance(incident_id, UUID) else UUID(str(incident_id)))
    except ValueError:
        return False
    with get_sync_db() as session:
        res = session.execute(delete(IncidentRecord).where(IncidentRecord.id == normalized_id))
        return bool(res.rowcount)
