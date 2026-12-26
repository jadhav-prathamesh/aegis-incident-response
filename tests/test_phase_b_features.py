"""Tests for Phase B features: persistence, /metrics, auth, workflow, webhooks, and dashboard client."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.api.app import app
from src.core.approval import create_approval_request
from src.core.audit import list_audit_events
from src.core.config import Settings, get_settings
from src.core.incident_store import get_incident, save_incident
from src.core.models import Incident, IncidentCategory, IncidentSeverity, IncidentStatus
from src.core.workflow import list_workflow_runs, run_incident_workflow
from src.dashboard.api_client import AegisAPIClient


class MetricsAndReadinessTests(unittest.TestCase):
    """Covers Issues #9 and #10 readiness."""

    def test_ready_reports_database_connected(self) -> None:
        client = TestClient(app)
        resp = client.get("/ready")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["database"], "connected")

    def test_metrics_endpoint_exposes_aegis_counters(self) -> None:
        client = TestClient(app)
        client.get("/health")
        resp = client.get("/metrics")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("aegis_http_requests_total", resp.text)
        self.assertIn("aegis_http_request_duration_seconds", resp.text)


class AuthMiddlewareTests(unittest.TestCase):
    """Covers Issue #7."""

    def test_api_key_enforced_when_configured(self) -> None:
        custom = Settings(environment="development", security={"api_key": "top-secret-key"})
        with patch("src.core.auth.get_settings", return_value=custom):
            client = TestClient(app)
            self.assertEqual(client.get("/api/v1/incidents").status_code, 401)
            self.assertEqual(
                client.get("/api/v1/incidents", headers={"X-API-Key": "wrong"}).status_code,
                401,
            )
            self.assertEqual(
                client.get("/api/v1/incidents", headers={"X-API-Key": "top-secret-key"}).status_code,
                200,
            )
            self.assertEqual(
                client.get(
                    "/api/v1/incidents",
                    headers={"Authorization": "Bearer top-secret-key"},
                ).status_code,
                200,
            )
            # Health & metrics stay open
            self.assertEqual(client.get("/health").status_code, 200)

    def test_non_dev_without_api_key_fails_closed(self) -> None:
        custom = Settings(environment="production", security={"api_key": ""})
        with patch("src.core.auth.get_settings", return_value=custom):
            client = TestClient(app)
            self.assertEqual(client.get("/api/v1/incidents").status_code, 503)


class PersistenceAndWorkflowTests(unittest.IsolatedAsyncioTestCase):
    """Covers Issues #10 and #17."""

    async def test_sev3_workflow_completes_in_dry_run_with_audit(self) -> None:
        inc = save_incident(
            Incident(
                title="API slow response",
                description="p95 latency rose to 1.8s",
                severity=IncidentSeverity.SEV3,
                status=IncidentStatus.OPEN,
                category=IncidentCategory.PERFORMANCE,
                source="test-wf",
                affected_services=["api-gateway"],
            )
        )
        run = await run_incident_workflow(
            inc.id,
            dry_run=True,
            log_lines=["INFO ok", "ERROR timeout connecting to cache"],
            actor="pytest",
        )
        self.assertEqual(run["status"], "COMPLETED")
        self.assertTrue(run["dry_run"])
        stages = [s["stage"] for s in run["steps"]]
        self.assertIn("orchestrator", stages)
        self.assertIn("planner", stages)
        self.assertIn("executor", stages)
        self.assertIn("observer", stages)
        self.assertIn("validator", stages)

        runs = list_workflow_runs(inc.id)
        self.assertTrue(any(r["id"] == run["id"] for r in runs))
        events = list_audit_events(incident_id=inc.id)
        event_types = {e["event_type"] for e in events}
        self.assertIn("incident.created", event_types)
        self.assertIn("workflow.started", event_types)
        self.assertIn("workflow.completed", event_types)

    async def test_sev1_workflow_pauses_at_approval_gate(self) -> None:
        inc = save_incident(
            Incident(
                title="Primary DB outage",
                description="All writes failing",
                severity=IncidentSeverity.SEV1,
                status=IncidentStatus.OPEN,
                category=IncidentCategory.DATABASE,
                source="test-wf",
                affected_services=["orders-api"],
            )
        )
        run = await run_incident_workflow(inc.id, dry_run=True, actor="pytest")
        self.assertEqual(run["status"], "AWAITING_APPROVAL")
        gate_step = [s for s in run["steps"] if s["stage"] == "approval_gate"]
        self.assertEqual(len(gate_step), 1)
        self.assertIn("approval_id", gate_step[0])

    def test_workflow_and_audit_api_endpoints(self) -> None:
        client = TestClient(app)
        created = client.post(
            "/api/v1/incidents",
            json={
                "title": "API workflow test",
                "description": "Triggered via REST",
                "severity": "SEV4",
                "category": "APPLICATION",
                "affected_services": ["billing"],
            },
        )
        self.assertEqual(created.status_code, 201)
        inc_id = created.json()["id"]

        wf = client.post(f"/api/v1/incidents/{inc_id}/run-workflow", json={"dry_run": True})
        self.assertEqual(wf.status_code, 200)
        self.assertEqual(wf.json()["status"], "COMPLETED")

        listed = client.get(f"/api/v1/incidents/{inc_id}/workflows")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.json()), 1)

        audit = client.get(f"/api/v1/incidents/{inc_id}/audit")
        self.assertEqual(audit.status_code, 200)
        self.assertTrue(len(audit.json()) >= 2)


class IntegrationsTests(unittest.TestCase):
    """Covers existing GitHub Issues #1 (PagerDuty) and #3 (Slack)."""

    def test_pagerduty_webhook_lifecycle(self) -> None:
        secret = "pd-webhook-secret"
        custom = get_settings().model_copy(
            update={"integration": get_settings().integration.model_copy(update={"pagerduty_secret": secret})}
        )
        with patch("src.api.routes.integrations.get_settings", return_value=custom):
            client = TestClient(app)
            body_dict = {
                "event": {
                    "event_type": "incident.triggered",
                    "data": {
                        "id": "PD-UNIT-001",
                        "title": "Checkout 5xx spike",
                        "urgency": "high",
                        "service": {"summary": "checkout-api"},
                    },
                }
            }
            raw = json.dumps(body_dict).encode("utf-8")
            good_sig = "v1=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()

            bad = client.post(
                "/api/v1/integrations/pagerduty/webhook",
                content=raw,
                headers={"Content-Type": "application/json", "X-PagerDuty-Signature": "v1=bad"},
            )
            self.assertEqual(bad.status_code, 401)

            ok = client.post(
                "/api/v1/integrations/pagerduty/webhook",
                content=raw,
                headers={"Content-Type": "application/json", "X-PagerDuty-Signature": good_sig},
            )
            self.assertEqual(ok.status_code, 200)
            data = ok.json()
            self.assertEqual(data["severity"], "SEV2")
            inc_id = data["incident_id"]
            self.assertIsNotNone(get_incident(inc_id))

            resolve_raw = json.dumps(
                {"event": {"event_type": "incident.resolved", "data": {"id": "PD-UNIT-001"}}}
            ).encode("utf-8")
            resolve_sig = "v1=" + hmac.new(secret.encode(), resolve_raw, hashlib.sha256).hexdigest()
            resolved = client.post(
                "/api/v1/integrations/pagerduty/webhook",
                content=resolve_raw,
                headers={"Content-Type": "application/json", "X-PagerDuty-Signature": resolve_sig},
            )
            self.assertEqual(resolved.status_code, 200)
            self.assertEqual(resolved.json()["status"], "RESOLVED")

    def test_slack_slash_commands_with_signature(self) -> None:
        secret = "slack-test-secret"
        custom = get_settings().model_copy(
            update={"integration": get_settings().integration.model_copy(update={"slack_signing_secret": secret})}
        )
        approval = create_approval_request("RESTART_SERVICE", "api-svc", {})
        with patch("src.api.routes.integrations.get_settings", return_value=custom):
            client = TestClient(app)

            def _post_slack(text: str, ts: int | None = None):
                timestamp = str(ts if ts is not None else int(time.time()))
                body = f"text={text.replace(' ', '+')}&user_name=oncall".encode()
                base = f"v0:{timestamp}:".encode() + body
                sig = "v0=" + hmac.new(secret.encode(), base, hashlib.sha256).hexdigest()
                return client.post(
                    "/api/v1/integrations/slack/commands",
                    content=body,
                    headers={
                        "Content-Type": "application/x-www-form-urlencoded",
                        "X-Slack-Request-Timestamp": timestamp,
                        "X-Slack-Signature": sig,
                    },
                )

            stale = _post_slack("status", ts=int(time.time()) - 900)
            self.assertEqual(stale.status_code, 401)

            status_resp = _post_slack("status")
            self.assertEqual(status_resp.status_code, 200)
            self.assertIn("Aegis Status", status_resp.json()["text"])

            approve_resp = _post_slack(f"approve {approval.id}")
            self.assertEqual(approve_resp.status_code, 200)
            self.assertIn("Approved", approve_resp.json()["text"])


class DashboardAPIClientTests(unittest.TestCase):
    """Covers Issue #11."""

    def test_api_client_headers_and_base_url(self) -> None:
        client = AegisAPIClient("http://api:8000/", api_key="abc123")
        self.assertEqual(client.base_url, "http://api:8000")
        self.assertEqual(client._headers(), {"X-API-Key": "abc123"})
