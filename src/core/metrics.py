"""Prometheus metrics registry for Aegis API & workflows."""

from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS_TOTAL = Counter(
    "aegis_http_requests_total",
    "Total HTTP requests handled by Aegis API",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "aegis_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
)

INCIDENTS_CREATED_TOTAL = Counter(
    "aegis_incidents_created_total",
    "Total incidents created",
    ["severity", "source"],
)

APPROVALS_TOTAL = Counter(
    "aegis_approvals_total",
    "Total approval state transitions",
    ["status"],
)

WORKFLOW_RUNS_TOTAL = Counter(
    "aegis_workflow_runs_total",
    "Total end-to-end multi-agent workflow executions",
    ["status", "dry_run"],
)

ACTIONS_DISPATCHED_TOTAL = Counter(
    "aegis_actions_dispatched_total",
    "Total remediation actions dispatched",
    ["action_type", "dry_run", "success"],
)
