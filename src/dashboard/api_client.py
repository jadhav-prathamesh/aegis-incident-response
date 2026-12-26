"""HTTP client allowing the Streamlit dashboard to talk to the FastAPI backend."""

from __future__ import annotations

from typing import Any

import httpx


class AegisAPIClient:
    """Thin typed client wrapping Aegis REST endpoints."""

    def __init__(self, base_url: str, api_key: str = "", timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key.strip()
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            return {}
        return {"X-API-Key": self.api_key}

    def health(self) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(f"{self.base_url}/health")
            resp.raise_for_status()
            return resp.json()

    def list_incidents(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(f"{self.base_url}/api/v1/incidents", headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def create_incident(self, payload: dict[str, Any]) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/v1/incidents",
                json=payload,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def run_workflow(self, incident_id: str, dry_run: bool = True) -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/v1/incidents/{incident_id}/run-workflow",
                json={"dry_run": dry_run},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def list_audit(self, incident_id: str) -> list[dict[str, Any]]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(
                f"{self.base_url}/api/v1/incidents/{incident_id}/audit",
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.get(f"{self.base_url}/api/v1/approvals/pending", headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    def approve(self, approval_id: str, approver: str = "dashboard-user") -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/v1/approvals/{approval_id}/approve",
                json={"approver": approver, "notes": "Approved via dashboard"},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    def reject(self, approval_id: str, rejector: str = "dashboard-user") -> dict[str, Any]:
        with httpx.Client(timeout=self.timeout) as client:
            resp = client.post(
                f"{self.base_url}/api/v1/approvals/{approval_id}/reject",
                json={"rejector": rejector, "reason": "Rejected via dashboard"},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()
