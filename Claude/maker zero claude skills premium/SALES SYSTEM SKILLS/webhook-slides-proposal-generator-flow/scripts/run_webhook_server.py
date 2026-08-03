"""run_webhook_server.py — tiny HTTP server that accepts Monday.com webhook POSTs.

Monday.com sends a JSON body like:
  { "event": { "pulseId": 1234567890, ... } }

This server handles one item per request, just like the original Make flow.

Usage:
  python3 scripts/run_webhook_server.py --port 8080

Then configure Monday.com to POST to http://your-host:8080/webhook.

Handles the Monday challenge verification request automatically.
"""
import argparse, json, sys, os
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(__file__))
from proposal_core import run_for_pulse
from io_store import write_rows

_OUTPUT_PATH = "data/output.csv"
_results_log = []


class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            self._respond(400, {"error": "invalid JSON"})
            return

        # Monday challenge handshake
        if "challenge" in payload:
            self._respond(200, {"challenge": payload["challenge"]})
            return

        event = payload.get("event", {})
        pulse_id = event.get("pulseId") or event.get("pulse_id")
        if not pulse_id:
            self._respond(400, {"error": "no pulseId in event"})
            return

        try:
            result = run_for_pulse(int(pulse_id))
            _results_log.append(result)
            write_rows(_results_log, _OUTPUT_PATH)
            self._respond(200, result)
        except Exception as e:
            self._respond(500, {"error": str(e)})

    def _respond(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        print(f"[webhook] {self.address_string()} - {fmt % args}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    print(f"Webhook server listening on :{args.port} — POST to /webhook")
    HTTPServer(("0.0.0.0", args.port), WebhookHandler).serve_forever()


if __name__ == "__main__":
    main()
