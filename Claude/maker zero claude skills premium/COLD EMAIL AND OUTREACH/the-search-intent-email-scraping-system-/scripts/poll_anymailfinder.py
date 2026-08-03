#!/usr/bin/env python3
"""
Re-enrichment script for rows missing email data.

NOTE: Anymailfinder v5.1 API is synchronous — results come back directly in the
POST response from scrape_and_filter.py.  There is no separate polling step.

This script is a fallback: it scans input.csv for rows that have a companyWebsite
but no email (e.g. if the phase-1 Anymailfinder call failed) and re-submits them.

Usage:
  python3 scripts/poll_anymailfinder.py --db-path data/input.csv
"""
import argparse
import os
import sys
import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

ANYMAILFINDER_API_KEY = os.environ["ANYMAILFINDER_API_KEY"]


def enrich_domain(domain: str) -> dict:
    """
    Submit to Anymailfinder v5.1 (synchronous).
    Ref: https://anymailfinder.com/api

    Response fields: email, email_status, person_full_name, person_job_title,
                     person_linkedin_url, credits_charged.
    """
    headers = {
        "Authorization": f"Bearer {ANYMAILFINDER_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "decision_maker_category": ["ceo"],   # v5.1 requires an array
        "domain": domain,
    }
    resp = requests.post(
        "https://api.anymailfinder.com/v5.1/find-email/decision-maker",
        headers=headers,
        json=payload,
        timeout=30,
    )
    if resp.status_code == 404:
        return {}
    resp.raise_for_status()
    return resp.json()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-path", default="data/input.csv")
    args = parser.parse_args()

    rows = read_rows(args.db_path)
    if not rows:
        print("No rows found. Run scrape_and_filter.py first.")
        return

    # Find rows with a domain but no email yet
    to_enrich = [
        (i, r) for i, r in enumerate(rows)
        if (r.get("companyWebsite") or "").strip()
        and not (r.get("email") or "").strip()
    ]

    if not to_enrich:
        print("All rows already have emails (or no domain to enrich). Nothing to do.")
        return

    print(f"Re-enriching {len(to_enrich)} rows via Anymailfinder v5.1 (synchronous)...")
    enriched = 0

    for idx, row in to_enrich:
        domain = (row.get("companyWebsite") or "").strip()
        company = (row.get("companyName") or "").strip()
        print(f"  {company} ({domain})")
        try:
            result = enrich_domain(domain)
            email = result.get("email", "")
            if email:
                rows[idx]["personFullName"] = result.get("person_full_name", "")
                rows[idx]["email"] = email
                rows[idx]["jobTitle"] = result.get("person_job_title", "")
                rows[idx]["linkedInUrl"] = result.get("person_linkedin_url", "")
                print(f"    Found: {email}")
                enriched += 1
            else:
                print(f"    No email found")
        except Exception as e:
            print(f"    Error: {e}")

    write_rows(rows, args.db_path)
    print(f"\nDone. Enriched {enriched}/{len(to_enrich)} rows. Updated {args.db_path}")


if __name__ == "__main__":
    main()
