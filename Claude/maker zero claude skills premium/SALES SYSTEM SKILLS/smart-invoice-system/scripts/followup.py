"""
followup.py — Smart Invoice Followup System
Converts the n8n workflow: Google Sheets → compute fields → filter milestones →
  loop per invoice → Gmail thread fetch → aggregate → build context →
  OpenAI verdict → create Gmail draft.

Usage:
    python3 scripts/followup.py --input data/input.csv [--dry-run]

Env vars required (unless --dry-run):
    OPENAI_API_KEY
    GMAIL_CREDENTIALS_JSON   path to OAuth2 client credentials JSON
    GMAIL_TOKEN_JSON         path where token will be stored (auto-created)
"""

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# sys.path so we can import io_store from the same scripts/ directory
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

# ---------------------------------------------------------------------------
# Follow-up templates (verbatim from source n8n workflow, Edit Fields1 node)
# ---------------------------------------------------------------------------
TEMPLATES = [
    # Day 7
    (
        "Hey {first_name},\n\nHope you're well. Just checking in on that invoice I sent you "
        "earlier. Let me know if you need anything.\n\nThanks,\nNick"
    ),
    # Day 14
    (
        "Hi {first_name},\n\nFollowing up about the invoice. Am here to help if anything is "
        "unclear — shout anytime.\n\nThanks,\nNick"
    ),
    # Day 21
    (
        "Hey {first_name},\n\nThought I'd send another ping re: my last invoice. Let me know!\n\n"
        "Best,\nNick"
    ),
    # Day 28
    (
        "Hi {first_name},\n\nI know it's been a while since that last invoice, and it's not my "
        "intention to bother — just want to follow up and make sure I can close this out. Let me "
        "know if there's anything I can do to help.\n\nBest,\nNick"
    ),
]

MILESTONE_TO_INDEX = {7: 0, 14: 1, 21: 2, 28: 3}


# ---------------------------------------------------------------------------
# Gmail helpers
# ---------------------------------------------------------------------------

def _gmail_service(credentials_path: str, token_path: str):
    """Build and return a Gmail API service object."""
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    SCOPES = [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/gmail.compose",
    ]
    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)


def fetch_thread(service, email: str, limit: int = 10) -> list[dict]:
    """Fetch up to `limit` messages from/to the given email address.
    Returns list of dicts with keys: text, date.
    Maps to: Gmail node (getAll, q=from/to client, limit=10).
    """
    import base64
    from email import message_from_bytes

    query = f"from:{email} OR to:{email}"
    result = service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
    messages = result.get("messages", [])
    thread_data = []
    for msg_meta in messages:
        msg = service.users().messages().get(
            userId="me", id=msg_meta["id"], format="raw"
        ).execute()
        raw = base64.urlsafe_b64decode(msg["raw"])
        parsed = message_from_bytes(raw)
        # extract plain text
        text = ""
        if parsed.is_multipart():
            for part in parsed.walk():
                if part.get_content_type() == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        text += payload.decode("utf-8", errors="replace")
        else:
            payload = parsed.get_payload(decode=True)
            if payload:
                text = payload.decode("utf-8", errors="replace")
        thread_data.append({"text": text, "date": parsed.get("Date", "")})
    return thread_data


def aggregate_thread(thread_data: list[dict]) -> str:
    """Combine date + text for each message into a single string.
    Maps to: Aggregate node (mergeLists text + headers.date) + Edit Fields1 (textWithDate).
    """
    lines = []
    for item in thread_data:
        lines.append(f"{item['date']}\n{item['text']}")
    return "\n\n---\n\n".join(lines)


def create_draft(service, to_email: str, subject: str, body: str) -> str:
    """Create a Gmail draft.
    Maps to: Gmail1 node (resource=draft).
    """
    import base64
    from email.mime.text import MIMEText

    msg = MIMEText(body)
    msg["to"] = to_email
    msg["subject"] = subject
    encoded = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    draft = service.users().drafts().create(
        userId="me", body={"message": {"raw": encoded}}
    ).execute()
    return draft["id"]


# ---------------------------------------------------------------------------
# OpenAI helper
# ---------------------------------------------------------------------------

def check_with_ai(api_key: str, template: str, conversation_history: str, now_str: str) -> dict:
    """Call GPT-4.1 to decide whether to send and optionally rewrite the template.
    Maps to: OpenAI node (gpt-4.1, jsonOutput=true, temp=0.7).
    Returns dict with keys: verdict (str "true"/"false"), emailTemplate (str).
    """
    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    system_msg = (
        "You're a helpful, intelligent administrative assistant. "
        "You help me follow up with emails."
    )
    user_msg = (
        "I am following up with overdue invoices by sending a series of templated emails. "
        "Your task is to read through a conversation history between me and the prospect and "
        "determine whether I can send the email as-is, or if there are some changes I need to "
        "make to the template.\n\n"
        f"Here is the template:\n\n`\n{template}\n`\n\n"
        "You'll return your answer in JSON using this format:\n\n"
        '{"verdict":"true or false","emailTemplate":"modified email template with \\n in place of newlines"}\n\n'
        "Rules:\n"
        "- If we sent or received an email discussing the invoice in the last 72 hours, do not "
        "follow up. This would be annoying. If this occurs, just skip and return \"false\" for verdict.\n"
        "- If we did not send an email discussing the invoice in the last 72 hours, return \"true\" for verdict.\n"
        "- If we've discussed something that materially makes the followup seem strange (i.e repeats the "
        "same information, or says something out of context), modify the template to accommodate for this. "
        "Do not modify the template unless it's necessary to maintain a cohesive conversation.\n\n"
        f"Current date:\n{now_str}\n\n"
        f"Conversation history:\n{conversation_history}"
    )
    response = client.chat.completions.create(
        model="gpt-4.1",
        messages=[
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.7,
    )
    return json.loads(response.choices[0].message.content)


# ---------------------------------------------------------------------------
# Core pipeline
# ---------------------------------------------------------------------------

def compute_fields(row: dict, today: date) -> dict | None:
    """Compute daysSinceSent, email, firstName.
    Maps to: Edit Fields node.
    Returns None if Date Sent is missing/invalid.
    """
    date_sent_str = row.get("Date Sent", "").strip()
    if not date_sent_str:
        return None
    try:
        date_sent = datetime.strptime(date_sent_str, "%Y-%m-%d").date()
    except ValueError:
        return None
    days_since = (today - date_sent).days
    client_name = row.get("Client Name", "").strip()
    first_name = client_name.split(" ")[0] if client_name else "there"
    return {
        **row,
        "daysSinceSent": days_since,
        "email": row.get("Email", "").strip(),
        "firstName": first_name,
    }


def run(input_path: str, dry_run: bool = False):
    today = date.today()
    now_str = datetime.now(timezone.utc).isoformat()

    # --- Read invoice rows (Google Sheets node → read_rows) ---
    rows = read_rows(input_path)
    if not rows:
        print(f"No rows found in {input_path}")
        return

    # --- Compute fields (Edit Fields node) ---
    enriched = []
    for row in rows:
        fields = compute_fields(row, today)
        if fields:
            enriched.append(fields)

    # --- Filter milestones (Filter node: days == 7/14/21/28) ---
    milestone_rows = [r for r in enriched if r["daysSinceSent"] in MILESTONE_TO_INDEX]
    print(f"Total invoices: {len(rows)} | Milestone today: {len(milestone_rows)}")

    if not milestone_rows:
        print("No invoices hit a follow-up milestone today.")
        return

    if dry_run:
        for r in milestone_rows:
            idx = MILESTONE_TO_INDEX[r["daysSinceSent"]]
            template = TEMPLATES[idx].format(first_name=r["firstName"])
            print(f"\n[DRY RUN] Would process: {r['Client Name']} <{r['email']}> "
                  f"(day {r['daysSinceSent']})")
            print(f"Template:\n{template}")
        return

    # --- Set up Gmail and OpenAI ---
    openai_key = os.environ.get("OPENAI_API_KEY")
    gmail_creds = os.environ.get("GMAIL_CREDENTIALS_JSON")
    gmail_token = os.environ.get("GMAIL_TOKEN_JSON", "data/gmail_token.json")

    if not openai_key:
        sys.exit("OPENAI_API_KEY is not set.")
    if not gmail_creds:
        sys.exit("GMAIL_CREDENTIALS_JSON is not set.")

    service = _gmail_service(gmail_creds, gmail_token)

    results = []
    drafted = 0

    # --- Loop over items (Loop Over Items node) ---
    for inv in milestone_rows:
        print(f"\nProcessing: {inv['Client Name']} <{inv['email']}> (day {inv['daysSinceSent']})")

        # --- Fetch thread (Gmail node) ---
        thread_data = fetch_thread(service, inv["email"], limit=10)

        # --- Aggregate + build context (Aggregate + Edit Fields1 nodes) ---
        conversation_history = aggregate_thread(thread_data)

        # --- Select template for this milestone ---
        idx = MILESTONE_TO_INDEX[inv["daysSinceSent"]]
        template = TEMPLATES[idx].format(first_name=inv["firstName"])

        # --- OpenAI verdict (OpenAI node) ---
        ai_result = check_with_ai(openai_key, template, conversation_history, now_str)
        verdict = str(ai_result.get("verdict", "false")).lower()
        email_body = ai_result.get("emailTemplate", template).replace("\\n", "\n")

        print(f"  AI verdict: {verdict}")

        # --- Filter1 (verdict == "true") ---
        if verdict != "true":
            print("  Skipped (AI said no).")
            results.append({**inv, "followup_verdict": "skipped"})
            continue

        # --- Create Gmail draft (Gmail1 node) ---
        subject = f"Re: Invoice for {inv['firstName']}"
        draft_id = create_draft(service, inv["email"], subject, email_body)
        print(f"  Draft created: {draft_id}")
        drafted += 1
        results.append({**inv, "followup_verdict": "drafted", "draft_id": draft_id})

    print(f"\nDone. {drafted}/{len(milestone_rows)} drafts created.")

    # Write results log
    if results:
        write_rows(results, "data/output.csv")
        print("Results written to data/output.csv")


# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Smart Invoice Followup")
    parser.add_argument("--input", default="data/input.csv", help="Path to invoice CSV")
    parser.add_argument("--dry-run", action="store_true", help="Print actions without calling APIs")
    args = parser.parse_args()
    run(args.input, dry_run=args.dry_run)
