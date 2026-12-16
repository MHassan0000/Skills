#!/usr/bin/env python3
"""
hiring_pipeline.py
Make workflows: Hiring Pipeline (3 parts)
  1. Application Form Fill -> Add to ClickUp Hiring Pipeline
  2. ClickUp Status Changed to "Request Trial" -> Send Email
  3. Trial Form Fill -> Update ClickUp Hiring Pipeline Record

Local CSV: input rows = applicants (one per row), output = ClickUp task IDs + status.
Usage:
  python scripts/hiring_pipeline.py \
    --step 1|2|3 \
    --input data/input.csv \
    --output data/output.csv \
    [--dry-run]
Env vars required:
  CLICKUP_API_KEY
  CLICKUP_LIST_ID          (hiring pipeline list ID)
  SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS
  TRIAL_EMAIL_FROM
  TRIAL_FORM_URL           (link to your trial Typeform)
"""
import argparse, json, os, smtplib, sys, time
from email.mime.text import MIMEText
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


# ---------------------------------------------------------------------------
# ClickUp helpers
# ---------------------------------------------------------------------------

def cu_request(method: str, path: str, body: dict | None = None) -> dict:
    import urllib.request
    key = os.environ["CLICKUP_API_KEY"]
    url = f"https://api.clickup.com/api/v2{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                  headers={"Authorization": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def create_task(name: str, description: str, custom_fields: list) -> str:
    list_id = os.environ["CLICKUP_LIST_ID"]
    res = cu_request("POST", f"/list/{list_id}/task", {
        "name": name,
        "description": description,
        "custom_fields": custom_fields,
    })
    return res["id"]


def update_task(task_id: str, status: str | None = None, custom_fields: list | None = None):
    body: dict = {}
    if status:
        body["status"] = status
    if custom_fields:
        body["custom_fields"] = custom_fields
    return cu_request("PUT", f"/task/{task_id}", body)


# ---------------------------------------------------------------------------
# Email helper
# ---------------------------------------------------------------------------

def send_email(to: str, subject: str, html: str):
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", 587))
    user = os.environ["SMTP_USER"]
    pw = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("TRIAL_EMAIL_FROM", user)
    msg = MIMEText(html, "html")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to
    with smtplib.SMTP(host, port) as s:
        s.starttls()
        s.login(user, pw)
        s.sendmail(from_addr, [to], msg.as_string())


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

def step1(input_path: str, output_path: str, dry_run: bool):
    """Application form -> ClickUp task creation."""
    rows = read_rows(input_path)
    output_rows = []
    for row in rows:
        name = row.get("name", "Applicant")
        email = row.get("email", "")
        role = row.get("role", "General")
        print(f"  Creating task for {name} ({role})")
        task_id = ""
        if not dry_run:
            task_id = create_task(
                name=f"{name} — {role}",
                description=f"Email: {email}\n\nApplication:\n{json.dumps(row, indent=2)}",
                custom_fields=[{"name": "Email", "value": email}, {"name": "Role", "value": role}],
            )
            time.sleep(0.3)
        output_rows.append({**row, "clickup_task_id": task_id, "step": "1_applied"})
    write_rows(output_rows, output_path)
    print(f"Step 1 done. {len(output_rows)} tasks created.")


def step2(input_path: str, output_path: str, dry_run: bool):
    """ClickUp status changed to Request Trial -> send trial invite email."""
    rows = read_rows(input_path)
    output_rows = []
    for row in rows:
        name = row.get("name", "Applicant")
        email = row.get("email", "")
        task_id = row.get("clickup_task_id", "")
        form_url = os.environ.get("TRIAL_FORM_URL", "https://your-trial-form-url.com")
        print(f"  Sending trial invite to {email}")
        if not dry_run and email:
            html = (
                f"<p>Hi {name},</p>"
                f"<p>Great news! You've been selected for a trial. Please complete this form: "
                f"<a href='{form_url}'>{form_url}</a></p>"
            )
            send_email(email, f"Your trial invitation, {name}", html)
            if task_id:
                update_task(task_id, status="trial_invited")
            time.sleep(0.5)
        output_rows.append({**row, "step": "2_trial_invited"})
    write_rows(output_rows, output_path)
    print(f"Step 2 done. {len(output_rows)} invites sent.")


def step3(input_path: str, output_path: str, dry_run: bool):
    """Trial form fill -> update ClickUp + send outcome email."""
    rows = read_rows(input_path)
    output_rows = []
    for row in rows:
        name = row.get("name", "Applicant")
        email = row.get("email", "")
        task_id = row.get("clickup_task_id", "")
        outcome = row.get("trial_outcome", "pending")  # pass/fail/pending
        print(f"  Updating trial result for {name}: {outcome}")
        if not dry_run:
            if task_id:
                update_task(task_id, status=f"trial_{outcome}")
            if email:
                html = f"<p>Hi {name},</p><p>Your trial result: <strong>{outcome}</strong>. We'll be in touch soon.</p>"
                send_email(email, f"Trial update, {name}", html)
            time.sleep(0.5)
        output_rows.append({**row, "step": "3_trial_updated"})
    write_rows(output_rows, output_path)
    print(f"Step 3 done. {len(output_rows)} records updated.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--step", required=True, choices=["1", "2", "3"])
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    {"1": step1, "2": step2, "3": step3}[args.step](args.input, args.output, args.dry_run)
