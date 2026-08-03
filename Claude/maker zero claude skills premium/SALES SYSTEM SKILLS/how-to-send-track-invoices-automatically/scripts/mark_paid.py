"""
mark_paid.py — Scenario B
Reads a CSV of processed invoices (with client_email), looks up the matching
ClickUp task by email custom field, updates task status to Paid.

Usage:
    python3 scripts/mark_paid.py --input data/output.csv
    python3 scripts/mark_paid.py --input data/output.csv --dry-run
"""
import argparse, os, sys, requests
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows

CLICKUP_BASE = "https://api.clickup.com/api/v2"

def clickup_headers():
    key = os.environ.get("CLICKUP_API_KEY")
    if not key:
        raise EnvironmentError("CLICKUP_API_KEY not set")
    return {"Authorization": key, "Content-Type": "application/json"}

def find_task_by_email(email):
    """Node 2 equivalent: search ClickUp list for task where Email field == email."""
    list_id = os.environ["CLICKUP_LIST_ID"]
    email_field_id = os.environ["CLICKUP_EMAIL_FIELD_ID"]
    params = {
        "custom_fields": f'[{{"field_id":"{email_field_id}","operator":"=","value":"{email}"}}]',
        "limit": 1,
    }
    r = requests.get(f"{CLICKUP_BASE}/list/{list_id}/task", headers=clickup_headers(), params=params)
    r.raise_for_status()
    tasks = r.json().get("tasks", [])
    return tasks[0] if tasks else None

def update_task_paid(task_id):
    """Node 5 equivalent: set status custom field to Paid option."""
    status_field_id = os.environ["CLICKUP_STATUS_FIELD_ID"]
    paid_option_id = os.environ["CLICKUP_PAID_OPTION_ID"]
    r = requests.post(
        f"{CLICKUP_BASE}/task/{task_id}/field/{status_field_id}",
        headers=clickup_headers(),
        json={"value": paid_option_id},
    )
    r.raise_for_status()
    return r.json()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/output.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print("No rows found in input.")
        return

    for row in rows:
        email = row.get("client_email", "").strip()
        if not email:
            print("Row missing client_email, skipping.")
            continue

        if args.dry_run:
            print(f"[DRY RUN] Would search ClickUp for task with email: {email}")
            print(f"[DRY RUN] Would update matched task status to Paid")
            continue

        task = find_task_by_email(email)
        if not task:
            print(f"No ClickUp task found for {email}, skipping.")
            continue

        update_task_paid(task["id"])
        print(f"Marked task {task['id']} ({task.get('name', '')}) as Paid for {email}")

    print("Done.")

if __name__ == "__main__":
    main()
