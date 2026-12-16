#!/usr/bin/env python3
"""
referral_autoresponder.py
Make workflow: Clever Referral Autoresponder (New Systems Audit Request -> Send Email)
Source nodes: typeform:WatchEventsWithResponses -> typeform:ListResponses
              -> util:SetVariables (datetime) -> email:ActionSendEmail (smart referral)
Local CSV: input rows = form submissions, output = email send status.
Usage:
  python scripts/referral_autoresponder.py \
    --input data/input.csv \
    --output data/output.csv \
    [--dry-run]
Env vars required:
  SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS
  REFERRAL_FROM_EMAIL
  REFERRAL_CALENDAR_URL   (your booking link to embed in the email)
"""
import argparse, os, smtplib, sys, time
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


EMAIL_TEMPLATE = """
<p>Hi {name},</p>

<p>Thanks for reaching out! I got your audit request and I'm really glad you did.
Based on what you shared, there's a solid chance we can help.</p>

<p>Here's what I'd suggest as a next step: book a quick discovery call so we can
walk through your current setup and figure out exactly what to build.
<a href="{calendar_url}">Grab a time here</a>.</p>

<p>Looking forward to it.</p>

<p>Best,<br>Nick</p>

<p><small>Sent: {datetime}</small></p>
"""


def send_email(to: str, subject: str, html: str):
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", 587))
    user = os.environ["SMTP_USER"]
    pw = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("REFERRAL_FROM_EMAIL", user)
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to
    msg.attach(MIMEText(html, "html"))
    with smtplib.SMTP(host, port) as s:
        s.starttls()
        s.login(user, pw)
        s.sendmail(from_addr, [to], msg.as_string())


def run(input_path: str, output_path: str, dry_run: bool):
    rows = read_rows(input_path)
    if not rows:
        print("No input rows. Add form submissions to data/input.csv.")
        sys.exit(1)

    calendar_url = os.environ.get("REFERRAL_CALENDAR_URL", "https://calendly.com/your-link")
    now_str = datetime.now().strftime("%B %d, %Y at %I:%M %p")
    output_rows = []

    for row in rows:
        name = row.get("name", row.get("first_name", "there"))
        email = row.get("email", "")
        if not email:
            print(f"  Skipping row (no email): {name}")
            output_rows.append({**row, "status": "skipped_no_email"})
            continue

        print(f"  Sending referral email to {email}")
        html = EMAIL_TEMPLATE.format(name=name, calendar_url=calendar_url, datetime=now_str)
        status = "dry_run"
        if not dry_run:
            send_email(email, f"Re: Your systems audit request, {name}", html)
            status = "sent"
            time.sleep(0.5)

        output_rows.append({**row, "sent_at": now_str, "status": status})

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} emails processed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.dry_run)
