#!/usr/bin/env python3
"""
generate_proposals.py

Reads leads from data/input.csv, calls OpenAI to generate proposal JSON,
then either:
  - mode=slides : copies a Google Slides template, replaces placeholders, emails link
  - mode=pandadoc: creates a PandaDoc document from a template, emails link
  - mode=draft   : writes proposal fields to data/output.csv only (no external calls)

Usage:
  python scripts/generate_proposals.py [--mode slides|pandadoc|draft] [--input data/input.csv] [--output data/output.csv]

Env vars required:
  OPENAI_API_KEY          — always required
  GMAIL_SENDER_EMAIL      — always required (from address for outbound email)

  For slides mode:
    GOOGLE_SLIDES_TEMPLATE_ID   — Drive file ID of the master template slide
    GOOGLE_APPLICATION_CREDENTIALS — path to service-account JSON (Drive + Slides)

  For pandadoc mode:
    PANDADOC_API_KEY        — PandaDoc API key
    PANDADOC_TEMPLATE_UUID  — template UUID (e.g. yxge9HxfgWhvqKjFXwWEpS)
    PANDADOC_SENDER_EMAIL   — sender email registered in PandaDoc
    PANDADOC_SENDER_FIRST   — sender first name
    PANDADOC_SENDER_LAST    — sender last name
    PANDADOC_SENDER_COMPANY — sender company name
"""

import argparse
import json
import os
import sys
import time
from datetime import date

# Resolve project root so script can be run from any cwd
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPT_DIR)

from io_store import read_rows, write_rows

# ---------------------------------------------------------------------------
# OpenAI helpers
# ---------------------------------------------------------------------------

SLIDES_SYSTEM_PROMPT = "You are a helpful, intelligent writing assistant."

SLIDES_USER_PROMPT = """Your task is to generate a proposal using input data from a sales call.
This proposal should be highly customized, specific, and high-quality.

Context: we are an automation/no-code agency that develops systems revolving around growth, revenue ops, etc.

Return ONLY a valid JSON object with exactly these keys:

{
  "proposalTitle": "",
  "descriptionName": "",
  "oneParagraphProblemSummary": "",
  "solutionHeadingOne": "",
  "solutionDescriptionOne": "",
  "solutionHeadingTwo": "",
  "solutionDescriptionTwo": "",
  "solutionHeadingThree": "",
  "solutionDescriptionThree": "",
  "shortScopeTitleOne": "",
  "shortScopeTitleTwo": "",
  "shortScopeTitleThree": "",
  "shortScopeDescriptionOne": "",
  "shortScopeDescriptionTwo": "",
  "shortScopeDescriptionThree": "",
  "milestoneOneDay": "",
  "milestoneTwoDay": "",
  "milestoneThreeDay": "",
  "milestoneFourDay": "",
  "milestoneDescriptionOne": "",
  "milestoneDescriptionTwo": "",
  "milestoneDescriptionThree": "",
  "milestoneDescriptionFour": ""
}

Rules:
1. Use a spartan, casual tone of voice.
2. Be to-the-point but professional -- assume you're writing to a sophisticated audience.
3. All fields must be filled out. No empty strings.
4. Keep things short. If a field contains "Description" it should be no more than 14 words. For "descriptionName" do not use title case."""

PANDADOC_SYSTEM_PROMPT = "You are a helpful, intelligent writing assistant."

PANDADOC_USER_PROMPT = """Your task is to generate a proposal using input data from a sales call.
This proposal should be highly customized, specific, and high-quality.

Context: we are an automation/no-code agency that develops systems revolving around growth, revenue ops, etc.

Return ONLY a valid JSON object with exactly these keys:

{
  "proposalTitle": "",
  "descriptionName": "",
  "problemTitle": "",
  "oneParagraphProblemSummary": "",
  "solutionTitle": "",
  "solutionText": "",
  "scopeOne": "",
  "scopeTwo": "",
  "scopeThree": "",
  "scopeFour": "",
  "scopeFive": "",
  "timelineOne": "",
  "timelineTwo": "",
  "timelineThree": "",
  "timelineFour": ""
}

Rules:
1. Use a spartan, casual tone of voice.
2. Be to-the-point but professional -- assume you're writing to a sophisticated audience.
3. All fields must be filled out.
4. For oneParagraphProblemSummary and solutionText, number the responses (usually 3, inside the string)."""

FEW_SHOT_INPUT = json.dumps({
    "companyName": "1SecondCopy",
    "problem": "they can't generate leads. everything is referral based rn.",
    "solution": "cold email lead gen system, client reactivation system, and best in class sales training for closing",
    "scope": "1k/day cold email infra, 30k email leads, 4 weekly zoom sessions for sales training",
    "currentDate": "Feb 4 2025",
    "howSoon": "two months",
    "depositCost": "$1,845"
})

SLIDES_FEW_SHOT_OUTPUT = json.dumps({
    "proposalTitle": "Lead Gen System for 1SecondCopy",
    "descriptionName": "a simple, scalable lead generation system built to help grow your content efforts & connect you with the right people.",
    "oneParagraphProblemSummary": "Right now, 1SecondCopy is struggling with an inability to generate qualified leads. The majority of your new clients are referral-based, which, while always nice to have, is not scalable nor is it reliable.",
    "solutionHeadingOne": "Cold Outbound Lead Gen",
    "solutionDescriptionOne": "We'll put in place a robust cold-email-based system using best practices.",
    "solutionHeadingTwo": "Client Reactivation System",
    "solutionDescriptionTwo": "We'll build a simple, but high-ROI reactivation system for pre-existing clients.",
    "solutionHeadingThree": "Best-In-Class Sales Training",
    "solutionDescriptionThree": "We'll train your team with world-class setting & closing mechanisms.",
    "shortScopeTitleOne": "Cold email infrastructure sending ~1K emails/day",
    "shortScopeTitleTwo": "30K high-quality scraped email leads (included)",
    "shortScopeTitleThree": "Four weekly one-hour sales training sessions over Zoom",
    "shortScopeDescriptionOne": "12 domains, 36 mailboxes, DNS optimization, and warmups included.",
    "shortScopeDescriptionTwo": "30,000 leads in your target market, delivered by CSV.",
    "shortScopeDescriptionThree": "We'll take your sales team from 0 to 1.",
    "milestoneOneDay": "February 8th, 2025",
    "milestoneTwoDay": "February 28th, 2025",
    "milestoneThreeDay": "March 10th, 2025",
    "milestoneFourDay": "March 17th-April 1st, 2025",
    "milestoneDescriptionOne": "Cold email system done & ready for warmup.",
    "milestoneDescriptionTwo": "Cold email system fully warmed up & operational.",
    "milestoneDescriptionThree": "10,000 outbound emails sent; analysis & training #1.",
    "milestoneDescriptionFour": "One sales training per week alongside iteration & handoff."
})

PANDADOC_FEW_SHOT_OUTPUT = json.dumps({
    "proposalTitle": "Lead Gen System for 1SecondCopy",
    "descriptionName": "a simple, scalable lead gen system to connect you with the right people.",
    "problemTitle": "Inability to generate leads",
    "oneParagraphProblemSummary": "1. An inability to generate qualified leads.\nThe majority of your clients are referral-based -- not scalable.\n\n2. No standardized follow-up mechanism.\nWithout a follow-up system you're leaving money on the table.",
    "solutionTitle": "Sales & Lead Generation Solutions",
    "solutionText": "1. Cold Outbound Lead Gen\nA robust cold-email system using best practices.\n\n2. Client Reactivation System\nA simple, high-ROI reactivation flow for dormant clients.\n\n3. Best-In-Class Sales Training\nWorld-class setting & closing mechanisms for your team.",
    "scopeOne": "Cold email infrastructure sending ~1K emails/day.",
    "scopeTwo": "30K high-quality scraped leads in your target market.",
    "scopeThree": "Four weekly one-hour sales training sessions over Zoom.",
    "scopeFour": "Documentation so you can manage and update the system yourself.",
    "scopeFive": "One two-hour team onboarding session.",
    "timelineOne": "Cold email system done & ready for warmup: February 8th, 2025",
    "timelineTwo": "Cold email system fully warmed up & operational: February 28th, 2025",
    "timelineThree": "10,000 outbound emails sent; analysis & training #1: March 10th, 2025",
    "timelineFour": "One training per week + iteration & handoff: March 17th-April 1st, 2025"
})


def call_openai(row: dict, mode: str) -> dict:
    """Call OpenAI GPT-4o and return parsed proposal JSON."""
    import urllib.request

    api_key = os.environ["OPENAI_API_KEY"]
    today = date.today().strftime("%b %-d %Y")

    user_input = json.dumps({
        "companyName": row.get("Company Name", ""),
        "problem": row.get("Problem", ""),
        "solution": row.get("Solution", ""),
        "scope": row.get("Scope", ""),
        "currentDate": today,
        "howSoon": row.get("How soon?", ""),
        "depositCost": row.get("Cost", "")
    })

    if mode == "pandadoc":
        system_prompt = PANDADOC_SYSTEM_PROMPT
        user_prompt = PANDADOC_USER_PROMPT
        few_shot_out = PANDADOC_FEW_SHOT_OUTPUT
    else:
        system_prompt = SLIDES_SYSTEM_PROMPT
        user_prompt = SLIDES_USER_PROMPT
        few_shot_out = SLIDES_FEW_SHOT_OUTPUT

    payload = {
        "model": "gpt-4o",
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
            {"role": "user", "content": FEW_SHOT_INPUT},
            {"role": "assistant", "content": few_shot_out},
            {"role": "user", "content": user_input}
        ]
    }

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = json.loads(resp.read())

    content = data["choices"][0]["message"]["content"]
    return json.loads(content)


# ---------------------------------------------------------------------------
# Slides pipeline helpers
# ---------------------------------------------------------------------------

def slides_copy_template(proposal_title: str) -> str:
    """Copy the master Slides template and return the new presentation ID."""
    from googleapiclient.discovery import build
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"],
        scopes=["https://www.googleapis.com/auth/drive"]
    )
    drive = build("drive", "v3", credentials=creds)
    template_id = os.environ["GOOGLE_SLIDES_TEMPLATE_ID"]
    result = drive.files().copy(
        fileId=template_id,
        body={"name": proposal_title}
    ).execute()
    return result["id"]


def slides_replace_text(presentation_id: str, fields: dict, cost: str):
    """Replace all {{placeholder}} tokens in the copied presentation."""
    from googleapiclient.discovery import build
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"],
        scopes=["https://www.googleapis.com/auth/presentations"]
    )
    slides = build("slides", "v1", credentials=creds)

    replacements = {f"{{{{{k}}}}}": v for k, v in fields.items()}
    replacements["{{cost}}"] = cost

    requests = [
        {
            "replaceAllText": {
                "containsText": {"text": placeholder, "matchCase": True},
                "replaceText": replacement
            }
        }
        for placeholder, replacement in replacements.items()
    ]

    slides.presentations().batchUpdate(
        presentationId=presentation_id,
        body={"requests": requests}
    ).execute()


# ---------------------------------------------------------------------------
# PandaDoc pipeline helpers
# ---------------------------------------------------------------------------

def pandadoc_create_document(row: dict, fields: dict) -> str:
    """Create a PandaDoc document from a template and return document ID."""
    import urllib.request

    api_key = os.environ["PANDADOC_API_KEY"]
    template_uuid = os.environ["PANDADOC_TEMPLATE_UUID"]
    sender_email = os.environ.get("PANDADOC_SENDER_EMAIL", "")
    sender_first = os.environ.get("PANDADOC_SENDER_FIRST", "Nick")
    sender_last = os.environ.get("PANDADOC_SENDER_LAST", "Saraev")
    sender_company = os.environ.get("PANDADOC_SENDER_COMPANY", "LeftClick")

    cost_raw = row.get("Cost", "0").replace("$", "").replace(",", "")
    try:
        cost_num = float(cost_raw)
    except ValueError:
        cost_num = 0.0

    body = {
        "name": fields["proposalTitle"],
        "template_uuid": template_uuid,
        "fields": {"Initials": {"value": "EI"}},
        "tokens": [
            {"name": "Client.Email", "value": row.get("Email", "")},
            {"name": "Sender.Email", "value": sender_email},
            {"name": "Client.Scope1", "value": fields.get("scopeOne", "")},
            {"name": "Client.Scope2", "value": fields.get("scopeTwo", "")},
            {"name": "Client.Scope3", "value": fields.get("scopeThree", "")},
            {"name": "Client.Scope4", "value": fields.get("scopeFour", "")},
            {"name": "Client.Scope5", "value": fields.get("scopeFive", "")},
            {"name": "Client.Company", "value": row.get("Company Name", "")},
            {"name": "Sender.Company", "value": sender_company},
            {"name": "Client.LastName", "value": row.get("Last Name", "")},
            {"name": "Sender.LastName", "value": sender_last},
            {"name": "Client.FirstName", "value": row.get("First Name", "")},
            {"name": "Client.Timeline1", "value": fields.get("timelineOne", "")},
            {"name": "Client.Timeline2", "value": fields.get("timelineTwo", "")},
            {"name": "Client.Timeline3", "value": fields.get("timelineThree", "")},
            {"name": "Client.Timeline4", "value": fields.get("timelineFour", "")},
            {"name": "Sender.FirstName", "value": sender_first},
            {"name": "Client.ProblemText", "value": fields.get("oneParagraphProblemSummary", "")},
            {"name": "Client.ProblemTitle", "value": fields.get("problemTitle", "")},
            {"name": "Client.SolutionText", "value": fields.get("solutionText", "")},
            {"name": "Client.ProposalTitle", "value": fields.get("proposalTitle", "")},
            {"name": "Client.SolutionTitle", "value": fields.get("solutionTitle", "")}
        ],
        "metadata": {},
        "recipients": [
            {"email": row.get("Email", ""), "role": "Client"},
            {
                "email": sender_email,
                "company": sender_company,
                "last_name": sender_last,
                "first_name": sender_first,
                "role": "Sender"
            }
        ],
        "pricing_tables": [
            {
                "name": "Pricing Table 1",
                "options": {"currency": "USD"},
                "sections": [
                    {
                        "rows": [
                            {
                                "data": {
                                    "qty": 1,
                                    "name": fields["proposalTitle"],
                                    "price": cost_num
                                },
                                "options": {
                                    "optional": False,
                                    "qty_editable": False,
                                    "optional_selected": False
                                }
                            }
                        ],
                        "title": "Pricing Section",
                        "default": True
                    }
                ]
            }
        ]
    }

    req = urllib.request.Request(
        "https://api.pandadoc.com/public/v1/documents/",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"API-Key {api_key}",
            "Content-Type": "application/json",
            "accept": "application/json"
        }
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        result = json.loads(resp.read())

    return result["id"]


# ---------------------------------------------------------------------------
# Gmail helper
# ---------------------------------------------------------------------------

def send_email_gmail(to_email: str, presentation_url: str):
    """Send the proposal email via the Gmail skill script."""
    import subprocess
    sender = os.environ.get("GMAIL_SENDER_EMAIL", "nick@leftclick.ai")
    # Determine which account flag to use
    account_map = {
        "nick@leftclick.ai": "leftclick",
        "nick@nicksaraev.com": "nicksaraev",
        "nickolassaraev@gmail.com": "personal"
    }
    account = account_map.get(sender, "leftclick")

    body = (
        f"Hey,\n\n"
        "Thanks for the great call earlier. I had a moment after our chat to put together "
        "a detailed proposal for you -- please take a look at your earliest convenience and "
        "let me know your thoughts.\n\n"
        f"You'll find it here: {presentation_url}\n\n"
        "If you have any questions, just shout. I've also sent over an invoice for the project "
        "(just to keep things convenient) and can get started anytime that's sorted.\n\n"
        "Thanks,\nNick"
    )

    gmail_script = os.path.join(ROOT_DIR, "..", "..", "..", "..", "..", ".claude", "skills", "gmail", "gmail_unified.py")
    gmail_script = os.path.abspath(gmail_script)

    # Fall back to the workspace root path if the above doesn't resolve
    if not os.path.exists(gmail_script):
        # Try relative to common business workspace location
        gmail_script = os.path.expanduser("~/.claude/skills/gmail/gmail_unified.py")
        if not os.path.exists(gmail_script):
            print(f"  [WARN] gmail_unified.py not found; skipping send to {to_email}")
            return

    subprocess.run([
        "python3", gmail_script,
        "--send",
        "--to", to_email,
        "--subject", "Re: Proposal for LeftClick",
        "--body", body,
        "--account", account
    ], check=True)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate AI proposals from CSV leads")
    parser.add_argument("--mode", choices=["slides", "pandadoc", "draft"], default="draft",
                        help="slides = Google Slides + Gmail; pandadoc = PandaDoc + Gmail; draft = CSV only")
    parser.add_argument("--input", default=os.path.join(ROOT_DIR, "data", "input.csv"))
    parser.add_argument("--output", default=os.path.join(ROOT_DIR, "data", "output.csv"))
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Add at least one lead and re-run.")
        sys.exit(0)

    print(f"Processing {len(rows)} lead(s) in [{args.mode}] mode...")
    output_rows = []

    for i, row in enumerate(rows, 1):
        company = row.get("Company Name", f"Row {i}")
        print(f"  [{i}/{len(rows)}] {company} -- generating proposal...")

        fields = call_openai(row, args.mode)

        result_row = {**row, **{f"ai_{k}": v for k, v in fields.items()}, "status": "draft"}

        if args.mode == "slides":
            print(f"    Copying Slides template...")
            pres_id = slides_copy_template(fields["proposalTitle"])
            slides_replace_text(pres_id, fields, row.get("Cost", ""))
            url = f"https://docs.google.com/presentation/d/{pres_id}/edit"
            result_row["proposal_url"] = url
            result_row["status"] = "slides_created"
            print(f"    Emailing {row.get('Email', '')}...")
            send_email_gmail(row.get("Email", ""), url)
            result_row["status"] = "sent"

        elif args.mode == "pandadoc":
            print(f"    Creating PandaDoc document...")
            doc_id = pandadoc_create_document(row, fields)
            url = f"https://app.pandadoc.com/a/#/documents/{doc_id}"
            result_row["proposal_url"] = url
            result_row["status"] = "pandadoc_created"
            print(f"    Emailing {row.get('Email', '')}...")
            send_email_gmail(row.get("Email", ""), url)
            result_row["status"] = "sent"

        output_rows.append(result_row)
        # Small pause to avoid rate limits on consecutive leads
        if i < len(rows):
            time.sleep(1)

    write_rows(output_rows, args.output)
    print(f"\nDone. Results written to {args.output}")


if __name__ == "__main__":
    main()
