"""
calendar_tools.py — Google Calendar read/write helpers.
Maps to the two n8n googleCalendarTool nodes in the source workflow:
  - "Google Calendar"  (getAll)  → list_events()
  - "Google Calendar1" (create)  → create_event()

Auth: Google service account via GOOGLE_APPLICATION_CREDENTIALS env var.
Calendar: GOOGLE_CALENDAR_ID env var (defaults to the account email).

If you don't have a service account, you can swap in OAuth2 tokens by
replacing _build_service() — the list_events/create_event signatures stay the same.
"""

import os
from datetime import datetime, timezone

CALENDAR_ID = os.environ.get("GOOGLE_CALENDAR_ID", "you@yourdomain.com")
TIMEZONE     = "America/Edmonton"


def _build_service():
    """Build a Google Calendar API service client via service account."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    if not creds_file or not os.path.exists(creds_file):
        raise RuntimeError(
            "GOOGLE_APPLICATION_CREDENTIALS env var must point to a service account JSON file. "
            "See: https://developers.google.com/calendar/api/guides/auth"
        )
    creds = service_account.Credentials.from_service_account_file(
        creds_file,
        scopes=["https://www.googleapis.com/auth/calendar"],
    )
    return build("googleapiclient", "v3", credentials=creds)


def list_events(after_date: str, before_date: str, max_results: int = 10) -> list[dict]:
    """
    Returns events between after_date and before_date (ISO8601 strings).
    Mirrors the n8n googleCalendarTool getAll node with timeMin/timeMax options.
    """
    service = _build_service()
    result = (
        service.events()
        .list(
            calendarId=CALENDAR_ID,
            timeMin=after_date,
            timeMax=before_date,
            maxResults=max_results,
            singleEvents=True,
            orderBy="startTime",
            timeZone=TIMEZONE,
        )
        .execute()
    )
    events = result.get("items", [])
    # return a slim summary so the LLM context doesn't bloat
    return [
        {
            "id":      e.get("id"),
            "summary": e.get("summary", "(no title)"),
            "start":   e.get("start", {}).get("dateTime") or e.get("start", {}).get("date"),
            "end":     e.get("end", {}).get("dateTime") or e.get("end", {}).get("date"),
        }
        for e in events
    ]


def create_event(
    start: str,
    end: str,
    attendees: list[str],
    summary: str,
) -> dict:
    """
    Creates a calendar event and returns the created event dict (includes .id).
    Mirrors the n8n googleCalendarTool create node.

    attendees: list of email strings — the agent passes [user_email, CALENDAR_ID].
    """
    service = _build_service()
    event_body = {
        "summary": summary,
        "start": {"dateTime": start, "timeZone": TIMEZONE},
        "end":   {"dateTime": end,   "timeZone": TIMEZONE},
        "attendees": [{"email": e} for e in attendees],
    }
    created = service.events().insert(calendarId=CALENDAR_ID, body=event_body).execute()
    return created
