"""
stripe_webhook_handler.py — Workflow 2: Listen for Stripe invoice.payment_succeeded events
and update the matching invoice row status to 'Paid'.

Usage:
  python3 scripts/stripe_webhook_handler.py [--input data/input.csv] [--output data/input.csv] [--port 5050]

Environment:
  STRIPE_WEBHOOK_SECRET   From Stripe dashboard -> Webhooks -> your endpoint signing secret

Test locally with Stripe CLI:
  stripe listen --forward-to localhost:5050/webhook
  stripe trigger invoice.payment_succeeded
"""

import argparse
import os
import sys
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

# Global paths (set at startup from args)
INPUT_PATH = "data/input.csv"
OUTPUT_PATH = "data/input.csv"


def verify_stripe_signature(payload: bytes, sig_header: str, secret: str) -> bool:
    """Verify Stripe webhook signature (HMAC-SHA256)."""
    import hmac
    import hashlib

    try:
        elements = dict(part.split("=", 1) for part in sig_header.split(","))
        timestamp = elements.get("t", "")
        signatures = [v for k, v in elements.items() if k == "v1"]
        signed_payload = f"{timestamp}.{payload.decode('utf-8')}"
        expected = hmac.new(secret.encode(), signed_payload.encode(), hashlib.sha256).hexdigest()
        return expected in signatures
    except Exception:
        return False


def handle_payment_succeeded(event: dict) -> str:
    """Find the customer email from event and mark their invoice(s) Paid."""
    obj = event.get("data", {}).get("object", {})
    customer_email = obj.get("customer_email", "")

    # If not on the invoice object directly, pull from customer expand if present
    if not customer_email:
        customer_email = obj.get("customer_details", {}).get("email", "")

    if not customer_email:
        return f"No customer_email found in event {event.get('id', '?')}. Skipping."

    rows = read_rows(INPUT_PATH)
    updated = 0
    for row in rows:
        if row.get("client_email", "").strip().lower() == customer_email.strip().lower():
            if row.get("status", "") != "Paid":
                row["status"] = "Paid"
                updated += 1

    if updated:
        write_rows(rows, OUTPUT_PATH)
        return f"Marked {updated} invoice(s) Paid for {customer_email}."
    else:
        return f"No matching Overdue invoice found for {customer_email}."


class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        content_length = int(self.headers.get("Content-Length", 0))
        payload = self.rfile.read(content_length)
        sig_header = self.headers.get("Stripe-Signature", "")
        secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")

        if secret:
            if not verify_stripe_signature(payload, sig_header, secret):
                print("[WARN] Stripe signature verification failed.")
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Invalid signature")
                return

        try:
            event = json.loads(payload)
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            return

        event_type = event.get("type", "")
        print(f"[EVENT] {event_type}")

        if event_type == "invoice.payment_succeeded":
            msg = handle_payment_succeeded(event)
            print(f"[OK] {msg}")

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"received": true}')

    def log_message(self, format, *args):
        # Suppress default HTTP server logs; we print our own
        pass


def main():
    global INPUT_PATH, OUTPUT_PATH

    parser = argparse.ArgumentParser(description="Stripe webhook handler: mark invoices Paid on payment_succeeded events.")
    parser.add_argument("--input", default="data/input.csv", help="Path to invoice CSV")
    parser.add_argument("--output", default=None, help="Path to write updated CSV (defaults to --input)")
    parser.add_argument("--port", type=int, default=5050, help="Port to listen on (default: 5050)")
    args = parser.parse_args()

    INPUT_PATH = args.input
    OUTPUT_PATH = args.output or args.input

    secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
    if not secret:
        print("[WARN] STRIPE_WEBHOOK_SECRET not set. Signature verification disabled.")

    server = HTTPServer(("0.0.0.0", args.port), WebhookHandler)
    print(f"[OK] Stripe webhook listener running on port {args.port}. POST /webhook to receive events.")
    print(f"     Input: {INPUT_PATH} | Output: {OUTPUT_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
