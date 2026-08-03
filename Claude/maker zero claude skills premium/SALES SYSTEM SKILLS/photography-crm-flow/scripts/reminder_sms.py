"""
reminder_sms.py — Flow 3: Reminder Texts

Pulls all open tasks from the ClickUp list and sends each client an SMS reminder via Twilio.

Usage:
    python3 scripts/reminder_sms.py

Env vars required:
    CLICKUP_API_KEY, CLICKUP_LIST_ID
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER
"""

import os
import sys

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


def send_sms(to_number, body):
    account_sid = get_env("TWILIO_ACCOUNT_SID")
    auth_token = get_env("TWILIO_AUTH_TOKEN")
    from_number = get_env("TWILIO_FROM_NUMBER")

    resp = requests.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json",
        auth=(account_sid, auth_token),
        data={
            "To":   to_number,
            "From": from_number,
            "Body": body,
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    tasks = get_clickup_tasks()
    print(f"Found {len(tasks)} tasks in ClickUp list.")

    for task in tasks:
        first = extract_custom_field(task, "FirstName")
        phone = extract_custom_field(task, "Phone")

        if not phone:
            print(f"  Skipping task '{task.get('name')}' — no phone field.")
            continue

        body = (
            f"Hi {first}, just a reminder that your photography session is tomorrow. "
            "Let me know if you have any q's. Thanks, Wojtek."
        )

        print(f"  Sending SMS to {phone} ({first})...")
        try:
            result = send_sms(phone, body)
            print(f"    Sent. SID: {result.get('sid')}")
        except Exception as e:
            print(f"    ERROR sending to {phone}: {e}")

    print("Done.")


if __name__ == "__main__":
    main()
