"""
clickup_client.py

Duplicate and rename a ClickUp dashboard using the hidden internal API.
These endpoints are not in ClickUp's public docs — they mirror what the
web app itself calls. Auth is a bare API token in the Authorization header
with a spoofed browser User-Agent (required for the internal endpoints).
"""

import os
import json
import requests

_BROWSER_HEADERS = {
    "Sec-Ch-Ua": '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
    "User-Agent": (
        "Mozilla/5.0 (Linux; Android 6.0; Nexus 5 Build/MRA58N) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Mobile Safari/537.36"
    ),
    "Content-Type": "application/json",
}


def _auth_headers():
    api_key = os.environ.get("CLICKUP_API_KEY")
    if not api_key:
        raise EnvironmentError("CLICKUP_API_KEY is not set")
    return {**_BROWSER_HEADERS, "Authorization": api_key}


def duplicate_dashboard(template_dashboard_id: str, team_id: str, new_name: str) -> dict:
    """
    POST /dashboard/{template_id}/copy
    Duplicates the template dashboard. Returns the new dashboard object
    with at minimum {"dashboard": {"id": "...", "name": "..."}}.

    Note: the URL uses the prod-us-west-2-3 regional endpoint that the
    web app routes to. If ClickUp migrates you to a different region,
    update the base URL accordingly (check Network tab in Chrome DevTools).
    """
    url = f"https://prod-us-west-2-3.clickup.com/dashboard/{template_dashboard_id}/copy"

    payload = {
        "name": new_name,
        "team_id": team_id,
        "private": True,
    }

    resp = requests.post(url, headers=_auth_headers(), json=payload, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data


def rename_dashboard(dashboard_id: str, new_name: str) -> dict:
    """
    PUT /dashboard/{dashboard_id}
    Renames an existing dashboard.
    """
    url = f"https://prod-us-west-2-3.clickup.com/dashboard/{dashboard_id}"
    payload = {"name": new_name}

    resp = requests.put(url, headers=_auth_headers(), json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def onboard_client_dashboard(client_name: str) -> dict:
    """
    Full flow: duplicate template → rename → return dashboard info.
    Returns: {"id": str, "url": str}
    """
    template_id = os.environ.get("CLICKUP_TEMPLATE_DASHBOARD_ID")
    team_id = os.environ.get("CLICKUP_TEAM_ID")
    if not template_id or not team_id:
        raise EnvironmentError(
            "CLICKUP_TEMPLATE_DASHBOARD_ID and CLICKUP_TEAM_ID must be set"
        )

    dashboard_name = f"{client_name} Dashboard"

    # Step 1: duplicate
    result = duplicate_dashboard(template_id, team_id, dashboard_name)
    new_id = result.get("dashboard", {}).get("id") or result.get("id")
    if not new_id:
        raise ValueError(f"Unexpected response from ClickUp copy endpoint: {result}")

    # Step 2: rename (ensures name is exactly right regardless of copy behavior)
    rename_dashboard(new_id, dashboard_name)

    workspace_url = f"https://app.clickup.com/{team_id}/dashboards/{new_id}"
    return {"id": new_id, "url": workspace_url, "name": dashboard_name}
