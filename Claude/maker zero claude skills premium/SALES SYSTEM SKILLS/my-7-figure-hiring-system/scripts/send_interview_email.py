#!/usr/bin/env python3
"""
send_interview_email.py
Workflows 2 & 3: Given a ClickUp task ID and interview stage (1 or 2), fetch
the candidate's details and send the appropriate interview invitation email via
SMTP, then post the email body as a comment on the ClickUp task.

ENV vars required:
  CLICKUP_API_TOKEN  — ClickUp API token
  SMTP_HOST          — SMTP server hostname
  SMTP_PORT          — SMTP server port (default: 587)
  SMTP_USER          — SMTP login username
  SMTP_PASS          — SMTP login password
  EMAIL_FROM         — From address shown to candidates (e.g. hiring@yourcompany.com)
  INTERVIEW_1_LINK   — Cal.com or booking link for round-1 interview
  INTERVIEW_2_LINK   — Cal.com or booking link for round-2 interview
  COMPANY_NAME       — Name shown in email sign-off (default: "Our Team")

Usage:
  python3 scripts/send_interview_email.py --task-id <clickup_task_id> --stage 1
  python3 scripts/send_interview_email.py --task-id <clickup_task_id> --stage 2
  python3 scripts/send_interview_email.py --input data/output.csv --stage 1 [--dry-run]
    (batch mode: sends to all rows in CSV that have a clickup_task_id and no stage1_sent flag)
"""

import argparse, os, sys, json, smtplib
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

CLICKUP_BASE = "https://api.clickup.com/api/v2"


# ---------------------------------------------------------------------------
# Email templates (mirrors the original Make SetVariables nodes verbatim,
# with booking links and company name pulled from env vars at runtime)
# ---------------------------------------------------------------------------

def _template_stage_1(first_name: str, booking_link: str, company_name: str) -> str:
    return f"""Hi {first_name},
<br><br>
Our team loved your video and the rest of your application. We'd like to extend an invitation to learn a little more about you over a call.
<br><br>
If this is still something you're interested in, please book a meeting using this link: <a href="{booking_link}">Book your interview</a>.
<br><br>
We look forward to meeting you. Let us know here if you have any questions, thanks!
<br><br>
Best wishes,<br>
{company_name}"""


def _template_stage_2(first_name: str, booking_link: str, company_name: str) -> str:
    return f"""Hi {first_name},
<br><br>
Thanks so much for the great interview. It was great getting to know you.
<br><br>
We'd like to invite you in for our final interview. After this, assuming you're accepted, you'll receive a job offer and be invited to work directly with us. Please book using this link: <a href="{booking_link}">Book your final interview</a>.
<br><br>
We look forward to learning more about you. Let us know here if you have any questions, thanks!
<br><br>
Best wishes,<br>
{company_name}"""


# ---------------------------------------------------------------------------
# ClickUp helpers
# ---------------------------------------------------------------------------

def _cu_get(path):
    token = os.environ["CLICKUP_API_TOKEN"]
    req = urllib.request.Request(
        f"{CLICKUP_BASE}{path}",
        headers={"Authorization": token}
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def _cu_post(path, payload):
    token = os.environ["CLICKUP_API_TOKEN"]
    data  = json.dumps(payload).encode()
    req   = urllib.request.Request(
        f"{CLICKUP_BASE}{path}", data=data,
        headers={"Authorization": token, "Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def get_task(task_id: str) -> dict:
    return _cu_get(f"/task/{task_id}")


def post_task_comment(task_id: str, comment_text: str):
    return _cu_post(f"/task/{task_id}/comment", {
        "comment_text": comment_text,
        "notify_all": False
    })


def extract_cf(task: dict, field_name: str) -> str:
    for cf in task.get("custom_fields", []):
        if cf.get("name", "").lower() == field_name.lower():
            return cf.get("value", "") or ""
    return ""


# ---------------------------------------------------------------------------
# SMTP send
# ---------------------------------------------------------------------------

def send_email(to_addr: str, subject: str, html_body: str, dry_run=False):
    from_addr    = os.environ["EMAIL_FROM"]
    smtp_host    = os.environ["SMTP_HOST"]
    smtp_port    = int(os.environ.get("SMTP_PORT", 587))
    smtp_user    = os.environ["SMTP_USER"]
    smtp_pass    = os.environ["SMTP_PASS"]

    if dry_run:
        print(f"  [DRY RUN] Would email {to_addr} | Subject: {subject}")
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = from_addr
    msg["To"]      = to_addr
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.ehlo()
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(from_addr, [to_addr], msg.as_string())

    print(f"  Sent to {to_addr}")


# ---------------------------------------------------------------------------
# Core logic
# ---------------------------------------------------------------------------

def process_task(task_id: str, stage: int, dry_run=False):
    print(f"Fetching ClickUp task {task_id}...")
    task = get_task(task_id)

    first_name    = extract_cf(task, "First Name") or extract_cf(task, "first name") or task.get("name", "there").split()[0]
    candidate_email = extract_cf(task, "Candidate Email") or extract_cf(task, "email")

    if not candidate_email:
        print(f"  WARNING: No email found for task {task_id}, skipping.")
        return False

    company_name  = os.environ.get("COMPANY_NAME", "Our Team")
    booking_link_1 = os.environ.get("INTERVIEW_1_LINK", "https://cal.com/your-link/discovery")
    booking_link_2 = os.environ.get("INTERVIEW_2_LINK", "https://cal.com/your-link/discovery")

    if stage == 1:
        html_body = _template_stage_1(first_name, booking_link_1, company_name)
    else:
        html_body = _template_stage_2(first_name, booking_link_2, company_name)

    subject = f"Congratulations {first_name}! We'd like to have you for an interview."

    send_email(candidate_email, subject, html_body, dry_run=dry_run)

    if not dry_run:
        post_task_comment(task_id, html_body)
        print(f"  Posted comment to task {task_id}.")

    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", help="Single ClickUp task ID")
    parser.add_argument("--stage",   type=int, choices=[1, 2], required=True)
    parser.add_argument("--input",   default="data/output.csv", help="CSV with task IDs for batch mode")
    parser.add_argument("--output",  default="data/output.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    required_env = ["CLICKUP_API_TOKEN", "SMTP_HOST", "SMTP_USER", "SMTP_PASS", "EMAIL_FROM"]
    missing = [k for k in required_env if not os.environ.get(k)]
    if missing:
        sys.exit(f"ERROR: Missing env vars: {', '.join(missing)}")

    sent_flag = f"stage{args.stage}_sent"

    if args.task_id:
        process_task(args.task_id, args.stage, dry_run=args.dry_run)
    else:
        # Batch mode: iterate rows in CSV
        rows = read_rows(args.input)
        changed = False
        for row in rows:
            task_id = row.get("clickup_task_id", "")
            if not task_id or row.get(sent_flag):
                continue
            ok = process_task(task_id, args.stage, dry_run=args.dry_run)
            if ok and not args.dry_run:
                row[sent_flag] = "1"
                changed = True
        if changed:
            write_rows(rows, args.output)
            print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
