#!/usr/bin/env python3
"""
autoresponder.py — Email Autoresponder Flow (converted from Make.com)

Node map:
  Node 1 (TriggerNewEmail)         → read_rows() from input CSV
  Node 2 (Write Customized Reply)  → openai_write_reply()
  Node 5 (Extract Email Address)   → openai_extract_email()
  Node 3 (FunctionSleep 90s)       → time.sleep(delay)
  Node 4 (ActionSendEmail)         → smtp_send()
  Output log                       → write_rows() to output CSV
"""

import argparse
import os
import sys
import time
import smtplib
import logging
from datetime import datetime, timezone
from email.mime.text import MIMEText

from openai import OpenAI

# allow running from any cwd
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# OpenAI helpers
# ---------------------------------------------------------------------------

def _openai_client():
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise EnvironmentError("OPENAI_API_KEY not set")
    return OpenAI(api_key=key)


def openai_write_reply(client: OpenAI, email_body: str) -> str:
    """Node 2: Write Customized Reply — GPT-4, temp 0.7, spartan tone."""
    response = client.chat.completions.create(
        model="gpt-4",
        temperature=0.7,
        messages=[
            {"role": "system", "content": "You're an intelligent email responding assistant."},
            {
                "role": "user",
                "content": (
                    "You're currently monitoring a sales email inbox for my high-ticket coaching offer. "
                    "For every inquiry you receive, digest it and respond appropriately with a customized "
                    "message that's tuned to the particular prospect. Make sure to use spartan, no-frills language."
                ),
            },
            # few-shot example
            {
                "role": "user",
                "content": (
                    "Name: Michael JacksonType: High-TicketMonthly Commitment: $8,000"
                    "About: Hi I really want to get started on your high tickey monthly e-commerce offer - "
                    "let me know how to start!"
                ),
            },
            {
                "role": "assistant",
                "content": (
                    "Hey Michael,\n\nNick here. Thanks for reaching out & I appreciate your interest in my "
                    "high ticket e-commerce offer. Happy to help you get started!\n\nI just let someone on my "
                    "team know about this & they'll give you a call in a couple of minutes to dive into detail. "
                    "Looking forward to working with you.\n\nCheers,\nNick"
                ),
            },
            {"role": "user", "content": email_body},
        ],
    )
    return response.choices[0].message.content.strip()


def openai_extract_email(client: OpenAI, email_body: str) -> str:
    """Node 5: Extract Email Address — GPT-4, returns just the address."""
    response = client.chat.completions.create(
        model="gpt-4",
        temperature=0.7,
        messages=[
            {"role": "system", "content": "You're an intelligent email responding assistant."},
            {"role": "user", "content": "Extract the email from the following text."},
            # few-shot example
            {
                "role": "user",
                "content": (
                    "Name: Michael JacksonType: High-TicketMonthly Commitment: $8,000"
                    "About: Hi I really want to get started on your high tickey monthly e-commerce offer - "
                    "let me know how to start!Email: michaeljacks293@gmail.com"
                ),
            },
            {"role": "assistant", "content": "michaeljacks293@gmail.com"},
            {"role": "user", "content": email_body},
        ],
    )
    return response.choices[0].message.content.strip()


# ---------------------------------------------------------------------------
# SMTP helper
# ---------------------------------------------------------------------------

def smtp_send(to_address: str, subject: str, body: str, dry_run: bool = False) -> None:
    """Node 4: ActionSendEmail via SMTP."""
    if dry_run:
        log.info("[DRY-RUN] Would send to %s | subject: %s", to_address, subject)
        return

    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", 587))
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("SMTP_FROM", user)

    msg = MIMEText(body, "plain")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_address

    with smtplib.SMTP(host, port) as server:
        server.ehlo()
        server.starttls()
        server.login(user, password)
        server.sendmail(from_addr, [to_address], msg.as_string())

    log.info("Sent to %s", to_address)


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def process(input_path: str, output_path: str, delay: int, dry_run: bool) -> None:
    rows = read_rows(input_path)
    if not rows:
        log.warning("No rows found in %s", input_path)
        return

    client = _openai_client()
    results = []

    for row in rows:
        row_id = row.get("id", "")
        email_body = row.get("email_body", "").strip()
        if not email_body:
            log.warning("Row %s has empty email_body, skipping", row_id)
            results.append({
                "id": row_id,
                "recipient_email": "",
                "reply_body": "",
                "sent_at": "",
                "status": "error",
                "error": "empty email_body",
            })
            continue

        try:
            log.info("Processing row %s — generating reply + extracting email", row_id)

            # Node 2 + Node 5 run in sequence (Make runs them sequentially)
            reply_body = openai_write_reply(client, email_body)
            recipient_email = openai_extract_email(client, email_body)

            # Node 3: sleep
            log.info("Sleeping %ds before send (humanizing delay)", delay)
            time.sleep(delay)

            # Node 4: send
            smtp_send(
                to_address=recipient_email,
                subject="Email received—talk to you soon",
                body=reply_body,
                dry_run=dry_run,
            )

            results.append({
                "id": row_id,
                "recipient_email": recipient_email,
                "reply_body": reply_body,
                "sent_at": datetime.now(timezone.utc).isoformat(),
                "status": "sent",
                "error": "",
            })

        except Exception as exc:
            log.error("Row %s failed: %s", row_id, exc)
            results.append({
                "id": row_id,
                "recipient_email": row.get("email_body", "")[:40],
                "reply_body": "",
                "sent_at": "",
                "status": "error",
                "error": str(exc),
            })

    write_rows(results, output_path)
    sent = sum(1 for r in results if r["status"] == "sent")
    log.info("Done. %d/%d sent. Output: %s", sent, len(results), output_path)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Email Autoresponder Flow")
    parser.add_argument("--input",   default="data/input.csv",  help="Input CSV path")
    parser.add_argument("--output",  default="data/output.csv", help="Output CSV path")
    parser.add_argument("--delay",   type=int, default=90,       help="Seconds to wait before sending (default 90)")
    parser.add_argument("--dry-run", action="store_true",        help="Generate replies but skip actual sends")
    args = parser.parse_args()

    for var in ("OPENAI_API_KEY",):
        if not os.environ.get(var):
            sys.exit(f"ERROR: {var} not set in environment")

    if not args.dry_run:
        for var in ("SMTP_USER", "SMTP_PASS"):
            if not os.environ.get(var):
                sys.exit(f"ERROR: {var} not set in environment (or use --dry-run)")

    process(args.input, args.output, args.delay, args.dry_run)


if __name__ == "__main__":
    main()
