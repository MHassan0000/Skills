"""
run_webhook.py
Webhook listener mode — mirrors the Make.com gateway:CustomWebHook trigger.
Starts an HTTP server that accepts POST /webhook payloads from Instantly (or any tool).

Each payload is expected to have:
    lead_email, firstName, lastName, reply_text, reply_text_snippet

Usage:
    python3 scripts/run_webhook.py
    WEBHOOK_PORT=9000 python3 scripts/run_webhook.py
"""
import sys, os, json
from http.server import HTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))

from classify import classify_reply, extract_domain
from slack_notify import post_warm_lead

PORT = int(os.environ.get("WEBHOOK_PORT", 8000))


class WebhookHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/webhook":
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", 0))
        body   = self.rfile.read(length)

        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b'{"error":"invalid JSON"}')
            return

        lead_email    = payload.get("lead_email", "")
        first_name    = payload.get("firstName", "")
        last_name     = payload.get("lastName", "")
        reply_text    = payload.get("reply_text", "")
        reply_snippet = payload.get("reply_text_snippet", reply_text[:200])

        print(f"Received reply from {first_name} {last_name} <{lead_email}>")

        try:
            category = classify_reply(reply_text)
            domain   = extract_domain(lead_email)
            print(f"  Category: {category} | Domain: {domain}")

            if category == "Positive":
                post_warm_lead(
                    first_name=first_name,
                    last_name=last_name,
                    reply_snippet=reply_snippet,
                )
                print("  Slack notification sent.")

            result = {"category": category, "domain": domain, "status": "ok"}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(result).encode())

        except Exception as e:
            print(f"  Error: {e}")
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def log_message(self, fmt, *args):  # suppress default access log noise
        pass


if __name__ == "__main__":
    print(f"Webhook server running on port {PORT}. POST to http://localhost:{PORT}/webhook")
    server = HTTPServer(("", PORT), WebhookHandler)
    server.serve_forever()
