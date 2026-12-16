"""clickup_client.py — thin wrapper around ClickUp v2 REST API."""
import os
import requests

CLICKUP_API_BASE = "https://api.clickup.com/api/v2"


def _headers():
    api_key = os.environ.get("CLICKUP_API_KEY")
    if not api_key:
        raise EnvironmentError("CLICKUP_API_KEY env var is not set.")
    return {"Authorization": api_key, "Content-Type": "application/json"}


def get_task(task_id: str) -> dict:
    """Fetch a single ClickUp task by ID. Returns the task dict."""
    url = f"{CLICKUP_API_BASE}/task/{task_id}"
    resp = requests.get(url, headers=_headers(), timeout=15)
    resp.raise_for_status()
    return resp.json()


def extract_custom_field(task: dict, field_name: str):
    """Pull a custom field value by name from a task dict."""
    for field in task.get("custom_fields", []):
        if field.get("name") == field_name:
            return field.get("value")
    return None


def get_lead_email(task: dict) -> str:
    """Return the value of the 'Lead Email' custom field."""
    email = extract_custom_field(task, "Lead Email")
    if not email:
        raise ValueError(f"Task {task.get('id')} has no 'Lead Email' custom field.")
    return email


def get_source_platform_label(task: dict) -> str:
    """Map the 'Source Platform' custom field integer to a label.

    Original Make mapping:
      1 -> Instagram
      2 -> Facebook
    Any other value is returned as-is (string cast).
    """
    raw = extract_custom_field(task, "Source Platform")
    mapping = {"1": "Instagram", "2": "Facebook", 1: "Instagram", 2: "Facebook"}
    return mapping.get(raw, str(raw) if raw is not None else "unknown")


def get_first_name(task: dict) -> str:
    """Extract first name: split task name on space, take index 1 (word 2).

    The original Make formula: get(split(task.name, ' '), 1)
    This is 0-indexed in Make, so index 1 = the second word.
    E.g. "John Smith" -> "Smith" (Make's behavior — index 1).
    If the task name has only one word, falls back to the full name.
    """
    parts = task.get("name", "").split(" ")
    if len(parts) > 1:
        return parts[1]
    return parts[0] if parts else "there"
