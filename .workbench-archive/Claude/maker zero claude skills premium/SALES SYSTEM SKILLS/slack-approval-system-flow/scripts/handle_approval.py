#!/usr/bin/env python3
"""
handle_approval.py — Flow 2: Receive Slack interactive-component payloads
(button clicks), respond to Slack's challenge, update ClickUp task status,
and post a confirmation message back to Slack.

This script is the handler you register as your Slack interactivity Request URL.
Run it as a small Flask server or invoke it from your existing webhook endpoint.

Env vars required:
  SLACK_BOT_TOKEN        — xoxb-... token with chat:write scope
  SLACK_SIGNING_SECRET   — from your Slack app settings (used to verify requests)
  CLICKUP_API_KEY        — ClickUp personal API token
  CLICKUP_STATUS_APPROVE — ClickUp status name for approved leads (e.g. "qualified")
  CLICKUP_STATUS_DENY    — ClickUp status name for denied leads  (e.g. "unqualified")
  SLACK_CHANNEL_ID       — channel to post confirmation messages
  CLICKUP_BASE_URL       — optional override, defaults to https://api.clickup.com/api/v2

Usage (development server):
  pip install flask requests
  python3 scripts/handle_approval.py --port 5000

Then expose via ngrok: ngrok http 5000
Set Request URL in Slack app -> Interactivity & Shortcuts to: https://<ngrok>/slack/actions
"""

import os, sys, json, hmac, hashlib, time, argparse, requests
from urllib.parse import parse_qs

CLICKUP_BASE = os.environ.get("CLICKUP_BASE_URL", "https://api.clickup.com/api/v2")
SLACK_API    = "https://slack.com/api/chat.postMessage"

# ---------------------------------------------------------------------------
# Slack request verification
# ---------------------------------------------------------------------------

def verify_slack_signature(body: bytes, timestamp: str, signature: str) -> bool:
    secret = os.environ.get("SLACK_SIGNING_SECRET", "")
    if not secret:
        return True  # skip verification in dev if not set
    if abs(time.time() - int(timestamp)) > 300:
        return False
    base = f"v0:{timestamp}:{body.decode()}"
    computed = "v0=" + hmac.new(secret.encode(), base.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(computed, signature)

# ---------------------------------------------------------------------------
# ClickUp helpers
# ---------------------------------------------------------------------------

def update_clickup_status(task_id: str, status: str):
    headers = {
        "Authorization": os.environ["CLICKUP_API_KEY"],
        "Content-Type": "application/json"
    }
    payload = {"status": status}
    r = requests.put(f"{CLICKUP_BASE}/task/{task_id}", headers=headers, json=payload, timeout=15)
    r.raise_for_status()
    return r.json()

# ---------------------------------------------------------------------------
# Slack helpers
# ---------------------------------------------------------------------------

def post_confirmation(channel: str, task_id: str, action: str):
    label = "approved" if action == "qualified" else "denied"
    text  = f"Lead `{task_id}` has been *{label}* and updated in ClickUp."
    headers = {
        "Authorization": f"Bearer {os.environ['SLACK_BOT_TOKEN']}",
        "Content-Type": "application/json"
    }
    r = requests.post(SLACK_API, headers=headers,
                      json={"channel": channel, "mrkdwn": True, "text": text}, timeout=15)
    r.raise_for_status()
    return r.json()

# ---------------------------------------------------------------------------
# Flask server
# ---------------------------------------------------------------------------

def make_app():
    from flask import Flask, request, jsonify
    app = Flask(__name__)

    @app.route("/slack/actions", methods=["POST"])
    def slack_actions():
        # Slack sends a URL-encoded payload field
        raw_body  = request.get_data()
        timestamp = request.headers.get("X-Slack-Request-Timestamp", "0")
        signature = request.headers.get("X-Slack-Signature", "")

        if not verify_slack_signature(raw_body, timestamp, signature):
            return jsonify({"error": "invalid signature"}), 401

        # Respond to Slack immediately (within 3s) then process
        parsed  = parse_qs(raw_body.decode())
        payload = json.loads(parsed.get("payload", ["{}"])[0])

        # Handle URL-verification challenge (one-time setup)
        if payload.get("type") == "url_verification":
            return jsonify({"challenge": payload.get("challenge")})

        actions = payload.get("actions", [])
        channel = os.environ.get("SLACK_CHANNEL_ID", "")

        for action in actions:
            action_id = action.get("action_id", "")
            value     = action.get("value", "")   # "qualified" or "unqualified"

            # Extract task_id from action_id convention: approve_{task_id} / deny_{task_id}
            parts   = action_id.split("_", 1)
            task_id = parts[1] if len(parts) == 2 else ""

            if task_id:
                status_map = {
                    "qualified":   os.environ.get("CLICKUP_STATUS_APPROVE", "qualified"),
                    "unqualified": os.environ.get("CLICKUP_STATUS_DENY",    "unqualified")
                }
                clickup_status = status_map.get(value, value)
                try:
                    update_clickup_status(task_id, clickup_status)
                    post_confirmation(channel, task_id, value)
                    print(f"[{task_id}] updated to {clickup_status}, confirmation sent")
                except Exception as e:
                    print(f"[{task_id}] ERROR: {e}")

        return jsonify({"ok": True})

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5000)
    args = parser.parse_args()

    app = make_app()
    print(f"Starting Slack action handler on :{args.port}")
    print("Set Slack interactivity Request URL to: http://localhost:{}/slack/actions".format(args.port))
    app.run(port=args.port, debug=False)

if __name__ == "__main__":
    main()
