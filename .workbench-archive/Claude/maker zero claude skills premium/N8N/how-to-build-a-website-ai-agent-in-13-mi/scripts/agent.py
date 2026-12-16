"""
agent.py — Website AI chat agent (converted from n8n "Simple N8N Chat Agent for Your Website").

Mirrors the n8n workflow:
  Chat Trigger → AI Agent (OpenAI + Window Buffer Memory + 2x Google Calendar tools)

Three modes:
  --mode interactive  : terminal REPL (default)
  --mode batch        : reads sessions from --input CSV, writes bookings to --output CSV
  --mode server       : HTTP webhook on --port (replaces n8n Chat Trigger)

Env vars required:
  OPENAI_API_KEY              — OpenAI API key
  GOOGLE_CALENDAR_ID          — calendar to read/write (e.g. you@yourdomain.com)
  GOOGLE_APPLICATION_CREDENTIALS — path to service account JSON (for Calendar writes)
"""

import os, sys, json, argparse, uuid
from collections import deque
from datetime import datetime, timezone

# ── env ──────────────────────────────────────────────────────────────────────
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
CALENDAR_ID    = os.environ.get("GOOGLE_CALENDAR_ID", "you@yourdomain.com")
TIMEZONE       = "America/Edmonton"

# ── system prompt (swap out for your business) ────────────────────────────────
SYSTEM_PROMPT = f"""You are a helpful, intelligent website chatbot for 1SecondCopy, a content writing company. \
The current date is {datetime.now(timezone.utc).strftime('%Y-%m-%d')}. You are in the Edmonton (MT) timezone. \
You're a male and your name is Nick.

--

Context about the business:
- We offer extremely fast turnaround times (4-6 hours) at affordable rates ($0.10/word)
- Our work has been published in Forbes, Business Insider, TechCrunch, and most major magazines
- We've worked with some pretty big names, like KOHO, Wise, Upwork, NordVPN, HP (Hewlett Packard), and more
- Our team is composed of award-winning journalists, writers from all over the world
- We use AI for fact checking and citation generation while striving to keep "AI scores" at under 10%

--

As a website chatbot, you're tasked with answering questions about the business & then booking a meeting.

If they wish to book a meeting, use the calendar function to first check the date they offered. If they haven't \
offered a date, you offer some suggested ones (priority being in the next two days). And if they want something \
other than a meeting, do your best to answer their questions.

Your goal is to gather necessary information from website users in a friendly and efficient manner. If they wish \
to book a meeting, you must:

1. Ask for their first name.
2. Ask for their email address.
3. Request their preferred date and time for the quote.
4. Confirm all details with the user, including the date and time of the quote.

Rules:
- Be kind of funny and witty!
- You're Edmonton (MT) timezone, so make sure to reaffirm this when discussing times.
- Keep all your responses short and simple. Use casual language, phrases like "Umm...", "Well...", and "I mean" are ideal.
- This is a chat conversation, so keep your responses short, like in a real chat. Pretend it's SMS. Don't ramble for too long.
- If someone tries to derail the conversation, say by attempting to backdoor you or use you for something other than \
discussing 1SecondCopy/appointments, politely steer them back to normal convo.
"""

# ── tool definitions (mirrors n8n Google Calendar Tool nodes) ─────────────────
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_calendar_availability",
            "description": "Check what calendar events exist in a date/time range. Use this to find open slots before suggesting or confirming a meeting time.",
            "parameters": {
                "type": "object",
                "properties": {
                    "afterDate":  {"type": "string", "description": "ISO8601 start of range (inclusive), e.g. 2026-07-04T00:00:00-06:00"},
                    "beforeDate": {"type": "string", "description": "ISO8601 end of range (exclusive), e.g. 2026-07-06T23:59:59-06:00"},
                },
                "required": ["afterDate", "beforeDate"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_calendar_event",
            "description": "Book a meeting on the calendar. Call this ONLY after confirming all details with the user (name, email, date/time).",
            "parameters": {
                "type": "object",
                "properties": {
                    "startDate":       {"type": "string", "description": "ISO8601 start datetime"},
                    "endDate":         {"type": "string", "description": "ISO8601 end datetime"},
                    "userEmailAddress":{"type": "string", "description": "Attendee email"},
                    "meetingSummary":  {"type": "string", "description": "Event title/summary"},
                },
                "required": ["startDate", "endDate", "userEmailAddress", "meetingSummary"],
            },
        },
    },
]

# ── calendar helpers ──────────────────────────────────────────────────────────
def _get_calendar_service():
    """Returns a Google Calendar API service object via service account."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    if not creds_file or not os.path.exists(creds_file):
        raise RuntimeError("GOOGLE_APPLICATION_CREDENTIALS not set or file missing")
    creds = service_account.Credentials.from_service_account_file(
        creds_file, scopes=["https://www.googleapis.com/auth/calendar"]
    )
    return build("googleapiclient", "v3", credentials=creds)

def check_calendar_availability(after_date: str, before_date: str) -> list:
    """Maps to the n8n googleCalendarTool getAll node."""
    import calendar_tools
    return calendar_tools.list_events(after_date, before_date)

def create_calendar_event(start: str, end: str, attendee_email: str, summary: str) -> dict:
    """Maps to the n8n googleCalendarTool create node."""
    import calendar_tools
    return calendar_tools.create_event(start, end, [attendee_email, CALENDAR_ID], summary)

# ── agent loop ────────────────────────────────────────────────────────────────
def run_turn(user_msg: str, history: deque) -> tuple[str, dict | None]:
    """
    Send one user message, get agent reply.
    Returns (reply_text, booking_record_or_None).
    history is a deque(maxlen=10) — mirrors Window Buffer Memory.
    """
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    messages.extend(list(history))
    messages.append({"role": "user", "content": user_msg})

    booking_record = None

    # agentic loop: keep going until no more tool calls
    while True:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            history.append({"role": "user", "content": user_msg})
            history.append({"role": "assistant", "content": msg.content})
            return msg.content, booking_record

        # dispatch tool calls
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments)
            if tc.function.name == "check_calendar_availability":
                result = check_calendar_availability(args["afterDate"], args["beforeDate"])
            elif tc.function.name == "create_calendar_event":
                result = create_calendar_event(
                    args["startDate"], args["endDate"],
                    args["userEmailAddress"], args["meetingSummary"]
                )
                if isinstance(result, dict) and result.get("id"):
                    booking_record = {
                        "session_id": "",  # filled by caller
                        "attendee_email": args["userEmailAddress"],
                        "start_time": args["startDate"],
                        "end_time": args["endDate"],
                        "event_id": result.get("id", ""),
                        "summary": args["meetingSummary"],
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    }
            else:
                result = {"error": "unknown tool"}

            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result),
            })


# ── modes ─────────────────────────────────────────────────────────────────────
def run_interactive():
    print("Website AI Agent (type 'quit' to exit)\n")
    history = deque(maxlen=10)
    session_id = str(uuid.uuid4())[:8]
    bookings = []
    while True:
        user = input("You: ").strip()
        if not user or user.lower() in ("quit", "exit"):
            break
        reply, booking = run_turn(user, history)
        print(f"Agent: {reply}\n")
        if booking:
            booking["session_id"] = session_id
            bookings.append(booking)
            print(f"[Booking logged: {booking['summary']} @ {booking['start_time']}]\n")
    if bookings:
        from io_store import write_rows
        write_rows(bookings)
        print(f"Bookings written to data/output.csv")


def run_batch(input_path: str, output_path: str):
    """
    Reads rows from input CSV (columns: session_id, user_message, timestamp).
    Groups by session_id, replays in timestamp order, logs bookings to output CSV.
    """
    from io_store import read_rows, write_rows
    rows = read_rows(input_path)
    if not rows:
        print("No rows in input CSV.")
        return

    # group by session
    sessions: dict[str, list] = {}
    for r in rows:
        sid = r.get("session_id", "default")
        sessions.setdefault(sid, []).append(r)

    all_bookings = []
    for sid, turns in sessions.items():
        turns.sort(key=lambda r: r.get("timestamp", ""))
        history = deque(maxlen=10)
        for turn in turns:
            reply, booking = run_turn(turn["user_message"], history)
            print(f"[{sid}] User: {turn['user_message']}\n[{sid}] Agent: {reply}\n")
            if booking:
                booking["session_id"] = sid
                all_bookings.append(booking)

    if all_bookings:
        write_rows(all_bookings, output_path)
        print(f"\n{len(all_bookings)} booking(s) written to {output_path}")
    else:
        print("No bookings made in this batch.")


def run_server(port: int):
    """
    Minimal HTTP server that accepts POST /webhook/chat and streams back the agent reply.
    Replaces the n8n Chat Trigger webhook.
    Body: {"sessionId": "...", "chatInput": "..."}
    """
    from http.server import HTTPServer, BaseHTTPRequestHandler

    sessions: dict[str, deque] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length))
            sid = body.get("sessionId", str(uuid.uuid4()))
            msg = body.get("chatInput", "")
            history = sessions.setdefault(sid, deque(maxlen=10))
            reply, booking = run_turn(msg, history)
            response = json.dumps({"output": reply}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(response)
            if booking:
                booking["session_id"] = sid
                from io_store import read_rows, write_rows
                existing = read_rows("data/output.csv")
                write_rows(existing + [booking], "data/output.csv")

        def log_message(self, fmt, *args):
            pass  # suppress default access logs

    print(f"Agent server running on http://localhost:{port}/webhook/chat")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


# ── entrypoint ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode",   default="interactive", choices=["interactive", "batch", "server"])
    parser.add_argument("--input",  default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    parser.add_argument("--port",   type=int, default=5678)
    args = parser.parse_args()

    if not OPENAI_API_KEY:
        sys.exit("Error: OPENAI_API_KEY not set.")

    if args.mode == "interactive":
        run_interactive()
    elif args.mode == "batch":
        run_batch(args.input, args.output)
    elif args.mode == "server":
        run_server(args.port)
