"""Regression tests for Phase A security, config, monitoring, validation, and policy fixes."""

from __future__ import annotations

import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from src.agents.planner import validate_plan
from src.agents.validator import check_service_health
from src.core.action_dispatcher import dispatch_action
from src.core.config import Settings
from src.core.incident_store import save_incident
from src.core.models import Incident, IncidentCategory, IncidentSeverity, IncidentStatus
from src.core.monitoring import analyze_logs_simple
from src.core.validation import check_incident_compliance


class PhaseASecurityAndValidationTests(unittest.IsolatedAsyncioTestCase):
    """Covers Issues #5, #6, #8, #13, #14, #15."""

    def test_config_defaults_safe_and_aligned(self) -> None:
        s = Settings()
        self.assertTrue(s.self_healing.dry_run)
        self.assertTrue(s.self_healing.approval_required)
        self.assertFalse(s.self_healing.allow_custom_scripts)
        self.assertEqual(s.vector_db.embedding_dimension, 1536)
        self.assertTrue(s.database.is_sqlite)

    async def test_custom_script_blocked_by_default(self) -> None:
        result = await dispatch_action(
            action_type="CUSTOM_SCRIPT",
            target_resource="web-1",
            target_resource_type="VM",
            parameters={"script": "echo pwned"},
            dry_run=False,
        )
        self.assertFalse(result["success"])
        self.assertIn("disabled by policy", result["error"])

    async def test_block_ip_rejects_injection(self) -> None:
        result = await dispatch_action(
            action_type="BLOCK_IP",
            target_resource="1.2.3.4; rm -rf /",
            target_resource_type="VM",
            parameters={"ip": "1.2.3.4; rm -rf /"},
            dry_run=False,
        )
        self.assertFalse(result["success"])
        self.assertIn("does not appear to be an IPv4 or IPv6 address", result["error"])

    async def test_isolate_host_rejects_invalid_hostname(self) -> None:
        result = await dispatch_action(
            action_type="ISOLATE_HOST",
            target_resource="web1;whoami",
            target_resource_type="VM",
            parameters={},
            dry_run=False,
        )
        self.assertFalse(result["success"])
        self.assertIn("Invalid hostname", result["error"])

    async def test_collect_logs_rejects_path_traversal(self) -> None:
        result = await dispatch_action(
            action_type="COLLECT_LOGS",
            target_resource="api",
            target_resource_type="VM",
            parameters={"log_path": "/var/log/../../etc"},
            dry_run=False,
        )
        self.assertFalse(result["success"])
        self.assertIn("Path traversal", result["error"])

    async def test_restart_k8s_rejects_bad_name(self) -> None:
        result = await dispatch_action(
            action_type="RESTART_SERVICE",
            target_resource="api;curl evil.com",
            target_resource_type="CONTAINER",
            parameters={"namespace": "default"},
            dry_run=False,
        )
        self.assertFalse(result["success"])
        self.assertIn("Invalid Kubernetes deployment name", result["error"])

    async def test_analyze_logs_no_lines_returns_unknown(self) -> None:
        res = await analyze_logs_simple(["api-1"])
        self.assertEqual(res["status"], "unknown")
        self.assertEqual(res["lines_scanned"], 0)

    async def test_analyze_logs_detects_oom_and_errors(self) -> None:
        res = await analyze_logs_simple(
            ["api-1"],
            log_lines=[
                "INFO request ok 200",
                "ERROR db timeout after 30s",
                "FATAL OOMKilled container api-1",
            ],
        )
        self.assertEqual(res["status"], "unhealthy")
        self.assertEqual(res["lines_scanned"], 3)
        patterns = {a["pattern"] for a in res["anomalies"]}
        self.assertIn("OOMKilled", patterns)
        self.assertIn("ERROR", patterns)

    async def test_analyze_logs_clean_returns_healthy(self) -> None:
        res = await analyze_logs_simple(["api-1"], log_lines=["INFO health 200 ok"])
        self.assertEqual(res["status"], "healthy")
        self.assertEqual(res["anomalies"], [])

    async def test_validator_health_endpoint_scheme_matches(self) -> None:
        mock_check = AsyncMock(return_value={"healthy": True, "message": "HTTP 200 OK"})
        with patch("src.agents.validator.check_http_health", mock_check):
            res = await check_service_health.ainvoke({"service_name": "api-svc"})
        self.assertEqual(res["endpoint"], "http://api-svc/health")

    async def test_validate_plan_enforces_policy(self) -> None:
        bad = await validate_plan.ainvoke(
            {
                "plan": {
                    "plan_id": "p1",
                    "steps": [
                        {
                            "step_id": "s1",
                            "action_type": "RESTART_SERVICE",
                            "risk_level": "HIGH",
                            "requires_approval": False,
                        },
                        {
                            "step_id": "s2",
                            "action_type": "RUN_DIAGNOSTIC",
                            "depends_on": ["missing"],
                        },
                    ],
                }
            }
        )
        self.assertFalse(bad["valid"])
        self.assertTrue(len(bad["errors"]) >= 2)
        self.assertTrue(len(bad["warnings"]) >= 1)

        good = await validate_plan.ainvoke(
            {
                "plan": {
                    "plan_id": "p2",
                    "steps": [
                        {
                            "step_id": "s1",
                            "action_type": "RUN_DIAGNOSTIC",
                            "risk_level": "LOW",
                            "requires_approval": False,
                        }
                    ],
                }
            }
        )
        self.assertTrue(good["valid"])

    async def test_compliance_uses_real_incident_and_sla(self) -> None:
        inc = Incident(
            title="High latency",
            description="p95 above 2s",
            severity=IncidentSeverity.SEV1,
            status=IncidentStatus.OPEN,
            category=IncidentCategory.PERFORMANCE,
            source="test",
            created_at=datetime.now(UTC) - timedelta(minutes=120),
        )
        saved = save_incident(inc)
        res = await check_incident_compliance(str(saved.id), execution_id="exec-1")
        self.assertFalse(res["compliant"])
        names = {v["name"] for v in res["violations"]}
        self.assertIn("timeline_met", names)

        missing = await check_incident_compliance("00000000-0000-0000-0000-000000000000", None)
        self.assertFalse(missing["compliant"])
        self.assertEqual(missing["rules_passed"], 0)
