"""
new_lead.py — Flow 1: New Lead in ClickUp

For each unprocessed row in input.csv:
  1. Create a ClickUp task with client custom fields
  2. Send 3 emails: booking confirmation, invoice, prep tips
  3. Write results to output.csv

Usage:
    python3 scripts/new_lead.py --input data/input.csv [--output data/output.csv]

Env vars required:
    CLICKUP_API_KEY, CLICKUP_LIST_ID, CLICKUP_ASSIGNEE_ID
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
"""

import argparse
import os
import sys
import time
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

import requests

sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

CLICKUP_API = "https://api.clickup.com/api/v2"

# Package name -> ClickUp custom field option label (adapt to your workspace)
PACKAGE_OPTIONS = {
    "newborn":   "newborn",
    "pregnancy": "pregnancy",
    "family":    "family",
}

# Module-level cache so we only call GET /list/{id}/field once per run
_field_uuid_cache: dict = {}


def get_env(key):
    val = os.environ.get(key)
    if not val:
        raise EnvironmentError(f"Missing required env var: {key}")
    return val


def parse_date(date_str):
    """Parse MM/DD/YYYY to Unix ms timestamp for ClickUp."""
    dt = datetime.strptime(date_str.strip(), "%m/%d/%Y")
    return int(dt.timestamp() * 1000)


def get_custom_field_uuids(list_id: str, headers: dict) -> dict:
    """Fetch custom field UUID map {field_name_lower: uuid} for the given list.

    Doc: https://developer.clickup.com/reference/getaccessiblecustomfields
    GET /api/v2/list/{list_id}/field  -> {"fields": [{"id": "<UUID>", "name": "...", ...}]}
    ClickUp requires {"id": "<UUID>", "value": ...} in custom_fields on task create;
    using "name" instead silently discards values.
    """
    if list_id in _field_uuid_cache:
        return _field_uuid_cache[list_id]

    resp = requests.get(
        f"{CLICKUP_API}/list/{list_id}/field",
        headers=headers,
        timeout=30,
    )
    resp.raise_for_status()
    fields = resp.json().get("fields", [])
    mapping = {f["name"].lower(): f["id"] for f in fields if "id" in f and "name" in f}
    _field_uuid_cache[list_id] = mapping
    return mapping


def create_clickup_task(row):
    api_key = get_env("CLICKUP_API_KEY")
    list_id = os.environ.get("CLICKUP_LIST_ID", "901701902540")
    assignee_id = os.environ.get("CLICKUP_ASSIGNEE_ID", "")

    headers = {
        "Authorization": api_key,
        "Content-Type": "application/json",
    }

    # Fetch field UUIDs — ClickUp requires {"id": "<UUID>", "value": ...}.
    # Using {"name": ..., "value": ...} causes values to be silently dropped.
    # Ref: https://developer.clickup.com/reference/createtask
    field_uuids = get_custom_field_uuids(list_id, headers)

    # Map human-readable field name -> value, then resolve to UUID keys.
    desired_fields = {
        "firstname":    row["first_name"],
        "lastname":     row["last_name"],
        "email":        row["email"],
        "phone":        row["phone"],
        "amount paid":  row["amount"],
        "package":      PACKAGE_OPTIONS.get(row["package"].lower(), row["package"]),
    }

    custom_fields = []
    for name_lower, value in desired_fields.items():
        uuid = field_uuids.get(name_lower)
        if uuid:
            custom_fields.append({"id": uuid, "value": value})
        else:
            print(f"  WARNING: custom field '{name_lower}' not found in list — skipping")

    payload = {
        "name": f"{row['first_name']} {row['last_name']}",
        "due_date": parse_date(row["shoot_date"]),
        "due_date_time": False,
        "custom_fields": custom_fields,
    }
    if assignee_id:
        payload["assignees"] = [int(assignee_id)]

    resp = requests.post(
        f"{CLICKUP_API}/list/{list_id}/task",
        headers=headers,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def send_email(to_addr, subject, html_body):
    host = get_env("SMTP_HOST")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = get_env("SMTP_USER")
    password = get_env("SMTP_PASS")
    from_addr = get_env("SMTP_FROM")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(host, port) as server:
        server.ehlo()
        server.starttls()
        server.login(user, password)
        server.sendmail(from_addr, [to_addr], msg.as_string())


def format_date_human(date_str):
    """MM/DD/YYYY -> 'December 9 2024'"""
    dt = datetime.strptime(date_str.strip(), "%m/%d/%Y")
    return dt.strftime("%B %-d %Y")


def send_onboarding_emails(row):
    first = row["first_name"]
    email = row["email"]
    package = row["package"]
    shoot_date = format_date_human(row["shoot_date"])
    amount = row["amount"]

    # Email 1: Booking confirmation
    send_email(
        email,
        f"{first}, your reservation is confirmed",
        f"""Hi {first},<br><br>
We're writing you to let you know that your reservation for {package} photography on the date of {shoot_date} has been confirmed.<br><br>
Thank you for ordering & looking forward to meeting you!<br><br>
Cheers,<br>
Wojtek""",
    )
    time.sleep(2)

    # Email 2: Invoice
    send_email(
        email,
        f"{first}, your bill for {package} photography",
        f"""Hi {first},<br><br>
Your total for {package} photography on {shoot_date} is ${amount}.<br><br>
Cheers,<br>
Wojtek""",
    )
    time.sleep(2)

    # Email 3: Prep tips
    send_email(
        email,
        f"{first}, don't forget these!",
        f"""Hi {first},<br><br>
We can't wait to have you for your photography session! Before you come, make sure to bring the following:<br>
1. A warm change of clothes<br>
2. A smile!<br><br>
Looking forward to seeing you.<br><br>
Cheers,<br>
Wojtek""",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",  default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    rows = read_rows(args.input)
    results = []

    for row in rows:
        if row.get("processed") == "yes":
            results.append({**row, "task_id": row.get("task_id", ""), "status": "skipped"})
            continue

        print(f"Processing {row['first_name']} {row['last_name']} ({row['email']})...")

        try:
            task = create_clickup_task(row)
            task_id = task.get("id", "")
            print(f"  ClickUp task created: {task_id}")

            send_onboarding_emails(row)
            print(f"  3 emails sent to {row['email']}")

            results.append({**row, "task_id": task_id, "processed": "yes", "status": "ok"})
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({**row, "task_id": "", "processed": "no", "status": f"error: {e}"})

    write_rows(results, args.output)
    print(f"\nDone. Results written to {args.output}")


if __name__ == "__main__":
    main()
