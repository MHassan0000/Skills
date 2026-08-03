#!/usr/bin/env python3
"""
discovery_call_proposal.py
Make workflow: Discovery Call Form -> Send Email
Source nodes: typeform -> openai (proposal JSON) -> openai (milestones) -> pandadoc -> email
Local CSV: input rows = form submissions, output = proposal status per row.
Usage:
  python scripts/discovery_call_proposal.py \
    --input data/input.csv \
    --output data/output.csv \
    [--dry-run]  # skip PandaDoc + email, just write proposals to CSV
Env vars required:
  OPENAI_API_KEY
  PANDADOC_API_KEY        (not needed with --dry-run)
  SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS  (not needed with --dry-run)
  PANDADOC_TEMPLATE_ID    (UUID of your proposal template in PandaDoc)
  PROPOSAL_FROM_EMAIL
"""
import argparse, json, os, smtplib, sys, time
from email.mime.text import MIMEText
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

PROPOSAL_SYSTEM = (
    "You are a professional business consultant. Given a discovery call form submission, "
    "generate a project proposal as a JSON object with keys: "
    "executive_summary, scope_of_work (array), deliverables (array), investment_usd (integer), notes."
)
MILESTONES_SYSTEM = (
    "Given a project proposal JSON, return a JSON object with keys: "
    "milestones (array of {name, duration_weeks, deliverable}), total_weeks (integer)."
)


def openai_complete(messages: list, model: str = "gpt-4o") -> str:
    import urllib.request
    key = os.environ["OPENAI_API_KEY"]
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": 0.6,
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def create_pandadoc(proposal: dict, milestones: dict, recipient_email: str, recipient_name: str) -> str:
    """Create a PandaDoc document from template and return the doc URL."""
    import urllib.request
    key = os.environ["PANDADOC_API_KEY"]
    template_id = os.environ["PANDADOC_TEMPLATE_ID"]
    payload = json.dumps({
        "name": f"Proposal for {recipient_name}",
        "template_uuid": template_id,
        "recipients": [{"email": recipient_email, "first_name": recipient_name, "role": "Client"}],
        "tokens": [
            {"name": "executive_summary", "value": proposal.get("executive_summary", "")},
            {"name": "investment_usd", "value": str(proposal.get("investment_usd", ""))},
            {"name": "total_weeks", "value": str(milestones.get("total_weeks", ""))},
        ],
        "send": True,
    }).encode()
    req = urllib.request.Request(
        "https://api.pandadoc.com/public/v1/documents",
        data=payload,
        headers={"Authorization": f"API-Key {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        doc = json.loads(r.read())
    return doc.get("id", "")


def send_email(to: str, subject: str, body: str):
    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT", 587))
    user = os.environ["SMTP_USER"]
    pw = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("PROPOSAL_FROM_EMAIL", user)
    msg = MIMEText(body, "html")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to
    with smtplib.SMTP(host, port) as s:
        s.starttls()
        s.login(user, pw)
        s.sendmail(from_addr, [to], msg.as_string())


def run(input_path: str, output_path: str, dry_run: bool):
    rows = read_rows(input_path)
    if not rows:
        print("No input rows. Add form submissions to data/input.csv.")
        sys.exit(1)

    output_rows = []
    for row in rows:
        name = row.get("name", "Prospect")
        email = row.get("email", "")
        print(f"Processing: {name} <{email}>")

        proposal_raw = openai_complete([
            {"role": "system", "content": PROPOSAL_SYSTEM},
            {"role": "user", "content": f"Form submission:\n{json.dumps(row, indent=2)}"},
        ])
        proposal = json.loads(proposal_raw)

        milestones_raw = openai_complete([
            {"role": "system", "content": MILESTONES_SYSTEM},
            {"role": "user", "content": json.dumps(proposal)},
        ])
        milestones = json.loads(milestones_raw)

        doc_id = ""
        status = "dry_run"
        if not dry_run:
            doc_id = create_pandadoc(proposal, milestones, email, name)
            body = (
                f"<p>Hi {name},</p>"
                f"<p>Your proposal is ready. Investment: ${proposal.get('investment_usd')}. "
                f"Timeline: {milestones.get('total_weeks')} weeks.</p>"
                f"<p>Check your email for the PandaDoc signing link.</p>"
            )
            send_email(email, f"Your proposal is ready, {name}", body)
            status = "sent"
            time.sleep(1)

        output_rows.append({
            "name": name,
            "email": email,
            "executive_summary": proposal.get("executive_summary", ""),
            "investment_usd": proposal.get("investment_usd", ""),
            "total_weeks": milestones.get("total_weeks", ""),
            "pandadoc_id": doc_id,
            "status": status,
        })

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} proposals processed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.dry_run)
