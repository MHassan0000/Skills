"""
run.py — New Calendar Booking -> Update CRM Record in ClickUp

Mirrors Make scenario node flow:
  Node 2: GET /list/{list_id}/task              (clickup:getListTasks)
  Node 3: POST /task/{task_id}/field/{field_id} (Set Custom Field Value — correct endpoint)

Usage:
  Single booking:  python3 scripts/run.py --email "lead@example.com"
  Batch CSV:       python3 scripts/run.py --input data/input.csv [--output data/output.csv]

Env vars required:
  CLICKUP_API_KEY
  CLICKUP_LIST_ID                (default: 901701807723)
  CLICKUP_STAGE_FIELD_ID         (default: 91e9a139-8496-4ea4-a587-ec98cca57818)
  CLICKUP_STAGE_MEETING_BOOKED   (default: 4df2006b-918a-4a46-a776-87c444e8dfc3)
"""

import os
import sys
import argparse
import requests
from datetime import datetime, timezone

# Allow running from project root or scripts/ directory
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from io_store import read_rows, write_rows

# ── Config from env ──────────────────────────────────────────────────────────
API_KEY = os.environ.get("CLICKUP_API_KEY", "")
LIST_ID = os.environ.get("CLICKUP_LIST_ID", "901701807723")
STAGE_FIELD_ID = os.environ.get("CLICKUP_STAGE_FIELD_ID", "91e9a139-8496-4ea4-a587-ec98cca57818")
STAGE_MEETING_BOOKED = os.environ.get("CLICKUP_STAGE_MEETING_BOOKED", "4df2006b-918a-4a46-a776-87c444e8dfc3")

CLICKUP_BASE = "https://api.clickup.com/api/v2"
HEADERS = {"Authorization": API_KEY, "Content-Type": "application/json"}


def fetch_tasks(list_id: str, limit: int = 50) -> list[dict]:
    """Node 2: clickup:getListTasks — order_by=updated, limit=50."""
    url = f"{CLICKUP_BASE}/list/{list_id}/task"
    params = {"order_by": "updated", "limit": limit, "custom_fields": "true"}
    resp = requests.get(url, headers=HEADERS, params=params, timeout=30)
    resp.raise_for_status()
    return resp.json().get("tasks", [])


def get_lead_email(task: dict) -> str:
    """Extract the 'Lead Email' custom field value from a task."""
    for cf in task.get("custom_fields", []):
        if cf.get("name", "").lower() == "lead email":
            return (cf.get("value") or "").strip().lower()
    return ""


def update_stage_to_meeting_booked(task_id: str) -> dict:
    """
    Node 3: Set Custom Field Value — set Stage = Meeting Booked.

    ClickUp docs explicitly state that custom fields CANNOT be updated via
    PUT /task/{task_id}. The correct endpoint is:
      POST /api/v2/task/{task_id}/field/{field_id}
    Ref: https://developer.clickup.com/reference/setcustomfieldvalue
    """
    url = f"{CLICKUP_BASE}/task/{task_id}/field/{STAGE_FIELD_ID}"
    payload = {"value": STAGE_MEETING_BOOKED}
    resp = requests.post(url, headers=HEADERS, json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()


def process_booking(booking_email: str, tasks: list[dict]) -> dict:
    """
    Filter equivalent of Make node 3's condition:
      task.custom_fields['Lead Email'] == booking_email (case-insensitive)
    Updates the first matching task and returns a result dict.
    """
    email_lower = booking_email.strip().lower()
    matched_tasks = [t for t in tasks if get_lead_email(t) == email_lower]

    if not matched_tasks:
        return {
            "booking_email": booking_email,
            "matched": False,
            "task_id": "",
            "task_name": "",
            "updated": False,
            "error": "no matching task found",
            "processed_at": datetime.now(timezone.utc).isoformat(),
        }

    # Make processes each matched bundle; we update all matches (usually 1)
    results = []
    for task in matched_tasks:
        task_id = task["id"]
        try:
            update_stage_to_meeting_booked(task_id)
            results.append({
                "booking_email": booking_email,
                "matched": True,
                "task_id": task_id,
                "task_name": task.get("name", ""),
                "updated": True,
                "error": "",
                "processed_at": datetime.now(timezone.utc).isoformat(),
            })
        except requests.HTTPError as e:
            results.append({
                "booking_email": booking_email,
                "matched": True,
                "task_id": task_id,
                "task_name": task.get("name", ""),
                "updated": False,
                "error": str(e),
                "processed_at": datetime.now(timezone.utc).isoformat(),
            })

    return results[0] if len(results) == 1 else results


def main():
    parser = argparse.ArgumentParser(description="Update ClickUp CRM on calendar booking")
    parser.add_argument("--email", help="Single booking email to process")
    parser.add_argument("--input", default="data/input.csv", help="CSV of bookings (column: email)")
    parser.add_argument("--output", default="data/output.csv", help="Where to write results")
    parser.add_argument("--dry-run", action="store_true", help="Fetch and match but don't update ClickUp")
    args = parser.parse_args()

    if not API_KEY:
        print("ERROR: CLICKUP_API_KEY env var not set.")
        sys.exit(1)

    print(f"Fetching tasks from ClickUp list {LIST_ID}...")
    tasks = fetch_tasks(LIST_ID)
    print(f"  Got {len(tasks)} tasks.")

    # Build list of emails to process
    if args.email:
        emails = [{"email": args.email}]
    else:
        emails = read_rows(args.input)
        if not emails:
            print(f"No rows found in {args.input}. Nothing to do.")
            sys.exit(0)

    results = []
    for row in emails:
        email = row.get("email", "").strip()
        if not email:
            continue
        if args.dry_run:
            email_lower = email.lower()
            matched = [t for t in tasks if get_lead_email(t) == email_lower]
            results.append({
                "booking_email": email,
                "matched": bool(matched),
                "task_id": matched[0]["id"] if matched else "",
                "task_name": matched[0].get("name", "") if matched else "",
                "updated": False,
                "error": "dry-run",
                "processed_at": datetime.now(timezone.utc).isoformat(),
            })
        else:
            result = process_booking(email, tasks)
            if isinstance(result, list):
                results.extend(result)
            else:
                results.append(result)
        status = results[-1]
        print(f"  {email} -> matched={status['matched']} updated={status['updated']}"
              + (f" error={status['error']}" if status["error"] else ""))

    write_rows(results, args.output)
    print(f"\nDone. Results written to {args.output}")
    matched_count = sum(1 for r in results if r["matched"])
    updated_count = sum(1 for r in results if r["updated"])
    print(f"  {len(results)} processed | {matched_count} matched | {updated_count} updated")


if __name__ == "__main__":
    main()
