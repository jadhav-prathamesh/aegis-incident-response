"""Persistent append-only audit trail helpers."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from src.core.database import get_sync_db
from src.core.db_models import AuditLogRecord


def record_audit_event(
    event_type: str,
    actor: str = "system",
    incident_id: str | UUID | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Persist an audit event and return its serialized representation."""
    rec = AuditLogRecord(
        id=str(uuid4()),
        event_type=event_type,
        actor=actor,
        incident_id=str(incident_id) if incident_id else None,
        details=details or {},
        created_at=datetime.now(UTC),
    )
    with get_sync_db() as session:
        session.add(rec)
    return {
        "id": rec.id,
        "event_type": rec.event_type,
        "actor": rec.actor,
        "incident_id": rec.incident_id,
        "details": rec.details,
        "created_at": rec.created_at.isoformat(),
    }


def list_audit_events(incident_id: str | UUID | None = None, limit: int = 100) -> list[dict[str, Any]]:
    """Return audit events ordered oldest-to-newest (optionally filtered by incident)."""
    with get_sync_db() as session:
        stmt = select(AuditLogRecord).order_by(AuditLogRecord.created_at.asc())
        if incident_id is not None:
            stmt = stmt.where(AuditLogRecord.incident_id == str(incident_id))
        stmt = stmt.limit(max(1, min(limit, 500)))
        rows = session.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "event_type": r.event_type,
                "actor": r.actor,
                "incident_id": r.incident_id,
                "details": r.details,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
