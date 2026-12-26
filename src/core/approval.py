"""Persistent approval workflow for high-risk remediation actions."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from src.core.audit import record_audit_event
from src.core.config import get_settings
from src.core.database import get_sync_db
from src.core.db_models import ApprovalRecord
from src.core.logging import get_logger
from src.core.metrics import APPROVALS_TOTAL

logger = get_logger(__name__)
settings = get_settings()


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


class ApprovalStatus(StrEnum):
    """Possible states of an approval request."""

    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    TIMED_OUT = "TIMED_OUT"


class ApprovalRequest:
    """An approval request for a high-risk action."""

    def __init__(
        self,
        action_type: str,
        target_resource: str,
        parameters: dict[str, Any],
        incident_id: str | None = None,
        execution_id: str | None = None,
        requested_by: str = "executor_agent",
        timeout_minutes: int | None = None,
        request_id: UUID | None = None,
        status: ApprovalStatus = ApprovalStatus.PENDING,
        created_at: datetime | None = None,
        resolved_at: datetime | None = None,
        resolved_by: str | None = None,
        rejection_reason: str | None = None,
        notes: list[dict[str, Any]] | None = None,
    ):
        self.id: UUID = request_id or uuid4()
        self.action_type = action_type
        self.target_resource = target_resource
        self.parameters = parameters
        self.incident_id = incident_id
        self.execution_id = execution_id
        self.requested_by = requested_by
        self.status: ApprovalStatus = status
        self.created_at: datetime = _ensure_utc(created_at) or datetime.now(UTC)
        self.timeout_minutes = timeout_minutes or max(1, settings.agent.default_timeout // 60)
        self.resolved_at: datetime | None = _ensure_utc(resolved_at)
        self.resolved_by: str | None = resolved_by
        self.rejection_reason: str | None = rejection_reason
        self.notes: list[dict[str, Any]] = list(notes or [])

    @property
    def is_expired(self) -> bool:
        """Check if this request has exceeded its timeout."""
        if self.status != ApprovalStatus.PENDING:
            return False
        expiry = self.created_at + timedelta(minutes=self.timeout_minutes)
        return datetime.now(UTC) > expiry

    def approve(self, approver: str = "system", notes: str = "") -> None:
        """Mark this request as approved."""
        self.status = ApprovalStatus.APPROVED
        self.resolved_at = datetime.now(UTC)
        self.resolved_by = approver
        if notes:
            self.notes.append(
                {
                    "author": approver,
                    "content": notes,
                    "timestamp": self.resolved_at.isoformat(),
                }
            )

    def reject(self, reason: str, rejector: str = "system") -> None:
        """Mark this request as rejected."""
        self.status = ApprovalStatus.REJECTED
        self.resolved_at = datetime.now(UTC)
        self.resolved_by = rejector
        self.rejection_reason = reason
        self.notes.append(
            {
                "author": rejector,
                "content": f"Rejected: {reason}",
                "timestamp": self.resolved_at.isoformat(),
            }
        )

    def timeout(self) -> None:
        """Mark this request as timed out."""
        self.status = ApprovalStatus.TIMED_OUT
        self.resolved_at = datetime.now(UTC)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return {
            "id": str(self.id),
            "action_type": self.action_type,
            "target_resource": self.target_resource,
            "parameters": self.parameters,
            "incident_id": self.incident_id,
            "execution_id": self.execution_id,
            "requested_by": self.requested_by,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolved_by": self.resolved_by,
            "rejection_reason": self.rejection_reason,
            "notes": self.notes,
            "is_expired": self.is_expired,
        }


def _record_to_request(rec: ApprovalRecord) -> ApprovalRequest:
    return ApprovalRequest(
        action_type=rec.action_type,
        target_resource=rec.target_resource,
        parameters=dict(rec.parameters or {}),
        incident_id=rec.incident_id,
        execution_id=rec.execution_id,
        requested_by=rec.requested_by,
        timeout_minutes=rec.timeout_minutes,
        request_id=UUID(rec.id),
        status=ApprovalStatus(rec.status),
        created_at=rec.created_at,
        resolved_at=rec.resolved_at,
        resolved_by=rec.resolved_by,
        rejection_reason=rec.rejection_reason,
        notes=list(rec.notes or []),
    )


def _persist_request(request: ApprovalRequest) -> None:
    with get_sync_db() as session:
        rec = session.get(ApprovalRecord, str(request.id))
        if rec is None:
            rec = ApprovalRecord(id=str(request.id))
            session.add(rec)
        rec.action_type = request.action_type
        rec.target_resource = request.target_resource
        rec.parameters = dict(request.parameters)
        rec.incident_id = request.incident_id
        rec.execution_id = request.execution_id
        rec.requested_by = request.requested_by
        rec.status = request.status.value
        rec.timeout_minutes = request.timeout_minutes
        rec.created_at = request.created_at
        rec.resolved_at = request.resolved_at
        rec.resolved_by = request.resolved_by
        rec.rejection_reason = request.rejection_reason
        rec.notes = list(request.notes)


def create_approval_request(
    action_type: str,
    target_resource: str,
    parameters: dict[str, Any],
    incident_id: str | None = None,
    execution_id: str | None = None,
    auto_approve_in_dev: bool | None = None,
) -> ApprovalRequest:
    """Create and persist a new approval request.

    Defaults to ``PENDING`` so human approval is never silently bypassed.
    """
    request = ApprovalRequest(
        action_type=action_type,
        target_resource=target_resource,
        parameters=parameters,
        incident_id=incident_id,
        execution_id=execution_id,
    )

    current_settings = get_settings()
    is_dev = getattr(current_settings, "environment", "development") == "development"
    approval_required = bool(getattr(current_settings.self_healing, "approval_required", True))
    should_auto_approve = is_dev and (
        auto_approve_in_dev is True or (auto_approve_in_dev is None and not approval_required)
    )
    if should_auto_approve:
        request.approve(approver="auto-approver", notes="Auto-approved in development environment")
        logger.info(
            "Approval auto-approved (explicit dev override)",
            approval_id=str(request.id),
            action_type=action_type,
        )
    else:
        logger.info(
            "Approval request created",
            approval_id=str(request.id),
            action_type=action_type,
            target=target_resource,
        )

    _persist_request(request)
    APPROVALS_TOTAL.labels(status=request.status.value).inc()
    record_audit_event(
        event_type=f"approval.{request.status.value.lower()}",
        actor=request.resolved_by or request.requested_by,
        incident_id=incident_id,
        details={
            "approval_id": str(request.id),
            "action_type": action_type,
            "target_resource": target_resource,
        },
    )
    return request


def get_approval_request(approval_id: UUID) -> ApprovalRequest | None:
    """Retrieve an approval request by ID."""
    with get_sync_db() as session:
        rec = session.get(ApprovalRecord, str(approval_id))
        return _record_to_request(rec) if rec is not None else None


def list_pending_approvals() -> list[ApprovalRequest]:
    """List all unexpired pending approval requests (marking expired rows TIMED_OUT)."""
    pending: list[ApprovalRequest] = []
    expired: list[ApprovalRequest] = []
    with get_sync_db() as session:
        stmt = (
            select(ApprovalRecord)
            .where(ApprovalRecord.status == ApprovalStatus.PENDING.value)
            .order_by(ApprovalRecord.created_at.desc())
        )
        for rec in session.scalars(stmt).all():
            req = _record_to_request(rec)
            if req.is_expired:
                req.timeout()
                rec.status = req.status.value
                rec.resolved_at = req.resolved_at
                expired.append(req)
            else:
                pending.append(req)
    for req in expired:
        APPROVALS_TOTAL.labels(status=ApprovalStatus.TIMED_OUT.value).inc()
    return pending


def list_all_approvals() -> list[ApprovalRequest]:
    """List all approval requests newest-first."""
    with get_sync_db() as session:
        stmt = select(ApprovalRecord).order_by(ApprovalRecord.created_at.desc())
        return [_record_to_request(rec) for rec in session.scalars(stmt).all()]


def approve_request(
    approval_id: UUID,
    approver: str = "manual",
    notes: str = "",
) -> ApprovalRequest | None:
    """Approve a pending request."""
    req = get_approval_request(approval_id)
    if req is None or req.status != ApprovalStatus.PENDING:
        return None
    req.approve(approver=approver, notes=notes)
    _persist_request(req)
    APPROVALS_TOTAL.labels(status=ApprovalStatus.APPROVED.value).inc()
    record_audit_event(
        event_type="approval.approved",
        actor=approver,
        incident_id=req.incident_id,
        details={"approval_id": str(approval_id), "notes": notes},
    )
    logger.info("Approval granted", approval_id=str(approval_id), approver=approver)
    return req


def reject_request(
    approval_id: UUID,
    reason: str,
    rejector: str = "manual",
) -> ApprovalRequest | None:
    """Reject a pending request."""
    req = get_approval_request(approval_id)
    if req is None or req.status != ApprovalStatus.PENDING:
        return None
    req.reject(reason=reason, rejector=rejector)
    _persist_request(req)
    APPROVALS_TOTAL.labels(status=ApprovalStatus.REJECTED.value).inc()
    record_audit_event(
        event_type="approval.rejected",
        actor=rejector,
        incident_id=req.incident_id,
        details={"approval_id": str(approval_id), "reason": reason},
    )
    logger.info("Approval rejected", approval_id=str(approval_id), rejector=rejector, reason=reason)
    return req


def requires_approval(action_type: str, risk_level: str = "LOW") -> bool:
    """Determine whether an action requires human approval."""
    always_require = {
        "RESTART_SERVICE",
        "ROLLBACK_DEPLOYMENT",
        "FAILOVER",
        "ISOLATE_HOST",
        "BLOCK_IP",
        "CUSTOM_SCRIPT",
        "SCALE_DOWN",
        "FLUSH_QUEUE",
    }
    if action_type in always_require:
        return True
    return risk_level == "CRITICAL"
