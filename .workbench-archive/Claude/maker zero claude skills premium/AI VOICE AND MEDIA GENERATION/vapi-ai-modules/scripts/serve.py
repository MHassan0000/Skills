#!/usr/bin/env python3
"""
serve.py — lightweight HTTP server exposing both VAPI tool webhooks locally.

Endpoints:
  POST /get-availability   — Workflow 1: returns natural-language availability
  POST /book-event         — Workflow 2: books a 30-min Consultation event

VAPI sends JSON like:
  {
    "message": {
      "toolCalls": [
        {
          "id": "call_abc123",
          "function": {
            "name": "getCalendarAvailability",
            "arguments": {"date": "2026-07-10"}
          }
        }
      ]
    }
  }

Run:
    python3 serve.py --port 8080
"""

import argparse, json
from http.server import BaseHTTPRequestHandler, HTTPServer

from get_availability import get_busy_blocks, availability_from_busy, build_vapi_response as avail_response
from book_event import create_event, build_vapi_response as book_response


class VAPIHandler(BaseHTTPRequestHandler):
    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        return json.loads(raw)

    def _send_json(self, payload, status=200):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = self._read_json()
        tool_calls = body.get("message", {}).get("toolCalls", [])
        tool_call_id = tool_calls[0]["id"] if tool_calls else "unknown"
        args = tool_calls[0]["function"]["arguments"] if tool_calls else {}

        if self.path == "/get-availability":
            date = args.get("date", "")
            busy = get_busy_blocks(date)
            availability = availability_from_busy(busy, date)
            self._send_json(avail_response(tool_call_id, availability))

        elif self.path == "/book-event":
            dt = args.get("date", "")
            create_event(dt)
            self._send_json(book_response(tool_call_id))

        else:
            self._send_json({"error": "unknown path"}, 404)

    def log_message(self, fmt, *args):
        pass  # suppress default request logging noise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8080)
    a = parser.parse_args()
    print(f"VAPI tool server listening on :{a.port}")
    HTTPServer(("", a.port), VAPIHandler).serve_forever()


if __name__ == "__main__":
    main()
