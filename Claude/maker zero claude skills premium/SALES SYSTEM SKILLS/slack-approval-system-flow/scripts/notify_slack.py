#!/usr/bin/env python3
"""
notify_slack.py — Flow 1: Read leads from input.csv, fetch ClickUp task details,
post each lead to Slack with Approve/Deny buttons.

Env vars required:
  SLACK_BOT_TOKEN   — xoxb-... token with chat:write scope
  SLACK_CHANNEL_ID  — e.g. C072D9YDQNT
  CLICKUP_API_KEY   — ClickUp personal API token
  CLICKUP_BASE_URL  — optional override, defaults to https://api.clickup.com/api/v2

Usage:
  python3 scripts/notify_slack.py [--input data/input.csv]
"""

import os, sys, json, argparse, requests
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

CLICKUP_BASE = os.environ.get("CLICKUP_BASE_URL", "https://api.clickup.com/api/v2")
SLACK_API    = "https://slack.com/api/chat.postMessage"

def get_clickup_task(task_id: str) -> dict:
    headers = {"Authorization": os.environ["CLICKUP_API_KEY"]}
    r = requests.get(f"{CLICKUP_BASE}/task/{task_id}", headers=headers, timeout=15)
    r.raise_for_status()
    return r.json()

def extract_custom_field(task: dict, field_name: str) -> str:
    for cf in task.get("custom_fields", []):
        if cf.get("name", "").lower() == field_name.lower():
            return cf.get("value") or cf.get("type_config", {}).get("default", "") or ""
    return ""

def build_blocks(task: dict) -> list:
    task_id   = task.get("id", "")
    task_name = task.get("name", "Unknown")
    task_url  = task.get("url", f"https://app.clickup.com/t/{task_id}")
    email     = extract_custom_field(task, "Email")
    phone     = extract_custom_field(task, "Phone")
    answer    = extract_custom_field(task, "Form Answer")

    return [
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"You have a new lead:\n*<{task_url}|{task_name}>*"
            }
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Email:*\n{email}"},
                {"type": "mrkdwn", "text": f"*Phone:*\n{phone}"},
                {"type": "mrkdwn", "text": f"*Form answer:*\n{answer}"}
            ]
        },
        {
            "type": "actions",
            "block_id": f"approval_{task_id}",
            "elements": [
                {
                    "type": "button",
                    "text": {"type": "plain_text", "emoji": True, "text": "Approve"},
                    "style": "primary",
                    "value": "qualified",
                    "action_id": f"approve_{task_id}"
                },
                {
                    "type": "button",
                    "text": {"type": "plain_text", "emoji": True, "text": "Deny"},
                    "style": "danger",
                    "value": "unqualified",
                    "action_id": f"deny_{task_id}"
                }
            ]
        }
    ]

def post_to_slack(blocks: list, channel: str) -> dict:
    headers = {
        "Authorization": f"Bearer {os.environ['SLACK_BOT_TOKEN']}",
        "Content-Type": "application/json"
    }
    payload = {
        "channel": channel,
        "mrkdwn": True,
        "blocks": blocks
    }
    r = requests.post(SLACK_API, headers=headers, json=payload, timeout=15)
    r.raise_for_status()
    return r.json()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    channel = os.environ["SLACK_CHANNEL_ID"]
    rows = read_rows(args.input)
    if not rows:
        print("No rows in input — nothing to do.")
        return

    results = []
    for row in rows:
        task_id = row.get("task_id", "").strip()
        if not task_id:
            print(f"Skipping row with no task_id: {row}")
            continue

        try:
            task   = get_clickup_task(task_id)
            blocks = build_blocks(task)
            resp   = post_to_slack(blocks, channel)
            status = "sent" if resp.get("ok") else f"error: {resp.get('error')}"
            print(f"[{task_id}] {task.get('name')} -> {status}")
            results.append({**row, "slack_status": status, "slack_ts": resp.get("ts", "")})
        except Exception as e:
            print(f"[{task_id}] ERROR: {e}")
            results.append({**row, "slack_status": f"error: {e}", "slack_ts": ""})

    write_rows(results, args.output)
    print(f"Done. Results written to {args.output}")

if __name__ == "__main__":
    main()
