#!/usr/bin/env python3
"""
book_event.py — Workflow 2: "YouTube Tool: Book Calendar Events"

VAPI calls this webhook with a datetime. We create a 30-min "Consultation" event
on the calendar and return a success message back to VAPI.

Usage:
    python3 book_event.py --datetime "2026-07-10T14:00:00"
    # or run as an HTTP server (see serve.py)

Env vars required:
    GOOGLE_CALENDAR_CREDENTIALS   path to a service-account JSON
    CALENDAR_ID                    defaults to nick@leftclick.ai
"""

import argparse, json, os, sys
from datetime import datetime, timedelta, timezone


def create_event(start_dt_str: str) -> dict:
    """Create a 30-min Consultation event starting at start_dt_str."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        print("google-api-python-client not installed. pip install google-api-python-client google-auth", file=sys.stderr)
        sys.exit(1)

    creds_path = os.environ.get("GOOGLE_CALENDAR_CREDENTIALS")
    if not creds_path:
        raise EnvironmentError("GOOGLE_CALENDAR_CREDENTIALS not set")

    calendar_id = os.environ.get("CALENDAR_ID", "nick@leftclick.ai")

    scopes = ["https://www.googleapis.com/auth/calendar.events"]
    creds = service_account.Credentials.from_service_account_file(creds_path, scopes=scopes)
    service = build("calendar", "v3", credentials=creds, cache_discovery=False)

    # Parse the incoming datetime (may or may not have timezone)
    try:
        start_dt = datetime.fromisoformat(start_dt_str)
    except ValueError:
        # fallback: try common VAPI format
        start_dt = datetime.strptime(start_dt_str, "%Y-%m-%dT%H:%M:%S")

    end_dt = start_dt + timedelta(minutes=30)

    event_body = {
        "summary": "Consultation",
        "start": {"dateTime": start_dt.isoformat(), "timeZone": "UTC"},
        "end": {"dateTime": end_dt.isoformat(), "timeZone": "UTC"},
        "visibility": "default",
        "transparency": "opaque",
        "guestsCanModify": False,
        "guestsCanInviteOthers": True,
        "guestsCanSeeOtherGuests": True,
    }

    created = service.events().insert(calendarId=calendar_id, body=event_body).execute()
    return created


def build_vapi_response(tool_call_id: str, message: str = "Booked successfully.") -> dict:
    return {
        "results": [
            {
                "toolCallId": tool_call_id,
                "result": message,
            }
        ]
    }


def main():
    parser = argparse.ArgumentParser(description="Book a 30-min consultation on Google Calendar")
    parser.add_argument("--datetime", required=True, help="Start datetime ISO-8601, e.g. 2026-07-10T14:00:00")
    parser.add_argument("--tool-call-id", default="local-test", help="VAPI toolCallId (for local testing)")
    args = parser.parse_args()

    print(f"Creating event at {args.datetime}...", file=sys.stderr)
    event = create_event(args.datetime)
    print(f"Event created: {event.get('htmlLink')}", file=sys.stderr)

    response = build_vapi_response(args.tool_call_id)
    print(json.dumps(response, indent=2))


if __name__ == "__main__":
    main()
