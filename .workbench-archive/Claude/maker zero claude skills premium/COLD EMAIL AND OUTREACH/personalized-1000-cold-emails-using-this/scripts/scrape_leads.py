"""
scrape_leads.py — Step 1: call Apify scraper for each search URL, filter leads,
write data/leads_raw.csv.

Usage:
    python scripts/scrape_leads.py --input data/search_urls.csv --output data/leads_raw.csv
"""
import argparse
import csv
import os
import sys
import requests

# Allow running from the skill root directory
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows

APIFY_ACTOR_ID = "jljBwyyQakqrL1wae"
APIFY_BASE = "https://api.apify.com/v2"


def call_apify(search_url: str, api_token: str, total_records: int = 500) -> list[dict]:
    """Run the Apify scraper synchronously and return all dataset items."""
    endpoint = f"{APIFY_BASE}/acts/{APIFY_ACTOR_ID}/run-sync-get-dataset-items"
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {api_token}",
    }
    payload = {
        "getPersonalEmails": True,
        "getWorkEmails": True,
        "totalRecords": total_records,
        "url": search_url,
    }
    resp = requests.post(endpoint, headers=headers, json=payload, timeout=300)
    resp.raise_for_status()
    return resp.json()


def filter_lead(lead: dict) -> bool:
    """Keep only leads that have both a company website and an email."""
    website = (lead.get("organization") or {}).get("website_url", "")
    email = lead.get("email", "")
    return bool(website) and bool(email)


def flatten_lead(lead: dict) -> dict:
    """Extract the fields we care about into a flat dict."""
    org = lead.get("organization") or {}
    city = lead.get("city") or ""
    country = lead.get("country") or ""
    location = f"{city} {country}".strip()
    return {
        "first_name": lead.get("first_name", ""),
        "last_name": lead.get("last_name", ""),
        "email": lead.get("email", ""),
        "headline": lead.get("headline", ""),
        "location": location,
        "phone_number": lead.get("phone_number", ""),
        "organization_website_url": org.get("website_url", ""),
        "organization_name": org.get("name", ""),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/search_urls.csv")
    parser.add_argument("--output", default="data/leads_raw.csv")
    parser.add_argument("--total-records", type=int, default=500)
    args = parser.parse_args()

    api_token = os.environ.get("APIFY_API_TOKEN")
    if not api_token:
        sys.exit("ERROR: APIFY_API_TOKEN env var not set.")

    search_rows = read_rows(args.input)
    if not search_rows:
        sys.exit(f"ERROR: No rows found in {args.input}. Add at least one URL.")

    all_leads: list[dict] = []
    for row in search_rows:
        url = row.get("URL") or row.get("url", "")
        if not url:
            print(f"  Skipping row with no URL: {row}")
            continue
        print(f"Scraping: {url}")
        try:
            raw = call_apify(url, api_token, args.total_records)
        except Exception as e:
            print(f"  Apify error for {url}: {e}")
            continue

        kept = [flatten_lead(lead) for lead in raw if filter_lead(lead)]
        print(f"  Got {len(raw)} leads, kept {len(kept)} with website+email.")
        all_leads.extend(kept)

    if not all_leads:
        print("No leads to write. Done.")
        return

    # Deduplicate by email
    seen: set[str] = set()
    unique: list[dict] = []
    for lead in all_leads:
        if lead["email"] not in seen:
            seen.add(lead["email"])
            unique.append(lead)
    print(f"Total unique leads: {len(unique)}")

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(unique[0].keys()))
        w.writeheader()
        w.writerows(unique)

    print(f"Written: {args.output}")


if __name__ == "__main__":
    main()
