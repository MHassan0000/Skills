#!/usr/bin/env python3
"""
Phase 2: For rows with an email but no icebreaker, research the DM with Perplexity,
generate a personalized icebreaker with GPT-4o, write back to the CSV,
then push to Instantly campaign and mark addedToCampaign=true.

Usage:
  python3 scripts/enrich_and_send.py \
    --db-path data/input.csv \
    --output-path data/output.csv \
    [--campaign-id <INSTANTLY_CAMPAIGN_ID>]
"""
import argparse
import json
import os
import sys
import requests
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

OPENAI_API_KEY = os.environ["OPENAI_API_KEY"]
# Perplexity key is optional — script fails gracefully if absent (skips icebreaker)
PERPLEXITY_API_KEY = os.environ.get("PERPLEXITY_API_KEY", "")
INSTANTLY_API_KEY = os.environ["INSTANTLY_API_KEY"]
DEFAULT_CAMPAIGN_ID = os.environ.get("INSTANTLY_CAMPAIGN_ID", "")


# ---------------------------------------------------------------------------
# Perplexity research
# ---------------------------------------------------------------------------

def research_dm(person_name: str, job_title: str, company_name: str) -> str:
    """
    Call Perplexity to get context on the decision maker.
    Returns the content string from the first choice.
    Returns "" if PERPLEXITY_API_KEY is not set (graceful degradation).
    """
    if not PERPLEXITY_API_KEY:
        print("  PERPLEXITY_API_KEY not set — skipping Perplexity research")
        return ""
    query = f"{person_name} {job_title} {company_name}"
    headers = {
        "Authorization": f"Bearer {PERPLEXITY_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": "sonar",
        "messages": [{"role": "user", "content": query}],
    }
    resp = requests.post(
        "https://api.perplexity.ai/chat/completions",
        headers=headers,
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices", [])
    if not choices:
        return ""
    return choices[0].get("message", {}).get("content", "")


# ---------------------------------------------------------------------------
# GPT-4o icebreaker generation
# ---------------------------------------------------------------------------

ICEBREAKER_SYSTEM = "You're an intelligent, helpful writing assistant."

ICEBREAKER_USER_INSTRUCTIONS = """\
Write an icebreaker—a one line, customized introduction—for a cold email campaign.

Use the provided data (from a Google search) as context.

Guidelines:
1. Your tone of voice should be "casual bar conversation" and very spartan. No fancy language.
2. Look for plausible (but vague) connections wherever possible.
3. Respond in JSON only. Use this format: {"icebreaker":""}
4. No exclamation points. No questions. Don't be overly excited.

Example icebreaker:

"Hey Jamie,\\n\\nLove the mission. Also believe strongly in what you talk about on your pod (small team sizes and minimizing meetings).\""""

ICEBREAKER_EXAMPLE_CONTEXT = """\
{"context":"Erez Druk is the Co-Founder and CEO of Freed, an AI startup dedicated to transforming the lives of healthcare professionals by automating the process of managing electronic health records (EHRs). Here are some key points about Erez Druk and Freed:1. **Background and Inspiration**: - Erez Druk was inspired to found Freed after witnessing his wife, a clinician, struggle with the administrative tasks associated with EHRs. This led him to create an AI medical scribe that could help clinicians focus on patient care rather than paperwork[1][2].2. **Mission and Impact**:- Freed's mission is to free clinicians from the burden of manually managing EHRs, thereby reducing burnout and improving the quality of care. The company has seen significant growth, reaching $10 million in ARR in its first year and serving over 10,000 clinicians[1][2].3. **Product and Technology**:   - Freed's AI medical scribe listens to patient visits and transcribes them into clinically accurate and useful medical notes. The product is designed to learn the clinician's style and format with every edit, ensuring customized notes in seconds. It supports multiple languages and can handle both virtual and office visits[4].4. **Scaling and Challenges**:- Erez Druk emphasizes the importance of obsessing over user needs, building a simple and effective product, and hiring the right people. He also highlights the challenges of creating a highly differentiated product in a competitive space, requiring rapid product velocity and the ability to create new value quickly[1][2].5. **Hiring and Culture**:- Freed is actively hiring for various roles, including Full-Stack Engineer, Frontend Engineer, System Engineer, AI Engineer, and Product Designer. The company values building a robust and useful product for clinicians and is looking for entrepreneurs who can help them create new product lines[2][3].6. **Personal Background**  - Erez Druk is a second-time founder who has previously worked at Facebook and founded UrbanLeap. He is passionate about building durable startup frameworks and has shared insights on various aspects of startup life through his blog[3].\"}"""

ICEBREAKER_EXAMPLE_RESPONSE = '{"icebreaker":"Hey Erez,\\n\\nLove the mission behind Freed—also resonate deeply with the frameworks you talk about on your blog."}'


def generate_icebreaker(context: str) -> str:
    """Call GPT-4o to generate a personalized icebreaker. Returns the icebreaker string."""
    import openai
    client = openai.OpenAI(api_key=OPENAI_API_KEY)

    # Normalize whitespace in context (mirrors the Make replace(newline, space))
    context_clean = context.replace("\n", " ").replace("\r", " ")
    user_context_msg = json.dumps({"context": context_clean})

    response = client.chat.completions.create(
        model="gpt-4o",
        temperature=0.6,
        max_tokens=300,
        frequency_penalty=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": ICEBREAKER_SYSTEM},
            {"role": "user", "content": ICEBREAKER_USER_INSTRUCTIONS},
            {"role": "user", "content": ICEBREAKER_EXAMPLE_CONTEXT},
            {"role": "assistant", "content": ICEBREAKER_EXAMPLE_RESPONSE},
            {"role": "user", "content": user_context_msg},
        ],
    )
    result = json.loads(response.choices[0].message.content)
    return result.get("icebreaker", "")


# ---------------------------------------------------------------------------
# Instantly
# ---------------------------------------------------------------------------

def add_lead_to_instantly(email: str, first_name: str, last_name: str,
                           website: str, campaign_id: str,
                           personalization: str) -> dict:
    """Add a lead to an Instantly campaign (v2 API)."""
    headers = {
        "Authorization": f"Bearer {INSTANTLY_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "campaign": campaign_id,   # v2 uses "campaign", not "campaign_id"
        "email": email,
        "first_name": first_name,
        "last_name": last_name,
        "website": website,
        "personalization": personalization,
    }
    resp = requests.post(
        "https://api.instantly.ai/api/v2/leads",  # v2 endpoint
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
    parser.add_argument("--db-path", default="data/input.csv")
    parser.add_argument("--output-path", default="data/output.csv")
    parser.add_argument("--campaign-id", default=DEFAULT_CAMPAIGN_ID)
    args = parser.parse_args()

    if not args.campaign_id:
        print("ERROR: set INSTANTLY_CAMPAIGN_ID env var or pass --campaign-id")
        sys.exit(1)

    rows = read_rows(args.db_path)
    enriched_rows = []
    processed = 0

    for i, row in enumerate(rows):
        # Use (row.get(k) or "") to guard against DictReader inserting None
        # for fields that are absent in a short row (e.g. missing trailing comma)
        email = (row.get("email") or "").strip()
        icebreaker = (row.get("icebreaker") or "").strip()
        added = (row.get("addedToCampaign") or "").strip()

        # Only process rows that have an email but haven't been fully processed
        if not email:
            enriched_rows.append(row)
            continue
        if icebreaker and added == "true":
            # Already done
            enriched_rows.append(row)
            continue

        person_name = (row.get("personFullName") or "").strip()
        job_title = (row.get("jobTitle") or "").strip()
        company_name = (row.get("companyName") or "").strip()

        print(f"Processing row {i}: {person_name} @ {company_name}")

        # Step 1: Research with Perplexity
        if not icebreaker:
            try:
                context = research_dm(person_name, job_title, company_name)
                print(f"  Perplexity context length: {len(context)}")
            except Exception as e:
                print(f"  Perplexity error: {e}")
                context = ""

            # Step 2: Generate icebreaker if context is rich enough (> 500 chars)
            if len(context) > 500:
                try:
                    icebreaker = generate_icebreaker(context)
                    print(f"  Icebreaker: {icebreaker[:80]}...")
                except Exception as e:
                    print(f"  Icebreaker generation error: {e}")
                    icebreaker = ""
            else:
                print(f"  Context too short ({len(context)} chars), skipping icebreaker")

            row["icebreaker"] = icebreaker

        # Step 3: Add to Instantly if not already in campaign
        if added != "true":
            name_parts = person_name.split(" ", 1)
            first_name = name_parts[0] if name_parts else ""
            last_name = name_parts[1] if len(name_parts) > 1 else ""
            website = row.get("companyWebsite", "")

            try:
                add_lead_to_instantly(
                    email=email,
                    first_name=first_name,
                    last_name=last_name,
                    website=website,
                    campaign_id=args.campaign_id,
                    personalization=icebreaker,
                )
                row["addedToCampaign"] = "true"
                print(f"  Added to Instantly campaign")
                processed += 1
            except Exception as e:
                print(f"  Instantly error: {e}")

        enriched_rows.append(row)

    # Write back to DB and output
    write_rows(enriched_rows, args.db_path)
    write_rows(enriched_rows, args.output_path)

    print(f"\nDone. Processed {processed} new leads.")
    print(f"Updated DB: {args.db_path}")
    print(f"Output: {args.output_path}")


if __name__ == "__main__":
    main()
