#!/usr/bin/env python3
"""
autoresponder.py — AI Email Autoresponder
Converted from Make scenario "1. AI Email Autoresponder".

Usage:
  # Batch
  python3 scripts/autoresponder.py --input data/input.csv --output data/output.csv

  # Single lead
  python3 scripts/autoresponder.py --first-name Sarah --email sarah@ex.com --phone "+1 403 555 0100" --website https://ex.com

  # Dry run (no emails sent)
  python3 scripts/autoresponder.py --input data/input.csv --dry-run

  # Skip delays
  python3 scripts/autoresponder.py --input data/input.csv --no-delay

Env vars required:
  ANTHROPIC_API_KEY
  SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASS
  FROM_NAME          (display name, default "Nick")
  SENDER_SIGNATURE   (sign-off name, default "Nick")
"""

import argparse
import os
import re
import smtplib
import sys
import time
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from html.parser import HTMLParser

import requests

# Local helper — CSV by default, Sheets opt-in
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

# ---------------------------------------------------------------------------
# Config from env
# ---------------------------------------------------------------------------

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASS = os.environ.get("SMTP_PASS", "")
FROM_NAME = os.environ.get("FROM_NAME", "Nick")
SENDER_SIGNATURE = os.environ.get("SENDER_SIGNATURE", "Nick")

# ---------------------------------------------------------------------------
# HTML -> plain text (mirrors Make's HTMLToText node)
# ---------------------------------------------------------------------------

class _HTMLStripper(HTMLParser):
    def __init__(self):
        super().__init__()
        self._parts = []

    def handle_data(self, data):
        self._parts.append(data)

    def get_text(self):
        return "\n".join(p.strip() for p in self._parts if p.strip())


def html_to_text(html: str) -> str:
    s = _HTMLStripper()
    s.feed(html)
    text = s.get_text()
    # Collapse excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


# ---------------------------------------------------------------------------
# Website scraper (Make HTTP node "Scrape Website")
# ---------------------------------------------------------------------------

def scrape_website(url: str, timeout: int = 15) -> str:
    """GET the URL and return plain text. Returns '' on any error (mirrors builtin:Ignore)."""
    if not url or not url.startswith("http"):
        return ""
    try:
        resp = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True)
        resp.raise_for_status()
        return html_to_text(resp.text)
    except Exception as e:
        print(f"  [warn] scrape failed for {url}: {e}", file=sys.stderr)
        return ""


# ---------------------------------------------------------------------------
# Claude call (Make anthropic-claude:createAMessage node)
# Model: claude-haiku-4-5-20251001 (original claude-3-5-sonnet-20240620 is deprecated), max_tokens 4096, temperature 0.7
# ---------------------------------------------------------------------------

PERSONALIZED_PROMPT_TEMPLATE = """\
Below is a website scrape and some contact details. Use it to customize an email reply to a prospect. \
Write in a short, succinct way. Use this template (filling in the variables with data from the site). \
Do not output anything except for the email copy.

Hi {first_name},

Thanks for reaching out. {{whateverTheCompanyNameIs}} looks great—love your {{uniqueValueProp}}.

I'm out of the office right now, but do you want to chat later today when I'm back? \
Happy to give you a ring. Just send over a couple of times (tomorrow works too).

Thanks,
{signature}

---

First name: {first_name}

Website: {website_text}
"""


def generate_personalized_email(first_name: str, website_text: str) -> str:
    if not ANTHROPIC_API_KEY:
        raise EnvironmentError("ANTHROPIC_API_KEY is not set")

    prompt = PERSONALIZED_PROMPT_TEMPLATE.format(
        first_name=first_name,
        signature=SENDER_SIGNATURE,
        website_text=website_text[:8000],  # cap to avoid huge token usage
    )

    payload = {
        "model": "claude-haiku-4-5-20251001",
        "max_tokens": 4096,
        "temperature": 0.7,
        "messages": [
            {
                "role": "user",
                "content": prompt,
            }
        ],
    }

    resp = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["content"][0]["text"].strip()


# ---------------------------------------------------------------------------
# Email sender (Make email:ActionSendEmail node)
# ---------------------------------------------------------------------------

def send_email(to: str, subject: str, body: str, dry_run: bool = False) -> None:
    if dry_run:
        print(f"\n--- DRY RUN EMAIL ---")
        print(f"To: {to}")
        print(f"Subject: {subject}")
        print(body)
        print("--- END ---\n")
        return

    msg = MIMEMultipart()
    msg["From"] = f"{FROM_NAME} <{SMTP_USER}>"
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASS)
        server.sendmail(SMTP_USER, [to], msg.as_string())


# ---------------------------------------------------------------------------
# Email templates
# ---------------------------------------------------------------------------

def transactional_body(first_name: str) -> str:
    return (
        f"Hi {first_name},\n\n"
        "Thanks for filling out our intake form. We're looking forward to learning more about "
        "you & your business—one of our team members will get back to you shortly, so watch your email!\n\n"
        "WorkflowLoop"
    )


def generic_human_body(first_name: str, phone: str) -> str:
    phone_line = f" and I'll call you at {phone}" if phone else ""
    return (
        f"Hi {first_name},\n\n"
        "Thanks for reaching out. Just out of the office right now, but do you want to chat "
        "later today when I'm back? Happy to give you a ring.\n\n"
        f"If so, send me over a couple of times{phone_line} (tomorrow works too).\n\n"
        f"Thanks,\n{SENDER_SIGNATURE}"
    )


# ---------------------------------------------------------------------------
# Per-lead processing
# ---------------------------------------------------------------------------

def process_lead(
    first_name: str,
    email: str,
    phone: str,
    website_url: str,
    dry_run: bool = False,
    no_delay: bool = False,
) -> dict:
    result = {
        "first_name": first_name,
        "email": email,
        "website_url": website_url,
        "scraped": "false",
        "generated_email": "",
        "status": "",
        "error": "",
    }

    print(f"Processing: {first_name} <{email}>")

    # Step 1: scrape website
    scraped_text = scrape_website(website_url)
    result["scraped"] = "true" if scraped_text else "false"

    try:
        # Branch A: website was scraped successfully
        if scraped_text:
            # Generate personalized email via Claude
            print(f"  Generating personalized email...")
            personalized = generate_personalized_email(first_name, scraped_text)
            result["generated_email"] = personalized

            # Send transactional confirmation first
            send_email(
                to=email,
                subject=f"Thanks for filling out our intake form, {first_name}",
                body=transactional_body(first_name),
                dry_run=dry_run,
            )

            if not no_delay:
                time.sleep(5)

            # Send AI-written "human" follow-up
            send_email(
                to=email,
                subject=f"Hi {first_name} from WorkflowLoop",
                body=personalized,
                dry_run=dry_run,
            )

            result["status"] = "sent_personalized"

        # Branch B: no website / scrape failed
        else:
            # Send transactional confirmation
            send_email(
                to=email,
                subject=f"Thanks for filling out our intake form, {first_name}",
                body=transactional_body(first_name),
                dry_run=dry_run,
            )

            if not no_delay:
                time.sleep(10)

            # Send generic "human" follow-up
            send_email(
                to=email,
                subject=f"Hi {first_name} from WorkflowLoop",
                body=generic_human_body(first_name, phone),
                dry_run=dry_run,
            )

            result["status"] = "sent_generic"

    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)
        print(f"  [error] {e}", file=sys.stderr)

    print(f"  => {result['status']}")
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="AI Email Autoresponder")
    # Batch mode
    parser.add_argument("--input", default="data/input.csv", help="Input CSV path")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    # Single-lead mode
    parser.add_argument("--first-name")
    parser.add_argument("--email")
    parser.add_argument("--phone", default="")
    parser.add_argument("--website", default="")
    # Flags
    parser.add_argument("--dry-run", action="store_true", help="Print emails, don't send")
    parser.add_argument("--no-delay", action="store_true", help="Skip sleep() calls")

    args = parser.parse_args()

    # Validate env
    missing = []
    if not ANTHROPIC_API_KEY:
        missing.append("ANTHROPIC_API_KEY")
    if not args.dry_run and not SMTP_USER:
        missing.append("SMTP_USER")
    if not args.dry_run and not SMTP_PASS:
        missing.append("SMTP_PASS")
    if missing:
        print(f"[error] Missing env vars: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)

    # Single-lead mode
    if args.first_name and args.email:
        result = process_lead(
            first_name=args.first_name,
            email=args.email,
            phone=args.phone,
            website_url=args.website,
            dry_run=args.dry_run,
            no_delay=args.no_delay,
        )
        print(result)
        return

    # Batch mode
    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}", file=sys.stderr)
        sys.exit(1)

    results = []
    for row in rows:
        result = process_lead(
            first_name=row.get("first_name", ""),
            email=row.get("email", ""),
            phone=row.get("phone", ""),
            website_url=row.get("website_url", ""),
            dry_run=args.dry_run,
            no_delay=args.no_delay,
        )
        results.append(result)

    write_rows(results, args.output)
    print(f"\nDone. Results written to {args.output}")


if __name__ == "__main__":
    main()
