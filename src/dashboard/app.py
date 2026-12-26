"""Dashboard — operational overview for incident management.

Connects to the FastAPI REST API when ``API_URL`` is configured (so separate
Docker Compose containers share live state), and falls back to the shared
local SQLAlchemy database when running standalone.

Run with: streamlit run src/dashboard/app.py
"""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime
from typing import Any

import streamlit as st

st.set_page_config(
    page_title="Aegis Incident Intelligence Dashboard",
    page_icon=":shield:",
    layout="wide",
)

from src.core.config import get_settings  # noqa: E402
from src.core.models import (  # noqa: E402
    Incident,
    IncidentCategory,
    IncidentSeverity,
    IncidentStatus,
)
from src.core.utils import enum_val  # noqa: E402
from src.dashboard.api_client import AegisAPIClient  # noqa: E402


def _severity_color(sev: str) -> str:
    """Map incident severity to a Streamlit colour for the dashboard."""
    return {
        "SEV1": "red",
        "SEV2": "orange",
        "SEV3": "gold",
        "SEV4": "blue",
        "SEV5": "gray",
    }.get(sev, "gray")


def _status_color(sts: str) -> str:
    """Map incident status to a Streamlit colour for the dashboard."""
    return {
        "OPEN": "red",
        "ACKNOWLEDGED": "orange",
        "INVESTIGATING": "orange",
        "IDENTIFIED": "gold",
        "RESOLVING": "blue",
        "RESOLVED": "green",
        "CLOSED": "gray",
    }.get(sts, "gray")


def _get_api_client() -> AegisAPIClient | None:
    settings = get_settings()
    if settings.api_url.strip():
        return AegisAPIClient(settings.api_url, api_key=settings.security.api_key)
    return None


def _incident_to_dict(inc: Any) -> dict[str, Any]:
    if isinstance(inc, dict):
        return inc
    return {
        "id": str(inc.id),
        "title": inc.title,
        "description": inc.description,
        "severity": enum_val(inc.severity),
        "status": enum_val(inc.status),
        "category": enum_val(inc.category),
        "source": inc.source,
        "affected_services": list(inc.affected_services or []),
        "affected_resources": list(inc.affected_resources or []),
        "root_cause": inc.root_cause,
        "resolution": inc.resolution,
        "tags": list(inc.tags or []),
        "created_at": inc.created_at.isoformat(),
    }


def _load_incidents(client: AegisAPIClient | None) -> list[dict[str, Any]]:
    if client is not None:
        return client.list_incidents()
    from src.core.incident_store import list_incidents

    return [_incident_to_dict(i) for i in list_incidents()]


def _load_pending_approvals(client: AegisAPIClient | None) -> list[dict[str, Any]]:
    if client is not None:
        return client.list_pending_approvals()
    from src.core.approval import list_pending_approvals

    return [r.to_dict() for r in list_pending_approvals()]


def _load_audit(client: AegisAPIClient | None, incident_id: str) -> list[dict[str, Any]]:
    if client is not None:
        return client.list_audit(incident_id)
    from src.core.audit import list_audit_events

    return list_audit_events(incident_id=incident_id)


def _fmt_ts(value: str) -> str:
    try:
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return value


# ---------------------------------------------------------------------------
# Sidebar navigation & connection indicator
# ---------------------------------------------------------------------------

api_client = _get_api_client()
st.sidebar.title("Aegis")
if api_client is not None:
    st.sidebar.caption(f"Mode: REST API (`{api_client.base_url}`)")
else:
    st.sidebar.caption("Mode: Local SQLAlchemy DB")

page = st.sidebar.radio(
    "Navigate",
    ["Overview", "Incidents", "Approvals", "Create Incident"],
    index=0,
)

# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------

if page == "Overview":
    st.title("Operational Overview")

    try:
        incidents = _load_incidents(api_client)
        pending_approvals = _load_pending_approvals(api_client)
    except Exception as exc:
        st.error(f"Failed to load data: {exc}")
        incidents, pending_approvals = [], []

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Incidents", len(incidents))
    open_count = sum(
        1 for i in incidents if i["status"] in ("OPEN", "ACKNOWLEDGED", "INVESTIGATING")
    )
    col2.metric("Active", open_count)
    resolved_count = sum(1 for i in incidents if i["status"] in ("RESOLVED", "CLOSED"))
    col3.metric("Resolved", resolved_count)
    col4.metric("Pending Approvals", len(pending_approvals))

    st.divider()

    if incidents:
        c1, c2 = st.columns(2)
        with c1:
            st.subheader("Severity Distribution")
            sev_counts = Counter(i["severity"] for i in incidents)
            for sev in ["SEV1", "SEV2", "SEV3", "SEV4", "SEV5"]:
                cnt = sev_counts.get(sev, 0)
                if cnt:
                    st.markdown(
                        f":{_severity_color(sev)}[**{sev}**] — {cnt} "
                        f"incident{'s' if cnt != 1 else ''}"
                    )
        with c2:
            st.subheader("Status Distribution")
            for status, cnt in Counter(i["status"] for i in incidents).most_common():
                st.markdown(f":{_status_color(status)}[**{status}**] — {cnt}")

        st.divider()
        st.subheader("Recent Incidents")
        for inc in sorted(incidents, key=lambda i: i["created_at"], reverse=True)[:10]:
            st.markdown(
                f":{_severity_color(inc['severity'])}[**{inc['severity']}**] "
                f"**{inc['title']}** — :{_status_color(inc['status'])}[{inc['status']}] "
                f"— _{_fmt_ts(inc['created_at'])}_"
            )
    else:
        st.info("No incidents recorded yet. Create one from the sidebar.")

# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------

elif page == "Incidents":
    st.title("Incidents")
    try:
        incidents = _load_incidents(api_client)
    except Exception as exc:
        st.error(f"Failed to load incidents: {exc}")
        incidents = []

    col1, col2, col3 = st.columns(3)
    with col1:
        severity_filter = st.multiselect("Severity", [s.value for s in IncidentSeverity], default=[])
    with col2:
        status_filter = st.multiselect("Status", [s.value for s in IncidentStatus], default=[])
    with col3:
        category_filter = st.multiselect("Category", [c.value for c in IncidentCategory], default=[])

    filtered = incidents
    if severity_filter:
        filtered = [i for i in filtered if i["severity"] in severity_filter]
    if status_filter:
        filtered = [i for i in filtered if i["status"] in status_filter]
    if category_filter:
        filtered = [i for i in filtered if i["category"] in category_filter]

    st.caption(f"Showing {len(filtered)} of {len(incidents)} incidents")
    if not filtered:
        st.info("No incidents match the current filters.")

    for inc in filtered:
        sev, sts, cat = inc["severity"], inc["status"], inc["category"]
        with st.expander(f":{_severity_color(sev)}[{sev}] **{inc['title']}** — {sts} — {cat}"):
            st.markdown(f"**ID:** `{inc['id']}`")
            st.markdown(f"**Description:** {inc['description']}")
            st.markdown(f"**Source:** {inc['source']} | **Created:** {inc['created_at']}")
            if inc.get("affected_services"):
                st.markdown(f"**Affected Services:** {', '.join(inc['affected_services'])}")
            if inc.get("root_cause"):
                st.markdown(f"**Root Cause:** {inc['root_cause']}")
            if inc.get("resolution"):
                st.markdown(f"**Resolution:** {inc['resolution']}")

            if st.button("Run Workflow (Dry-Run)", key=f"wf_{inc['id']}"):
                try:
                    if api_client is not None:
                        wf = api_client.run_workflow(inc["id"], dry_run=True)
                    else:
                        from src.core.workflow import run_incident_workflow

                        wf = asyncio.run(run_incident_workflow(inc["id"], dry_run=True))
                    st.success(f"{wf['status']}: {wf['summary']}")
                    st.json(wf["steps"])
                except Exception as exc:
                    st.error(f"Workflow failed: {exc}")

            audit_events = _load_audit(api_client, inc["id"])
            if audit_events:
                st.markdown("**Audit Trail:**")
                for evt in audit_events[-5:]:
                    st.caption(f"{evt['created_at']} · `{evt['event_type']}` · actor={evt['actor']}")

# ---------------------------------------------------------------------------
# Approvals
# ---------------------------------------------------------------------------

elif page == "Approvals":
    st.title("Approval Workflow")
    try:
        pending = _load_pending_approvals(api_client)
    except Exception as exc:
        st.error(f"Failed to load approvals: {exc}")
        pending = []

    if not pending:
        st.info("No pending approval requests.")
    else:
        st.metric("Pending Approvals", len(pending))
        for req in pending:
            with st.expander(
                f"**{req['action_type']}** on _{req['target_resource']}_ — {req['status']}",
                expanded=True,
            ):
                st.markdown(f"**ID:** `{req['id']}`")
                st.markdown(f"**Created:** {req['created_at']}")
                c1, c2 = st.columns(2)
                with c1:
                    if st.button("Approve", key=f"approve_{req['id']}"):
                        if api_client is not None:
                            api_client.approve(req["id"])
                        else:
                            from uuid import UUID

                            from src.core.approval import approve_request

                            approve_request(UUID(req["id"]), approver="dashboard-user", notes="Approved via dashboard")
                        st.success("Approved!")
                        st.rerun()
                with c2:
                    if st.button("Reject", key=f"reject_{req['id']}"):
                        if api_client is not None:
                            api_client.reject(req["id"])
                        else:
                            from uuid import UUID

                            from src.core.approval import reject_request

                            reject_request(UUID(req["id"]), reason="Rejected via dashboard", rejector="dashboard-user")
                        st.warning("Rejected!")
                        st.rerun()

# ---------------------------------------------------------------------------
# Create Incident
# ---------------------------------------------------------------------------

elif page == "Create Incident":
    st.title("Create Incident")
    with st.form("create_incident_form"):
        title = st.text_input("Title", placeholder="Brief incident title")
        description = st.text_area("Description", placeholder="Detailed description of the incident")
        col1, col2 = st.columns(2)
        with col1:
            severity = st.selectbox("Severity", [s.value for s in IncidentSeverity], index=2)
            category = st.selectbox("Category", [c.value for c in IncidentCategory], index=10)
        with col2:
            source = st.text_input("Source", value="dashboard")
            affected_services = st.text_input(
                "Affected Services",
                placeholder="comma-separated, e.g. api-gateway, postgres-primary",
            )
        submitted = st.form_submit_button("Create Incident")
        if submitted:
            if not title or not description:
                st.error("Title and description are required.")
            else:
                services = [s.strip() for s in affected_services.split(",") if s.strip()]
                try:
                    if api_client is not None:
                        saved = api_client.create_incident(
                            {
                                "title": title,
                                "description": description,
                                "severity": severity,
                                "category": category,
                                "source": source,
                                "affected_services": services,
                            }
                        )
                        st.success(f"Incident created via API: **{saved['title']}** (ID: `{saved['id']}`)")
                    else:
                        from src.core.incident_store import save_incident
                        from src.core.similar_incidents import index_incident

                        inc = Incident(
                            title=title,
                            description=description,
                            severity=IncidentSeverity(severity),
                            status=IncidentStatus.OPEN,
                            category=IncidentCategory(category),
                            source=source,
                            affected_services=services,
                        )
                        saved_obj = save_incident(inc)
                        try:
                            asyncio.run(index_incident(saved_obj))
                        except Exception:
                            st.warning("Incident saved but similarity indexing failed.")
                        st.success(f"Incident created: **{saved_obj.title}** (ID: `{saved_obj.id}`)")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Failed to create incident: {exc}")
