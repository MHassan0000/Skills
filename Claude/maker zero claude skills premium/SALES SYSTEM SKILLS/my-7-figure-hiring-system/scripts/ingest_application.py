#!/usr/bin/env python3
"""
ingest_application.py
Workflow 1: Poll Typeform for new sales-hiring form responses, then create a
ClickUp task for each new applicant.

ENV vars required:
  TYPEFORM_API_TOKEN   — Typeform Personal Access Token
  TYPEFORM_FORM_ID     — e.g. tOLIVk8u
  CLICKUP_API_TOKEN    — ClickUp API token
  CLICKUP_LIST_ID      — ClickUp list to create tasks in (default: 901701862775)
  CLICKUP_ASSIGNEE_ID  — ClickUp user ID to assign tasks to (default: 26314840)

Optional (custom-field IDs — override if your ClickUp list differs):
  CLICKUP_CF_FIRST_NAME  — default: 4d9de377-6b69-4f9e-9e9c-7ae432cfa989
  CLICKUP_CF_LAST_NAME   — default: 08dbf845-3063-497a-a939-964b5590e676
  CLICKUP_CF_EMAIL       — default: 117cbb6a-4d56-48e0-beb3-ed316546ba12

Usage:
  python3 scripts/ingest_application.py [--dry-run]

The script reads data/input.csv (or the path set via --input) to track which
Typeform response tokens have already been processed. New ones are created in
ClickUp and appended to data/output.csv.
"""

import argparse, os, sys, time, json
import urllib.request, urllib.error

# Bring io_store into path regardless of working directory
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

TYPEFORM_BASE = "https://api.typeform.com"
CLICKUP_BASE  = "https://api.clickup.com/api/v2"

# Typeform answer field IDs (from the original Make scenario mapper)
TF_FIRST_NAME   = "408e187d-893a-4506-8a6a-436f7d83fda7"
TF_LAST_NAME    = "b10d2cd6-ce5f-4290-8691-1176ef04bddc"
TF_EMAIL        = "aca86334-5ecd-4b95-ba99-ce081ffe17d9"
TF_LOOM_URL     = "01HQDQ4CGZN8C8CGPYSZFQ7K7T"
TF_SOLD_5K      = "b73bb823-430f-4b08-be96-da4dbbda4196"


def _get(url, token):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def _post(url, token, payload):
    # ClickUp personal API tokens must be sent WITHOUT "Bearer" prefix.
    # See https://developer.clickup.com/docs/authentication
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        url, data=data,
        headers={"Authorization": token, "Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def fetch_typeform_responses(form_id, token, limit=10):
    url = f"{TYPEFORM_BASE}/forms/{form_id}/responses?page_size={limit}&sort=submitted_at,desc"
    return _get(url, token).get("items", [])


def extract_answer(answers, field_id):
    for a in answers:
        if a.get("field", {}).get("id") == field_id or a.get("field", {}).get("ref") == field_id:
            for key in ("text", "email", "url", "boolean", "number", "long_text", "short_text", "phone_number"):
                if key in a:
                    return str(a[key])
            if "choice" in a:
                return a["choice"].get("label", "")
    return ""


def create_clickup_task(candidate, dry_run=False):
    list_id     = os.environ.get("CLICKUP_LIST_ID", "901701862775")
    assignee_id = int(os.environ.get("CLICKUP_ASSIGNEE_ID", "26314840"))
    cf_first    = os.environ.get("CLICKUP_CF_FIRST_NAME", "4d9de377-6b69-4f9e-9e9c-7ae432cfa989")
    cf_last     = os.environ.get("CLICKUP_CF_LAST_NAME",  "08dbf845-3063-497a-a939-964b5590e676")
    cf_email    = os.environ.get("CLICKUP_CF_EMAIL",      "117cbb6a-4d56-48e0-beb3-ed316546ba12")
    token       = os.environ["CLICKUP_API_TOKEN"]

    payload = {
        "name": f"{candidate['first_name']} {candidate['last_name']}",
        "assignees": [assignee_id],
        "notify_all": False,
        "custom_fields": [
            {"id": cf_first,  "value": candidate["first_name"]},
            {"id": cf_last,   "value": candidate["last_name"]},
            {"id": cf_email,  "value": candidate["email"]},
        ]
    }

    if dry_run:
        print(f"  [DRY RUN] Would create task: {payload['name']}")
        return {"id": "DRY_RUN"}

    result = _post(f"{CLICKUP_BASE}/list/{list_id}/task", token, payload)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input",   default="data/input.csv",  help="Processed-tokens ledger CSV")
    parser.add_argument("--output",  default="data/output.csv", help="Results CSV")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    tf_token  = os.environ.get("TYPEFORM_API_TOKEN")
    form_id   = os.environ.get("TYPEFORM_FORM_ID", "tOLIVk8u")
    cu_token  = os.environ.get("CLICKUP_API_TOKEN")

    if not tf_token or not cu_token:
        sys.exit("ERROR: TYPEFORM_API_TOKEN and CLICKUP_API_TOKEN must be set.")

    # Load already-processed tokens so we don't double-create
    processed = {r["token"] for r in read_rows(args.input) if r.get("token")}

    print(f"Fetching Typeform responses from form {form_id}...")
    time.sleep(2)  # mirror the original 2-second sleep node
    responses = fetch_typeform_responses(form_id, tf_token)

    new_results = []
    for resp in responses:
        token_id = resp.get("token", "")
        if token_id in processed:
            continue

        answers  = resp.get("answers", [])
        candidate = {
            "token":      token_id,
            "submitted_at": resp.get("submitted_at", ""),
            "first_name": extract_answer(answers, TF_FIRST_NAME),
            "last_name":  extract_answer(answers, TF_LAST_NAME),
            "email":      extract_answer(answers, TF_EMAIL),
            "loom_url":   extract_answer(answers, TF_LOOM_URL),
            "sold_5k":    extract_answer(answers, TF_SOLD_5K),
        }

        print(f"Creating task for: {candidate['first_name']} {candidate['last_name']} ({candidate['email']})")
        result = create_clickup_task(candidate, dry_run=args.dry_run)
        candidate["clickup_task_id"] = result.get("id", "")
        candidate["status"] = "created"
        new_results.append(candidate)
        processed.add(token_id)

    if new_results:
        # Merge with existing output rows
        existing = read_rows(args.output) if os.path.exists(args.output) else []
        write_rows(existing + new_results, args.output)
        print(f"Done. {len(new_results)} new task(s) created. Output: {args.output}")
    else:
        print("No new responses to process.")


if __name__ == "__main__":
    main()
