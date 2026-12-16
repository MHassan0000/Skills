#!/usr/bin/env python3
"""
LinkedIn DM Outreach System
Converts plain-English audience description -> Apollo URL -> Apify scrape -> GPT icebreakers -> CSV
"""
import argparse
import json
import os
import sys
import requests
from dotenv import load_dotenv
from io_store import write_rows

load_dotenv()

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
APIFY_API_KEY = os.environ.get("APIFY_API_KEY", "")
PHANTOMBUSTER_API_KEY = os.environ.get("PHANTOMBUSTER_API_KEY", "")
PHANTOMBUSTER_AGENT_ID = os.environ.get("PHANTOMBUSTER_AGENT_ID", "")


# ---------------------------------------------------------------------------
# Step 1: Generate Apollo search URL from plain-English audience description
# ---------------------------------------------------------------------------

APOLLO_URL_SYSTEM = "You're a helpful, intelligent sales assistant."

APOLLO_URL_USER = """Your task is to take as input a natural language description of a prospect audience, and turn that into an Apollo Search URL.

Here's an example of an Apollo Search URL:

https://app.apollo.io/#/people?personLocations[]=United%20States&sortAscending=false&sortByField=%5Bnone%5D&personTitles[]=owner&personTitles[]=ceo&personTitles[]=founder&personTitles[]=partner&page=1&qKeywords=creative%20agency&organizationNumEmployeesRanges[]=1%2C200

This URL describes a search for people that are
- Located in the United States.
- Hold the titles: Owner, CEO, Founder, or Partner.
- Have a keyword association with "creative agency".

These are the fields you can change:

organizationLocations[], Keywords, personTitles[], and organizationNumEmployeesRanges[]

Do not add or change any other fields. Use the above template

Return your response in JSON using this format:

{"searchUrl":"search url goes here"}"""


def generate_apollo_url(audience: str) -> str:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set")
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "gpt-4o",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": APOLLO_URL_SYSTEM},
                {"role": "user", "content": APOLLO_URL_USER},
                {"role": "user", "content": audience},
            ],
        },
        timeout=60,
    )
    resp.raise_for_status()
    data = json.loads(resp.json()["choices"][0]["message"]["content"])
    return data["searchUrl"]


# ---------------------------------------------------------------------------
# Step 2: Scrape leads via Apify Apollo actor
# ---------------------------------------------------------------------------

APIFY_ACTOR_ID = "jljBwyyQakqrL1wae"


def scrape_apollo_leads(search_url: str, total_records: int = 500) -> list[dict]:
    if not APIFY_API_KEY:
        raise RuntimeError("APIFY_API_KEY not set")
    resp = requests.post(
        f"https://api.apify.com/v2/acts/{APIFY_ACTOR_ID}/run-sync-get-dataset-items",
        headers={
            "Accept": "application/json",
            "Authorization": f"Bearer {APIFY_API_KEY}",
        },
        json={
            "getPersonalEmails": True,
            "getWorkEmails": True,
            "totalRecords": total_records,
            "url": search_url,
        },
        timeout=300,  # sync actor runs can be slow
    )
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Step 3: Generate personalized icebreaker for each lead
# ---------------------------------------------------------------------------

ICEBREAKER_SYSTEM = "You are a helpful, intelligent writing assistant."

ICEBREAKER_INSTRUCTIONS = """Your task is to take as input a bunch of LinkedIn profile information of a user, and then generate a very short, very punchy icebreaker that I can use as a variable in my connection request.

Return your results as a JSON object in this format:

{"icebreaker":"Icebreaker goes here"}

In order to ensure icebreakers are punchy and high-quality, make them follow this template:

Hey {{name}}, loved seeing {{thingAboutThem}}. I'm also into {{plausibleTieIn}}, thought I'd connect.

For {{thingAboutThem}} and {{plausibleTieIn}}, never use the exact information provided in a LinkedIn field. Instead, always paraphrase. This makes it seem human written, instead of just an automated message. Also, make it super short. Don't say stuff like "passionate about turning vision into reality" or anything like that—be extremely laconic and spartan."""

ICEBREAKER_EXAMPLE_INPUT = '{"linkedInFields":"Danielle Morgan, Fort Lauderdale, Founder & CEO at DM Creative Agency, previous experience: Regional Sales Director at Out East Eyewear, Account Director at Radancy"}'
ICEBREAKER_EXAMPLE_OUTPUT = '{"icebreaker": "Hey Danielle, loved seeing your creative agency journey. I\'m also building brands, thought I\'d connect."}'


def personalize_icebreaker(lead: dict) -> str:
    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY not set")

    # Build LinkedIn fields string from lead data
    emp = lead.get("employment_history", [{}])
    current = emp[0] if len(emp) > 0 else {}
    prev1 = emp[1] if len(emp) > 1 else {}
    prev2 = emp[2] if len(emp) > 2 else {}

    li_fields = (
        f"{lead.get('first_name', '')} {lead.get('last_name', '')}, "
        f"{lead.get('city', '')}, "
        f"{lead.get('title', '')} at {current.get('organization_name', '')}"
    )
    if prev1:
        li_fields += f", previous experience: {prev1.get('title', '')} at {prev1.get('organization_name', '')}"
    if prev2:
        li_fields += f", {prev2.get('title', '')} at {prev2.get('organization_name', '')}"

    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "gpt-4o",
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": ICEBREAKER_SYSTEM},
                {"role": "user", "content": ICEBREAKER_INSTRUCTIONS},
                {"role": "user", "content": ICEBREAKER_EXAMPLE_INPUT},
                {"role": "assistant", "content": ICEBREAKER_EXAMPLE_OUTPUT},
                {"role": "user", "content": json.dumps({"linkedInFields": li_fields})},
            ],
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = json.loads(resp.json()["choices"][0]["message"]["content"])
    return data.get("icebreaker", "")


# ---------------------------------------------------------------------------
# Step 4: Write enriched leads to data store
# ---------------------------------------------------------------------------

def build_output_row(lead: dict, icebreaker: str) -> dict:
    return {
        "id": lead.get("id", ""),
        "first_name": lead.get("first_name", ""),
        "last_name": lead.get("last_name", ""),
        "name": lead.get("name", ""),
        "linkedin_url": lead.get("linkedin_url", ""),
        "title": lead.get("title", ""),
        "email_status": lead.get("email_status", ""),
        "photo_url": lead.get("photo_url", ""),
        "icebreaker": icebreaker,
    }


# ---------------------------------------------------------------------------
# Step 5: (Optional) Launch PhantomBuster agent
# ---------------------------------------------------------------------------

def launch_phantom():
    if not PHANTOMBUSTER_API_KEY or not PHANTOMBUSTER_AGENT_ID:
        raise RuntimeError("PHANTOMBUSTER_API_KEY and PHANTOMBUSTER_AGENT_ID must be set")
    resp = requests.post(
        "https://api.phantombuster.com/api/v2/agents/launch",
        headers={"X-Phantombuster-Key": PHANTOMBUSTER_API_KEY},
        json={"id": PHANTOMBUSTER_AGENT_ID},
        timeout=30,
    )
    resp.raise_for_status()
    print(f"PhantomBuster agent launched: {resp.json()}")
    return resp.json()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="LinkedIn DM Outreach System")
    parser.add_argument("--audience", required=True, help="Plain-English audience description")
    parser.add_argument("--limit", type=int, default=10, help="Max leads to process (default 10)")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    parser.add_argument("--launch-phantom", action="store_true", help="Launch PhantomBuster after saving leads")
    args = parser.parse_args()

    # 1. Generate Apollo URL
    print(f"Generating Apollo search URL for: {args.audience}")
    search_url = generate_apollo_url(args.audience)
    print(f"Apollo URL: {search_url}")

    # 2. Scrape leads
    print(f"Scraping up to {args.limit} leads via Apify...")
    raw_leads = scrape_apollo_leads(search_url, total_records=min(args.limit * 10, 500))
    leads = raw_leads[: args.limit]
    print(f"Got {len(leads)} leads")

    # 3. Personalize icebreakers
    output_rows = []
    for i, lead in enumerate(leads):
        print(f"  [{i+1}/{len(leads)}] Personalizing icebreaker for {lead.get('name', 'unknown')}...")
        try:
            icebreaker = personalize_icebreaker(lead)
        except Exception as e:
            print(f"    Warning: icebreaker failed ({e}), skipping")
            icebreaker = ""
        output_rows.append(build_output_row(lead, icebreaker))

    # 4. Write to data store
    write_rows(output_rows, args.output)
    print(f"Wrote {len(output_rows)} rows to {args.output}")

    # 5. Optionally launch PhantomBuster
    if args.launch_phantom:
        print("Launching PhantomBuster agent...")
        launch_phantom()
    else:
        print("PhantomBuster NOT launched (pass --launch-phantom to trigger it after review)")


if __name__ == "__main__":
    main()
