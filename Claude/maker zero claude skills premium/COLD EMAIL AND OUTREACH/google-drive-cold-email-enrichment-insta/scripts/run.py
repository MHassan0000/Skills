#!/usr/bin/env python3
"""
Google Drive -> Cold Email Enrichment -> Instantly
Converted from Make.com two-scenario flow.

Flow:
  1. Read LinkedIn leads from CSV (or Google Sheets)
  2. Clean full name via GPT-3.5 (remove emojis, fix caps)
  3. Sanitize text fields (escape newlines/quotes)
  4. Find email via Anymailfinder v5 sync POST
  5. Generate personalized icebreaker via GPT-4-turbo
  6. Write enriched rows to output CSV
  7. Optionally push leads to Instantly campaign
"""

import argparse
import json
import os
import sys
import time
import csv
import re

import requests

# Load .env if present (simple key=value parser, no dotenv dep required)
def _load_env():
    env_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "..", ".env")
    if os.path.exists(env_path):
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, _, v = line.partition("=")
                    os.environ.setdefault(k.strip(), v.strip())

_load_env()

# Add parent scripts dir to path so io_store is importable
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


# ---------------------------------------------------------------------------
# Step 1: Name cleaner (GPT-3.5) — mirrors Make node Flow1:6
# ---------------------------------------------------------------------------
NAME_SYSTEM = "You are a helpful, intelligent writing assistant."
NAME_FEW_SHOTS = [
    ("SHELDON BENSON", "Sheldon Benson"),
    ("Julien Paredes 🐸", "Julien Paredes"),
    ("Daniel Uribe, MBA 🧬🔗🔐", "Daniel Uribe"),
    ("👨‍💻 Vitalii Ignis", "Vitalii Ignis"),
]

def clean_name(raw_name: str) -> str:
    """Remove emojis, credentials suffixes, fix capitalization."""
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set")

    messages = [
        {"role": "system", "content": NAME_SYSTEM},
        {"role": "user", "content": "Format the name so it's proper. Remove emojis if present and fix capitalization."},
    ]
    for user_msg, asst_msg in NAME_FEW_SHOTS:
        messages.append({"role": "user", "content": user_msg})
        messages.append({"role": "assistant", "content": asst_msg})
    messages.append({"role": "user", "content": raw_name})

    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": "gpt-3.5-turbo", "messages": messages, "max_tokens": 100, "temperature": 1},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


# ---------------------------------------------------------------------------
# Step 2: Field sanitizer — mirrors Make node Flow1:5
# ---------------------------------------------------------------------------
def sanitize_fields(row: dict) -> dict:
    """Replace newlines and double-quotes in key text fields."""
    text_fields = ["fullName", "companyName", "title", "summary", "titleDescription",
                   "companyLocation", "location"]
    out = dict(row)
    for field in text_fields:
        val = out.get(field, "") or ""
        val = val.replace("\n", " ").replace("\r", " ").replace('"', "'")
        out[field] = val.strip()
    return out


# ---------------------------------------------------------------------------
# Step 3: Email finder — mirrors Make node Flow1:3 (sync, no webhook)
# ---------------------------------------------------------------------------
def find_email(row: dict) -> dict:
    """
    POST to Anymailfinder v5 sync endpoint.
    Returns dict with keys: email, status (found/not_found/searching), plus raw response.
    Omit X-Webhook-Url to get a synchronous response.
    """
    api_key = os.environ.get("ANYMAILFINDER_API_KEY", "")
    if not api_key:
        raise EnvironmentError("ANYMAILFINDER_API_KEY not set")

    full_name = row.get("clean_name") or row.get("fullName", "")
    parts = full_name.split(" ", 1)
    payload = {
        "full_name": full_name,
        "first_name": parts[0] if parts else "",
        "last_name": parts[1] if len(parts) > 1 else "",
        "company_name": row.get("companyName", ""),
    }
    resp = requests.post(
        "https://api.anymailfinder.com/v5.1/find-email/person",
        headers={"Authorization": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    # Anymailfinder returns: {"results": {"email": "...", "status": "found"}, "input": {...}}
    results = data.get("results") or {}
    return {
        "email": results.get("email", ""),
        "email_status": results.get("status", "unknown"),
    }


# ---------------------------------------------------------------------------
# Step 4: Icebreaker generator (GPT-4-turbo) — mirrors Make node Flow2:2
# ---------------------------------------------------------------------------
ICEBREAKER_SYSTEM = "You are a helpful, intelligent writing assistant."
ICEBREAKER_USER_PROMPT = (
    'Write a personalized icebreaker to be used in a cold email. '
    'Use the provided LinkedIn profile as information. '
    'Be succinct, casual, and use a spartan tone of voice. '
    'Respond in JSON only. End with "figured I\'d reach out".'
)

def generate_icebreaker(row: dict) -> str:
    """Generate a personalized icebreaker sentence via GPT-4-turbo. Returns plain string."""
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set")

    profile = {
        "fullName": row.get("clean_name") or row.get("fullName", ""),
        "companyName": row.get("companyName", ""),
        "title": row.get("title", ""),
        "summary": row.get("summary", ""),
        "titleDescription": row.get("titleDescription", ""),
        "companyLocation": row.get("companyLocation", ""),
        "personLocation": row.get("location", ""),
    }

    messages = [
        {"role": "system", "content": ICEBREAKER_SYSTEM},
        {"role": "user", "content": ICEBREAKER_USER_PROMPT},
        {"role": "user", "content": json.dumps(profile)},
    ]

    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": "gpt-4-turbo", "messages": messages, "max_tokens": 300, "temperature": 1},
        timeout=60,
    )
    resp.raise_for_status()
    raw = resp.json()["choices"][0]["message"]["content"].strip()

    # Parse JSON response: {"icebreaker": "..."}
    try:
        parsed = json.loads(raw)
        return parsed.get("icebreaker", raw)
    except json.JSONDecodeError:
        # GPT sometimes wraps in markdown code fences
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group())
                return parsed.get("icebreaker", raw)
            except Exception:
                pass
        return raw


# ---------------------------------------------------------------------------
# Step 5: Instantly push — mirrors Make node Flow2:4
# ---------------------------------------------------------------------------
def push_to_instantly(row: dict) -> bool:
    """Add a single lead to an Instantly campaign. Returns True on success."""
    api_key = os.environ.get("INSTANTLY_API_KEY", "")
    campaign_id = os.environ.get("INSTANTLY_CAMPAIGN_ID", "")
    if not api_key or not campaign_id:
        raise EnvironmentError("INSTANTLY_API_KEY and INSTANTLY_CAMPAIGN_ID must both be set")

    name = row.get("clean_name") or row.get("fullName", "")
    parts = name.split(" ", 1)
    first = parts[0] if parts else ""
    last = parts[1] if len(parts) > 1 else ""

    payload = {
        "campaign_id": campaign_id,
        "leads": [
            {
                "email": row.get("email", ""),
                "first_name": first,
                "last_name": last,
                "company_name": row.get("companyName", ""),
                "custom_variables": {
                    "icebreaker": row.get("icebreaker", ""),
                },
            }
        ],
    }
    resp = requests.post(
        "https://api.instantly.ai/api/v2/leads/add",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return True


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------
def run(input_path, output_path, no_email_path, push_instantly, max_rows):
    rows = read_rows(input_path)
    if not rows:
        print(f"No rows found in {input_path}. Exiting.")
        return

    if max_rows:
        rows = rows[:max_rows]

    print(f"Processing {len(rows)} leads...")

    enriched = []
    no_email = []

    for i, row in enumerate(rows, 1):
        print(f"  [{i}/{len(rows)}] {row.get('fullName', '(no name)')}")
        out = dict(row)

        # Step 1: Clean name
        try:
            out["clean_name"] = clean_name(row.get("fullName", ""))
        except Exception as e:
            print(f"    name clean failed: {e}")
            out["clean_name"] = row.get("fullName", "")

        # Step 2: Sanitize fields
        out = sanitize_fields(out)

        # Step 3: Find email
        try:
            email_result = find_email(out)
            out["email"] = email_result["email"]
            out["email_status"] = email_result["email_status"]
        except Exception as e:
            print(f"    email find failed: {e}")
            out["email"] = ""
            out["email_status"] = "error"

        if not out.get("email"):
            out["icebreaker"] = ""
            out["instantly_pushed"] = "no_email"
            no_email.append(out)
            print(f"    no email found — skipping icebreaker")
            continue

        # Step 4: Generate icebreaker
        try:
            out["icebreaker"] = generate_icebreaker(out)
        except Exception as e:
            print(f"    icebreaker failed: {e}")
            out["icebreaker"] = ""

        # Step 5: Optionally push to Instantly
        out["instantly_pushed"] = "no"
        if push_instantly and out.get("email"):
            try:
                push_to_instantly(out)
                out["instantly_pushed"] = "yes"
                print(f"    pushed to Instantly")
            except Exception as e:
                print(f"    Instantly push failed: {e}")
                out["instantly_pushed"] = "error"

        enriched.append(out)
        time.sleep(0.5)  # light rate-limit courtesy

    # Write outputs
    if enriched:
        write_rows(enriched, output_path)
        print(f"\nWrote {len(enriched)} enriched leads to {output_path}")
    if no_email:
        write_rows(no_email, no_email_path)
        print(f"Wrote {len(no_email)} no-email leads to {no_email_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Cold email enrichment pipeline")
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    parser.add_argument("--no-email-output", default="data/no_email.csv")
    parser.add_argument("--push-instantly", action="store_true",
                        help="Push enriched leads to Instantly campaign")
    parser.add_argument("--max", type=int, default=None,
                        help="Max number of leads to process")
    args = parser.parse_args()

    run(
        input_path=args.input,
        output_path=args.output,
        no_email_path=args.no_email_output,
        push_instantly=args.push_instantly,
        max_rows=args.max,
    )
