"""External webhook integrations: PagerDuty (Issue #1) and Slack commands (Issue #3)."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request

from src.core.approval import approve_request, list_pending_approvals
from src.core.config import get_settings
from src.core.incident_store import (
    get_incident,
    get_incident_by_source_id,
    list_incidents,
    save_incident,
)
from src.core.models import Incident, IncidentCategory, IncidentSeverity, IncidentStatus
from src.core.similar_incidents import index_incident
from src.core.utils import enum_val
from src.core.workflow import run_incident_workflow

router = APIRouter()

_PD_SEVERITY_MAP = {
    "critical": IncidentSeverity.SEV1,
    "error": IncidentSeverity.SEV2,
    "warning": IncidentSeverity.SEV3,
    "info": IncidentSeverity.SEV4,
    "high": IncidentSeverity.SEV2,
    "low": IncidentSeverity.SEV4,
}


def _verify_hmac_hex(secret: str, body: bytes, signature_header: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    candidates = [part.strip() for part in signature_header.split(",") if part.strip()]
    for cand in candidates:
        token = cand.split("=", 1)[-1]
        if hmac.compare_digest(token, expected):
            return True
    return False


def _verify_slack_signature(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    try:
        ts_int = int(timestamp)
    except ValueError:
        return False
    if abs(time.time() - ts_int) > 300:
        return False
    basestring = f"v0:{timestamp}:".encode() + body
    digest = "v0=" + hmac.new(secret.encode("utf-8"), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, signature)


@router.post("/pagerduty/webhook")
async def pagerduty_webhook(request: Request) -> dict[str, Any]:
    """Ingest PagerDuty v3 webhook events (triggered, acknowledged, resolved)."""
    settings = get_settings()
    body = await request.body()

    secret = settings.integration.pagerduty_secret.strip()
    if secret:
        sig = request.headers.get("X-PagerDuty-Signature", "")
        if not sig or not _verify_hmac_hex(secret, body, sig):
            raise HTTPException(status_code=401, detail="Invalid PagerDuty signature.")

    payload = await request.json()
    event = payload.get("event", {})
    event_type = str(event.get("event_type", ""))
    data = event.get("data", {})
    ext_id = str(data.get("id", "")).strip()
    if not ext_id:
        raise HTTPException(status_code=400, detail="Missing event.data.id in PagerDuty payload.")

    if event_type == "incident.triggered":
        urgency = str(data.get("urgency", "low")).lower()
        sev = _PD_SEVERITY_MAP.get(urgency, IncidentSeverity.SEV3)
        service_name = str((data.get("service") or {}).get("summary", "")).strip()
        inc = Incident(
            title=str(data.get("title") or f"PagerDuty incident {ext_id}"),
            description=str(data.get("html_url") or data.get("title") or "Ingested from PagerDuty"),
            severity=sev,
            status=IncidentStatus.OPEN,
            category=IncidentCategory.UNKNOWN,
            source="pagerduty",
            source_id=ext_id,
            affected_services=[service_name] if service_name else [],
            tags=["pagerduty"],
        )
        saved = save_incident(inc)
        await index_incident(saved)
        workflow = None
        if payload.get("auto_run_workflow"):
            workflow = await run_incident_workflow(saved.id, actor="pagerduty-webhook")
        return {
            "accepted": True,
            "event_type": event_type,
            "incident_id": str(saved.id),
            "severity": enum_val(saved.severity),
            "workflow_status": workflow["status"] if workflow else None,
        }

    existing = get_incident_by_source_id("pagerduty", ext_id)
    if existing is None:
        return {"accepted": True, "event_type": event_type, "matched": False}

    if event_type == "incident.acknowledged":
        existing.status = IncidentStatus.ACKNOWLEDGED
        existing.acknowledged_at = datetime.now(UTC)
        save_incident(existing)
    elif event_type == "incident.resolved":
        existing.status = IncidentStatus.RESOLVED
        existing.resolved_at = datetime.now(UTC)
        save_incident(existing)

    return {
        "accepted": True,
        "event_type": event_type,
        "matched": True,
        "incident_id": str(existing.id),
        "status": enum_val(existing.status),
    }


@router.post("/slack/commands")
async def slack_commands(request: Request) -> dict[str, Any]:
    """Handle Slack slash commands: /aegis status | summarize <id> | approve <id>."""
    settings = get_settings()
    body = await request.body()

    signing_secret = settings.integration.slack_signing_secret.strip()
    if signing_secret:
        ts = request.headers.get("X-Slack-Request-Timestamp", "")
        sig = request.headers.get("X-Slack-Signature", "")
        if not ts or not sig or not _verify_slack_signature(signing_secret, ts, body, sig):
            raise HTTPException(status_code=401, detail="Invalid Slack signature.")

    form = await request.form()
    text = str(form.get("text", "")).strip()
    user_name = str(form.get("user_name", "slack-user")).strip() or "slack-user"
    parts = text.split()
    subcmd = parts[0].lower() if parts else "status"

    if subcmd == "status":
        incidents = list_incidents()
        active = [
            i for i in incidents if enum_val(i.status) not in {"RESOLVED", "CLOSED", "CANCELLED"}
        ]
        pending = list_pending_approvals()
        lines = [
            f"*Aegis Status:* {len(active)} active incident(s), {len(pending)} pending approval(s)"
        ]
        for inc in active[:5]:
            lines.append(f"• [{enum_val(inc.severity)}] {inc.title} (`{inc.id}`) — {enum_val(inc.status)}")
        return {"response_type": "ephemeral", "text": "\n".join(lines)}

    if subcmd == "summarize" and len(parts) >= 2:
        inc = get_incident(parts[1])
        if inc is None:
            return {"response_type": "ephemeral", "text": f"Incident `{parts[1]}` not found."}
        return {
            "response_type": "ephemeral",
            "text": (
                f"*[{enum_val(inc.severity)}] {inc.title}*\n"
                f"Status: {enum_val(inc.status)} | Source: {inc.source}\n"
                f"Description: {inc.description}\n"
                f"Root cause: {inc.root_cause or 'Pending RCA'}"
            ),
        }

    if subcmd == "approve" and len(parts) >= 2:
        try:
            approval_id = UUID(parts[1])
        except ValueError:
            return {"response_type": "ephemeral", "text": f"Invalid approval ID `{parts[1]}`."}
        approved = approve_request(approval_id, approver=user_name, notes="Approved via Slack")
        if approved is None:
            return {"response_type": "ephemeral", "text": f"Pending approval `{parts[1]}` not found."}
        return {
            "response_type": "in_channel",
            "text": f"Approved `{approved.action_type}` on `{approved.target_resource}` by {user_name}.",
        }

    return {
        "response_type": "ephemeral",
        "text": "Usage: `/aegis status` | `/aegis summarize <incident_id>` | `/aegis approve <approval_id>`",
    }
