#!/usr/bin/env python3
"""
Live-test OpenAI API nodes with real OPENAI_API_KEY from .env.
READ-ONLY — no messages sent, no DMs triggered.
"""
import sys, os, json
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, "scripts")

from dotenv import load_dotenv
load_dotenv("/Users/nicksaraev/Business/.env")

from run import generate_apollo_url, personalize_icebreaker, OPENAI_API_KEY

assert OPENAI_API_KEY, "OPENAI_API_KEY not loaded"
print(f"[OK] OPENAI_API_KEY loaded (prefix: {OPENAI_API_KEY[:8]}...)")

# Test 1: generate_apollo_url
print("\n--- Test 1: generate_apollo_url ---")
audience = "SaaS founders in the US, 1-50 employees"
url = generate_apollo_url(audience)
assert url.startswith("https://app.apollo.io"), f"Expected Apollo URL, got: {url}"
print(f"[OK] generate_apollo_url returned: {url[:80]}...")

# Test 2: personalize_icebreaker
print("\n--- Test 2: personalize_icebreaker ---")
test_lead = {
    "id": "apollo_001",
    "first_name": "Danielle",
    "last_name": "Morgan",
    "name": "Danielle Morgan",
    "title": "Founder & CEO",
    "city": "Fort Lauderdale",
    "linkedin_url": "https://linkedin.com/in/danielle-morgan-dm",
    "email_status": "verified",
    "photo_url": "https://example.com/photos/dm.jpg",
    "employment_history": [
        {"title": "Founder & CEO", "organization_name": "DM Creative Agency"},
        {"title": "Regional Sales Director", "organization_name": "Out East Eyewear"},
        {"title": "Account Director", "organization_name": "Radancy"},
    ]
}
icebreaker = personalize_icebreaker(test_lead)
assert icebreaker.startswith("Hey "), f"Icebreaker doesn't start with 'Hey': {icebreaker}"
print(f"[OK] personalize_icebreaker returned: {icebreaker}")

print("\nOPENAI LIVE TEST: PASS")
