#!/usr/bin/env python3
"""webhook_server.py — optional Flask listener for live ClickUp POSTs.

Run:
  python3 scripts/webhook_server.py --port 5000

ClickUp automation → POST https://your-host:5000/webhook
Body: { "id": "<task_id>" }  (or the full ClickUp webhook payload)
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))

from flask import Flask, request, jsonify
import io_store
import clickup_client
import email_sender

app = Flask(__name__)
OUTPUT_PATH = os.environ.get("SKILL_OUTPUT", "data/output.csv")


@app.route("/webhook", methods=["POST"])
def handle_webhook():
    payload = request.get_json(force=True, silent=True) or {}
    task_id = payload.get("id") or (payload.get("payload") or {}).get("id")

    if not task_id:
        return jsonify({"error": "No task id in payload"}), 400

    try:
        task = clickup_client.get_task(task_id)
        lead_email = clickup_client.get_lead_email(task)
        first_name = clickup_client.get_first_name(task)
        source_platform = clickup_client.get_source_platform_label(task)
        result = email_sender.send_email(lead_email, first_name, source_platform)

        log = {
            "task_id": task_id,
            "lead_email": lead_email,
            "first_name": first_name,
            "source_platform": source_platform,
            "status": result["status"],
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        existing = io_store.read_rows(OUTPUT_PATH)
        existing.append(log)
        io_store.write_rows(existing, OUTPUT_PATH)

        return jsonify({"ok": True, "sent_to": lead_email}), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()
    app.run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()
