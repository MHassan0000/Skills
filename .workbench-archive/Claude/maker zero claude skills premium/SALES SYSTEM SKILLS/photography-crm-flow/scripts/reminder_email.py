"""
reminder_email.py — Flow 2: Reminder Email

Pulls all open tasks from the ClickUp list and sends each client a reminder email.

Usage:
    python3 scripts/reminder_email.py

Env vars required:
    CLICKUP_API_KEY, CLICKUP_LIST_ID
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
"""

import os
import sys
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

import requests

sys.path.insert(0, os.path.dirname(__file__))

CLICKUP_API = "https://api.clickup.com/api/v2"


def get_env(key):
    val = os.environ.get(key)
    if not val:
        raise EnvironmentError(f"Missing required env var: {key}")
    return val


def get_clickup_tasks():
    api_key = get_env("CLICKUP_API_KEY")
    list_id = os.environ.get("CLICKUP_LIST_ID", "901701902540")

    headers = {"Authorization": api_key}
    resp = requests.get(
        f"{CLICKUP_API}/list/{list_id}/task",
        headers=headers,
        params={"limit": 100},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json().get("tasks", [])


def extract_custom_field(task, field_name):
    for cf in task.get("custom_fields", []):
        if cf.get("name", "").lower() == field_name.lower():
            return cf.get("value", "")
    return ""


def format_due_date(due_date_ms):
    """ClickUp due_date is Unix ms string."""
    if not due_date_ms:
        return "your upcoming session"
    dt = datetime.fromtimestamp(int(due_date_ms) / 1000)
    return dt.strftime("%B %-d %Y")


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


def main():
    tasks = get_clickup_tasks()
    print(f"Found {len(tasks)} tasks in ClickUp list.")

    for task in tasks:
        first = extract_custom_field(task, "FirstName")
        email = extract_custom_field(task, "Email")
        shoot_date = format_due_date(task.get("due_date"))

        if not email:
            print(f"  Skipping task '{task.get('name')}' — no email field.")
            continue

        print(f"  Sending reminder to {email} ({first}, {shoot_date})...")
        try:
            send_email(
                email,
                f"{first}, your reservation is confirmed",
                f"""Hi {first},<br><br>
We're chiming in to remind you of your photography session on {shoot_date}.<br><br>
Let us know if there are any changes.<br><br>
Cheers,<br>
Wojtek""",
            )
            print(f"    Sent.")
        except Exception as e:
            print(f"    ERROR sending to {email}: {e}")

    print("Done.")


if __name__ == "__main__":
    main()
