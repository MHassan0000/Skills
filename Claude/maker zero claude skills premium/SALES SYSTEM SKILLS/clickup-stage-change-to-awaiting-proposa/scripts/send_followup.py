#!/usr/bin/env python3
"""send_followup.py — main entry point.

Modes:
  --mode csv      Read rows from input CSV, send email for each, write results to output CSV.
  --mode webhook  Read a single webhook payload JSON, fetch task from ClickUp, send email.

Usage:
  python3 scripts/send_followup.py --mode csv --input data/input.csv
  python3 scripts/send_followup.py --mode webhook --payload payload.json
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

# Allow running from project root or scripts/ directory
sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv  # pip install python-dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

import io_store
import clickup_client
import email_sender


def process_task_id(task_id: str) -> dict:
    """Full pipeline: fetch task -> extract fields -> send email -> return log row."""
    task = clickup_client.get_task(task_id)
    lead_email = clickup_client.get_lead_email(task)
    first_name = clickup_client.get_first_name(task)
    source_platform = clickup_client.get_source_platform_label(task)

    result = email_sender.send_email(lead_email, first_name, source_platform)

    return {
        "task_id": task_id,
        "lead_email": lead_email,
        "first_name": first_name,
        "source_platform": source_platform,
        "status": result["status"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def mode_csv(input_path: str, output_path: str = "data/output.csv"):
    rows = io_store.read_rows(input_path)
    if not rows:
        print(f"No rows found in {input_path}. Nothing to do.")
        return

    results = []
    for row in rows:
        task_id = row.get("task_id", "").strip()
        if not task_id:
            print(f"Skipping row with no task_id: {row}")
            continue
        print(f"Processing task {task_id} ...")
        try:
            log = process_task_id(task_id)
            print(f"  -> sent to {log['lead_email']}")
        except Exception as exc:
            log = {
                "task_id": task_id,
                "lead_email": row.get("lead_email", ""),
                "first_name": row.get("lead_first_name", ""),
                "source_platform": row.get("source_platform", ""),
                "status": f"error: {exc}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            print(f"  -> ERROR: {exc}")
        results.append(log)

    io_store.write_rows(results, output_path)
    print(f"\nDone. {len(results)} rows written to {output_path}")


def mode_webhook(payload_path: str, output_path: str = "data/output.csv"):
    with open(payload_path, encoding="utf-8") as f:
        payload = json.load(f)

    task_id = payload.get("id") or payload.get("payload", {}).get("id")
    if not task_id:
        raise ValueError("Could not find task 'id' in payload JSON.")

    print(f"Processing task {task_id} from webhook payload ...")
    log = process_task_id(task_id)
    print(f"  -> sent to {log['lead_email']}")

    # Append to existing output CSV
    existing = io_store.read_rows(output_path)
    existing.append(log)
    io_store.write_rows(existing, output_path)
    print(f"Logged to {output_path}")


def main():
    parser = argparse.ArgumentParser(description="ClickUp Awaiting Proposal followup emailer")
    parser.add_argument("--mode", choices=["csv", "webhook"], required=True)
    parser.add_argument("--input", default="data/input.csv", help="CSV input path (csv mode)")
    parser.add_argument("--payload", default="payload.json", help="Webhook payload JSON (webhook mode)")
    parser.add_argument("--output", default="data/output.csv", help="Output/log CSV path")
    args = parser.parse_args()

    if args.mode == "csv":
        mode_csv(args.input, args.output)
    elif args.mode == "webhook":
        mode_webhook(args.payload, args.output)


if __name__ == "__main__":
    main()
