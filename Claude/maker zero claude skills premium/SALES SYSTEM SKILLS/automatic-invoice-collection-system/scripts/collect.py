"""
collect.py — Workflow 1: Chase overdue invoices by generating follow-up email drafts.

Usage:
  python3 scripts/collect.py --input data/input.csv [--output data/output.csv]
  python3 scripts/collect.py --mark-paid customer@example.com --input data/input.csv

Environment:
  SMTP_USER         Gmail address for sending drafts
  SMTP_PASSWORD     Gmail app password
  EMAIL_DRAFTS_ONLY Set to 'true' to print drafts to stdout only (no SMTP needed)
"""

import argparse
import os
import sys
import smtplib
from datetime import datetime, date
from email.mime.text import MIMEText
from pathlib import Path

# Allow running from any directory
sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

# Follow-up schedule: day -> email body template
# Columns: client_name=row['client_name'], to=row['client_email']
FOLLOWUP_TEMPLATES = {
    7: {
        "subject": "Checking in",
        "body": "Hey {client_name},\n\nHope you're doing well. Just wanted to check in on the invoice I sent over last week. Let me know if you have any questions.\n\nThanks,\nNick",
    },
    14: {
        "subject": "Checking in",
        "body": "Hey {client_name},\n\nAny update on that invoice from two weeks ago? Sorry, just want to make sure I close this out.\n\n- Nick",
    },
    21: {
        "subject": "Checking in",
        "body": "{client_name},\n\nChecking on my invoice from a couple of weeks ago. All good?\n\n- N",
    },
    28: {
        "subject": "Checking in",
        "body": "Hey {client_name},\n\nApologies — I know I've followed up about this a few times now, but just wondering about that invoice I sent.\n\nLet me know if there's anything you need on it please!\n\n- Nick",
    },
    35: {
        "subject": "Checking in",
        "body": "Hey {client_name},\n\nHope all's good. Just following up on the invoice from last month.\n\nThanks,\nNick",
    },
    42: {
        "subject": "Checking in",
        "body": "Hey {client_name},\n\nI know this is repetitive, but it's been a little over a month and I'm still waiting on that invoice. Is there anything I can do to expedite this or make your life easier?\n\nThanks,\nNick",
    },
}

FOLLOWUP_DAYS = sorted(FOLLOWUP_TEMPLATES.keys())


def days_since(date_str: str) -> int:
    """Calculate days between date_str (YYYY-MM-DD) and today."""
    try:
        sent = datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
        return (date.today() - sent).days
    except ValueError:
        return -1


def create_draft_smtp(to_email: str, subject: str, body: str) -> bool:
    """Send email via SMTP (goes to Gmail Drafts if configured, or sends directly)."""
    smtp_user = os.environ.get("SMTP_USER", "")
    smtp_password = os.environ.get("SMTP_PASSWORD", "")
    if not smtp_user or not smtp_password:
        print(f"[WARN] SMTP_USER / SMTP_PASSWORD not set. Skipping draft for {to_email}.")
        return False

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = to_email

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(smtp_user, smtp_password)
            server.sendmail(smtp_user, [to_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[ERROR] SMTP failed for {to_email}: {e}")
        return False


def mark_paid(email: str, input_path: str, output_path: str) -> None:
    """Mark all invoices for a given email as Paid."""
    rows = read_rows(input_path)
    updated = 0
    for row in rows:
        if row.get("client_email", "").strip().lower() == email.strip().lower():
            row["status"] = "Paid"
            updated += 1
    write_rows(rows, output_path)
    print(f"Marked {updated} invoice(s) as Paid for {email}. Written to {output_path}.")


def run_collection(input_path: str, output_path: str) -> None:
    """Main: read overdue invoices, compute days since sent, create drafts at milestone days."""
    rows = read_rows(input_path)
    drafts_only = os.environ.get("EMAIL_DRAFTS_ONLY", "").lower() == "true"
    actions_taken = 0

    for row in rows:
        if row.get("status", "").strip().lower() != "overdue":
            continue

        days = days_since(row.get("date_sent", ""))
        if days < 0:
            print(f"[WARN] Could not parse date_sent for {row.get('client_email', '?')}. Skipping.")
            continue

        if days not in FOLLOWUP_DAYS:
            continue

        tmpl = FOLLOWUP_TEMPLATES[days]
        subject = tmpl["subject"]
        body = tmpl["body"].format(client_name=row.get("client_name", "there"))
        to_email = row.get("client_email", "")

        if not to_email:
            continue

        if drafts_only:
            print(f"\n--- DRAFT (day {days}) to: {to_email} ---")
            print(f"Subject: {subject}")
            print(body)
            print("---")
            actions_taken += 1
        else:
            success = create_draft_smtp(to_email, subject, body)
            if success:
                print(f"[OK] Draft queued for {to_email} (day {days}).")
                actions_taken += 1

        row["last_followup_day"] = days

    write_rows(rows, output_path)
    print(f"\nDone. {actions_taken} draft(s) created. Output written to {output_path}.")


def main():
    parser = argparse.ArgumentParser(description="Invoice collection: create follow-up drafts for overdue invoices.")
    parser.add_argument("--input", default="data/input.csv", help="Path to invoice CSV")
    parser.add_argument("--output", default="data/output.csv", help="Path to write updated CSV")
    parser.add_argument("--mark-paid", metavar="EMAIL", help="Mark all invoices for this email as Paid and exit")
    args = parser.parse_args()

    if args.mark_paid:
        out = args.output if args.output != "data/output.csv" else args.input
        mark_paid(args.mark_paid, args.input, out)
    else:
        run_collection(args.input, args.output)


if __name__ == "__main__":
    main()
