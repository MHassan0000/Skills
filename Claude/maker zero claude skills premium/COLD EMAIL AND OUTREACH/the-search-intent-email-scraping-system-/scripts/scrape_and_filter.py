#!/usr/bin/env python3
"""
Phase 1: Fetch Apify dataset, filter/deduplicate, classify with GPT-4o-mini,
submit qualifying companies to Anymailfinder for async email enrichment,
and write new rows to the local CSV database.

Usage:
  python3 scripts/scrape_and_filter.py \
    --dataset-id <APIFY_DATASET_ID> \
    --db-path data/input.csv \
    [--anymailfinder-webhook-url <url>]  # optional; omit to use polling mode
"""
import argparse
import json
import os
import sys
import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

APIFY_API_TOKEN = os.environ["APIFY_API_TOKEN"]
ANYMAILFINDER_API_KEY = os.environ["ANYMAILFINDER_API_KEY"]
OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]


# ---------------------------------------------------------------------------
# Apify helpers
# ---------------------------------------------------------------------------

def fetch_apify_dataset(dataset_id: str, limit: int = 100) -> list[dict]:
    """Fetch clean JSON items from an Apify dataset."""
    url = f"https://api.apify.com/v2/datasets/{dataset_id}/items"
    params = {
        "token": APIFY_API_TOKEN,
        "clean": "true",
        "format": "json",
        "limit": limit,
        "offset": 0,
    }
    resp = requests.get(url, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Filter helpers (mirrors Make "Job OK?" conditions)
# ---------------------------------------------------------------------------

def job_passes_hard_filter(job: dict) -> bool:
    """
    Replicates the Make filter conditions:
    - companyWebsite exists
    - companyWebsite does not contain 'https://careers.linkedin.com' (case-insensitive)
    - companyEmployeesCount < 150
    """
    website = job.get("companyWebsite") or ""
    if not website:
        return False
    if "careers.linkedin.com" in website.lower():
        return False
    try:
        count = int(job.get("companyEmployeesCount") or 0)
    except (ValueError, TypeError):
        return False
    if count >= 150:
        return False
    return True


def is_new_company(job: dict, existing_company_names: set) -> bool:
    """Return True if companyName is not already in the database."""
    return job.get("companyName", "").strip() not in existing_company_names


# ---------------------------------------------------------------------------
# GPT-4o-mini job relevance classifier
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = "You are a helpful, intelligent job filtering assistant."

USER_PROMPT_TEMPLATE = """\
We are a recruitment company filtering for small to midsized sales development executive roles.

Your task is to take as input a job post title & the first few words of its description and determine whether or not it is relevant to us.

Rules:
- Allow jobs for lead generation and sales development roles.
- Disallow large directorial positions, "head of" positions, etc.

Return your answer in JSON using this format:

{"verdict":"true or false"} """


def classify_job(title: str, description_text: str) -> bool:
    """Call GPT-4o-mini to determine if a job is relevant. Returns True if relevant."""
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)

    user_content = json.dumps({
        "jobTitle": title,
        "jobDescription": description_text[:200],
    })

    response = client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=1,
        max_tokens=64,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT_TEMPLATE},
            {"role": "user", "content": user_content},
        ],
    )
    result = json.loads(response.choices[0].message.content)
    verdict = str(result.get("verdict", "false")).lower()
    return verdict == "true"


# ---------------------------------------------------------------------------
# Anymailfinder submission
# ---------------------------------------------------------------------------

def submit_to_anymailfinder(domain: str) -> dict:
    """
    POST to Anymailfinder v5.1 decision-maker endpoint (synchronous).
    Returns the result dict directly — v5.1 is synchronous, no polling needed.

    Response fields: email, email_status, person_full_name, person_job_title,
                     person_linkedin_url, credits_charged.
    Ref: https://anymailfinder.com/api
    """
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {ANYMAILFINDER_API_KEY}",
    }
    payload = {
        "decision_maker_category": ["ceo"],  # v5.1 requires an array
        "domain": domain,
    }
    resp = requests.post(
        "https://api.anymailfinder.com/v5.1/find-email/decision-maker",
        headers=headers,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--db-path", default="data/input.csv")
    args = parser.parse_args()

    print(f"Fetching Apify dataset {args.dataset_id}...")
    jobs = fetch_apify_dataset(args.dataset_id)
    print(f"  Got {len(jobs)} jobs")

    existing_rows = read_rows(args.db_path)
    existing_company_names = {r.get("companyName", "").strip() for r in existing_rows}
    print(f"  Existing DB rows: {len(existing_rows)}")

    # v5.1 API is synchronous — no pending file needed; results come back in the POST response
    new_rows = list(existing_rows)
    submitted = 0

    for job in jobs:
        if not job_passes_hard_filter(job):
            continue
        if not is_new_company(job, existing_company_names):
            print(f"  SKIP (duplicate): {job.get('companyName')}")
            continue

        title = job.get("title", "")
        description = job.get("descriptionText", "")
        relevant = classify_job(title, description)
        if not relevant:
            print(f"  SKIP (irrelevant): {title} @ {job.get('companyName')}")
            continue

        # Build the new row with all available fields
        row = {
            "id": job.get("id", ""),
            "trackingId": job.get("trackingId", ""),
            "refId": job.get("refId", ""),
            "link": job.get("link", ""),
            "title": title,
            "companyName": job.get("companyName", ""),
            "companyLinkedinUrl": job.get("companyLinkedinUrl", ""),
            "companyLogo": job.get("companyLogo", ""),
            "location": job.get("location", ""),
            "salaryInfo": ", ".join(job.get("salaryInfo", []) or []),
            "postedAt": job.get("postedAt", ""),
            "benefits": ", ".join(job.get("benefits", []) or []),
            "descriptionText": description,
            "applicantsCount": job.get("applicantsCount", ""),
            "applyUrl": job.get("applyUrl", ""),
            "seniorityLevel": job.get("seniorityLevel", ""),
            "employmentType": job.get("employmentType", ""),
            "jobFunction": job.get("jobFunction", ""),
            "industries": job.get("industries", ""),
            "inputUrl": job.get("inputUrl", ""),
            "companyDescription": job.get("companyDescription", ""),
            "companyAddress": (
                f"{job.get('companyAddress', {}).get('streetAddress', '')} "
                f"{job.get('companyAddress', {}).get('addressLocality', '')} "
                f"{job.get('companyAddress', {}).get('addressRegion', '')} "
                f"{job.get('companyAddress', {}).get('postalCode', '')} "
                f"{job.get('companyAddress', {}).get('addressCountry', '')}"
            ).strip(),
            "companyWebsite": job.get("companyWebsite", ""),
            "companySlogan": job.get("companySlogan", ""),
            "companyEmployeesCount": job.get("companyEmployeesCount", ""),
            # Enrichment fields (filled by phase 2)
            "personFullName": "",
            "email": "",
            "jobTitle": "",
            "linkedInUrl": "",
            "icebreaker": "",
            "addedToCampaign": "",
        }

        # Submit to Anymailfinder v5.1 (synchronous — result comes back immediately)
        domain = job.get("companyWebsite", "")
        print(f"  SUBMIT: {job.get('companyName')} ({domain})")
        try:
            result = submit_to_anymailfinder(domain=domain)
            email = result.get("email", "")
            if email:
                row["personFullName"] = result.get("person_full_name", "")
                row["email"] = email
                row["jobTitle"] = result.get("person_job_title", "")
                row["linkedInUrl"] = result.get("person_linkedin_url", "")
                print(f"    Email found: {email}")
            else:
                print(f"    No email found for {domain}")
            submitted += 1
        except Exception as e:
            print(f"    Anymailfinder error: {e}")

        row_index = len(new_rows)
        new_rows.append(row)
        existing_company_names.add(job.get("companyName", "").strip())

    write_rows(new_rows, args.db_path)

    added_count = len(new_rows) - len(existing_rows)
    print(f"\nDone. Added {added_count} new rows. Submitted {submitted} to Anymailfinder (v5.1 sync).")
    print(f"Enrichment data written inline — run enrich_and_send.py next for icebreakers + Instantly.")


if __name__ == "__main__":
    main()
