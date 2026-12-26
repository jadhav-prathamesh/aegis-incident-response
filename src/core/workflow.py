"""End-to-end deterministic multi-agent incident workflow runner.

Executes the full lifecycle without requiring an external LLM key:
Orchestrator -> Planner (KB + similar incidents + policy check) ->
Approval Gate -> Action Dispatcher (dry-run safe) -> Observer -> Validator.
Every run and step is persisted to SQLAlchemy (``workflow_runs`` & ``audit_logs``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select

from src.agents.planner import validate_plan
from src.core.action_dispatcher import dispatch_action
from src.core.approval import create_approval_request, requires_approval
from src.core.audit import record_audit_event
from src.core.config import get_settings
from src.core.database import get_sync_db
from src.core.db_models import WorkflowRunRecord
from src.core.incident_store import get_incident, save_incident
from src.core.knowledge_base import search_knowledge_entries
from src.core.metrics import ACTIONS_DISPATCHED_TOTAL, WORKFLOW_RUNS_TOTAL
from src.core.models import Incident, IncidentSeverity, IncidentStatus
from src.core.monitoring import analyze_logs_simple
from src.core.similar_incidents import find_similar
from src.core.utils import enum_val
from src.core.validation import check_incident_compliance


def _build_default_plan(incident: Incident, kb_matches: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate a safe deterministic remediation plan grounded in matched runbooks."""
    target = incident.affected_services[0] if incident.affected_services else "primary-service"
    sev = enum_val(incident.severity)
    runbook_title = kb_matches[0]["title"] if kb_matches else "General incident triage"

    steps: list[dict[str, Any]] = [
        {
            "step_id": "diag-1",
            "action_type": "RUN_DIAGNOSTIC",
            "description": f"Collect baseline diagnostics guided by '{runbook_title}'",
            "target_resource": target,
            "target_resource_type": "VM",
            "parameters": {"commands": ["echo aegis-diagnostic-ok"]},
            "risk_level": "LOW",
            "requires_approval": False,
            "depends_on": [],
        }
    ]
    if sev in {IncidentSeverity.SEV1.value, IncidentSeverity.SEV2.value}:
        steps.append(
            {
                "step_id": "remediate-1",
                "action_type": "RESTART_SERVICE",
                "description": f"Restart degraded service '{target}' after diagnostic review",
                "target_resource": target,
                "target_resource_type": "CONTAINER",
                "parameters": {"namespace": "default"},
                "risk_level": "HIGH",
                "requires_approval": True,
                "rollback_action": {"action_type": "ROLLBACK_DEPLOYMENT", "target": target},
                "depends_on": ["diag-1"],
            }
        )
    else:
        steps.append(
            {
                "step_id": "notify-1",
                "action_type": "NOTIFY_ONCALL",
                "description": f"Notify on-call channel for {sev} incident",
                "target_resource": target,
                "target_resource_type": "CONTAINER",
                "parameters": {"channel": "#incidents", "message": incident.title},
                "risk_level": "LOW",
                "requires_approval": False,
                "depends_on": ["diag-1"],
            }
        )

    return {
        "plan_id": f"plan-{uuid4().hex[:8]}",
        "incident_id": str(incident.id),
        "title": f"Remediation plan for {incident.title}",
        "steps": steps,
    }


def _persist_workflow(
    run_id: str,
    incident_id: str,
    status: str,
    dry_run: bool,
    steps: list[dict[str, Any]],
    summary: str,
    started_at: datetime,
    completed_at: datetime | None,
) -> dict[str, Any]:
    with get_sync_db() as session:
        rec = session.get(WorkflowRunRecord, run_id)
        if rec is None:
            rec = WorkflowRunRecord(id=run_id, incident_id=incident_id, started_at=started_at)
            session.add(rec)
        rec.status = status
        rec.dry_run = dry_run
        rec.steps = steps
        rec.summary = summary
        rec.completed_at = completed_at
    return {
        "id": run_id,
        "incident_id": incident_id,
        "status": status,
        "dry_run": dry_run,
        "steps": steps,
        "summary": summary,
        "started_at": started_at.isoformat(),
        "completed_at": completed_at.isoformat() if completed_at else None,
    }


async def run_incident_workflow(
    incident_id: str | UUID,
    dry_run: bool | None = None,
    log_lines: list[str] | None = None,
    actor: str = "workflow-runner",
) -> dict[str, Any]:
    """Run Orchestrator -> Planner -> Policy -> Approval -> Executor -> Observer -> Validator."""
    incident = get_incident(incident_id)
    if incident is None:
        raise ValueError(f"Incident '{incident_id}' not found")

    settings = get_settings()
    effective_dry_run = settings.self_healing.dry_run if dry_run is None else dry_run
    run_id = str(uuid4())
    started_at = datetime.now(UTC)
    trace: list[dict[str, Any]] = []

    record_audit_event(
        event_type="workflow.started",
        actor=actor,
        incident_id=str(incident.id),
        details={"workflow_id": run_id, "dry_run": effective_dry_run},
    )

    # 1. Orchestrator decision (deterministic routing)
    sev = enum_val(incident.severity)
    trace.append(
        {
            "stage": "orchestrator",
            "status": "completed",
            "detail": f"Triaged {sev} incident '{incident.title}' -> routing to planner",
        }
    )

    # 2. Planner: runbook search + similar incidents + policy check
    kb_matches = await search_knowledge_entries(
        query=f"{enum_val(incident.category)} {sev} {incident.title}",
        category="runbooks",
        top_k=3,
    )
    similar = await find_similar(incident, limit=3)
    plan = _build_default_plan(incident, kb_matches)
    policy = await validate_plan.ainvoke({"plan": plan})
    trace.append(
        {
            "stage": "planner",
            "status": "completed" if policy["valid"] else "failed",
            "kb_matches": [m.get("title") for m in kb_matches],
            "similar_count": len(similar),
            "policy": policy,
            "plan_id": plan["plan_id"],
        }
    )
    if not policy["valid"]:
        completed = datetime.now(UTC)
        summary = f"Workflow halted by plan policy: {'; '.join(policy['errors'])}"
        WORKFLOW_RUNS_TOTAL.labels(status="POLICY_BLOCKED", dry_run=str(effective_dry_run).lower()).inc()
        return _persist_workflow(
            run_id, str(incident.id), "POLICY_BLOCKED", effective_dry_run, trace, summary, started_at, completed
        )

    # 3. Approval gate + 4. Executor
    execution_id = str(uuid4())
    for step in plan["steps"]:
        needs_approval = bool(step.get("requires_approval")) or requires_approval(
            step["action_type"], step.get("risk_level", "LOW")
        )
        if needs_approval and settings.self_healing.approval_required:
            approval = create_approval_request(
                action_type=step["action_type"],
                target_resource=step["target_resource"],
                parameters=step.get("parameters", {}),
                incident_id=str(incident.id),
                execution_id=execution_id,
            )
            if approval.status.value == "PENDING":
                incident.status = IncidentStatus.INVESTIGATING
                save_incident(incident)
                trace.append(
                    {
                        "stage": "approval_gate",
                        "status": "awaiting_approval",
                        "step_id": step["step_id"],
                        "action_type": step["action_type"],
                        "approval_id": str(approval.id),
                    }
                )
                summary = (
                    f"Paused awaiting human approval ({approval.id}) for {step['action_type']} "
                    f"on {step['target_resource']}"
                )
                WORKFLOW_RUNS_TOTAL.labels(
                    status="AWAITING_APPROVAL", dry_run=str(effective_dry_run).lower()
                ).inc()
                return _persist_workflow(
                    run_id,
                    str(incident.id),
                    "AWAITING_APPROVAL",
                    effective_dry_run,
                    trace,
                    summary,
                    started_at,
                    None,
                )

        result = await dispatch_action(
            action_type=step["action_type"],
            target_resource=step["target_resource"],
            target_resource_type=step["target_resource_type"],
            parameters=step.get("parameters", {}),
            incident_id=str(incident.id),
            execution_id=execution_id,
            dry_run=effective_dry_run,
        )
        ACTIONS_DISPATCHED_TOTAL.labels(
            action_type=step["action_type"],
            dry_run=str(effective_dry_run).lower(),
            success=str(result["success"]).lower(),
        ).inc()
        trace.append(
            {
                "stage": "executor",
                "step_id": step["step_id"],
                "action_type": step["action_type"],
                "dry_run": effective_dry_run,
                "success": result["success"],
                "output": result["output"],
                "error": result["error"],
            }
        )

    # 5. Observer: log analysis snapshot
    log_report = await analyze_logs_simple(
        resource_ids=incident.affected_resources or incident.affected_services,
        log_lines=log_lines,
    )
    trace.append({"stage": "observer", "status": log_report["status"], "summary": log_report["summary"]})

    # 6. Validator: real compliance check
    compliance = await check_incident_compliance(str(incident.id), execution_id=execution_id)
    trace.append({"stage": "validator", "compliant": compliance["compliant"], "summary": compliance["summary"]})

    final_status = "COMPLETED" if compliance["compliant"] else "COMPLETED_WITH_WARNINGS"
    incident.status = IncidentStatus.RESOLVING if effective_dry_run else IncidentStatus.RESOLVED
    if not effective_dry_run:
        incident.resolved_at = datetime.now(UTC)
    save_incident(incident)

    completed = datetime.now(UTC)
    summary = (
        f"Workflow finished ({final_status}, dry_run={effective_dry_run}): "
        f"{len(plan['steps'])} step(s) executed; {compliance['summary']}"
    )
    record_audit_event(
        event_type="workflow.completed",
        actor=actor,
        incident_id=str(incident.id),
        details={"workflow_id": run_id, "status": final_status, "dry_run": effective_dry_run},
    )
    WORKFLOW_RUNS_TOTAL.labels(status=final_status, dry_run=str(effective_dry_run).lower()).inc()
    return _persist_workflow(
        run_id, str(incident.id), final_status, effective_dry_run, trace, summary, started_at, completed
    )


def list_workflow_runs(incident_id: str | UUID) -> list[dict[str, Any]]:
    """Return workflow runs for an incident ordered newest-first."""
    with get_sync_db() as session:
        stmt = (
            select(WorkflowRunRecord)
            .where(WorkflowRunRecord.incident_id == str(incident_id))
            .order_by(WorkflowRunRecord.started_at.desc())
        )
        rows = session.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "incident_id": r.incident_id,
                "status": r.status,
                "dry_run": r.dry_run,
                "steps": r.steps,
                "summary": r.summary,
                "started_at": r.started_at.isoformat(),
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
            }
            for r in rows
        ]
