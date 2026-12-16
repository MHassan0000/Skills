"""
server.py — Lightweight webhook receiver for live calendar booking events.

Accepts POST requests with Make-style booking payload:
  { "payload": { "responses": { "email": { "value": "lead@example.com" } } } }

Also accepts a flat payload with just { "email": "lead@example.com" } for simplicity.

Usage:
  python3 scripts/server.py --port 8080

Env vars: same as run.py (CLICKUP_API_KEY, etc.)
"""

import os
import sys
import json
import argparse
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run import fetch_tasks, process_booking, LIST_ID, API_KEY
from io_store import read_rows, write_rows

OUTPUT_LOG = "data/output.csv"


def extract_email(payload: dict) -> str:
    """Extract email from Make-style or flat payload."""
    # Make webhook format: payload.responses.email.value
    try:
        return payload["payload"]["responses"]["email"]["value"]
    except (KeyError, TypeError):
        pass
    # Flat format
    return payload.get("email", "")


class BookingHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length)
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": "invalid JSON"}')
            return

        email = extract_email(data)
        if not email:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error": "no email found in payload"}')
            return

        print(f"[{datetime.now(timezone.utc).isoformat()}] Booking received: {email}")

        try:
            tasks = fetch_tasks(LIST_ID)
            result = process_booking(email, tasks)
            if isinstance(result, list):
                results = result
            else:
                results = [result]

            # Append to log
            existing = read_rows(OUTPUT_LOG)
            write_rows(existing + results, OUTPUT_LOG)

            response = json.dumps(results[0] if len(results) == 1 else results).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(response)
        except Exception as e:
            print(f"ERROR: {e}")
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def log_message(self, format, *args):
        # suppress default access log noise; we log manually above
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()

    if not API_KEY:
        print("ERROR: CLICKUP_API_KEY env var not set.")
        sys.exit(1)

    os.makedirs("data", exist_ok=True)
    print(f"Webhook server listening on {args.host}:{args.port}")
    print("POST booking payloads to / to process them.")
    httpd = HTTPServer((args.host, args.port), BookingHandler)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")


if __name__ == "__main__":
    main()
