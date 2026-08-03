"""
classify.py
GPT-4 few-shot classifier for cold email replies.
Returns one of: "Positive", "Not Interested", "Unsubscribe"
"""
import os, json
from openai import OpenAI

_client = None

def _get_client():
    global _client
    if _client is None:
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise EnvironmentError("OPENAI_API_KEY env var is not set.")
        _client = OpenAI(api_key=api_key)
    return _client

SYSTEM_PROMPT = "You're a helpful, intelligent assistant that filters emails."

FEW_SHOT_MESSAGES = [
    {"role": "user", "content": (
        "Below is an email reply to an outbound campaign. Categorize it into one of the following outcomes:\n\n"
        '"Positive"\n"Not Interested"\n"Unsubscribe"\n\n'
        'If they ask a question or don\'t fall into any of the other categories, write "Positive".\n\n'
        "Use JSON."
    )},
    {"role": "user",      "content": "Hey Nick,\n\nYeah for sure this sounds like it has potential.\n\nPeter"},
    {"role": "assistant", "content": '{ "category":"Positive"}'},
    {"role": "user",      "content": "No and stop emailing me."},
    {"role": "assistant", "content": '{ "category":"Unsubscribe"}'},
    {"role": "user",      "content": "Hi Nick,\n\nWhat did you have in mind?\nThanks,\nSimone"},
    {"role": "assistant", "content": '{ "category":"Positive"}'},
    {"role": "user",      "content": (
        "Hi Nick,\n\nApologies for the delay. I had to some last-minute travel. "
        "I do not think I'm the best person for this, but I will pass your request along to someone on the P2 team "
        "and get back to you tomorrow.\n\nThank you!"
    )},
    {"role": "assistant", "content": '{ "category":"Not Interested"}'},
]

def classify_reply(reply_text: str) -> str:
    """Classify a reply. Returns 'Positive', 'Not Interested', or 'Unsubscribe'."""
    client = _get_client()
    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT}]
        + FEW_SHOT_MESSAGES
        + [{"role": "user", "content": reply_text}]
    )
    response = client.chat.completions.create(
        model="gpt-4",
        messages=messages,
        max_tokens=300,
        temperature=1,
    )
    raw = response.choices[0].message.content.strip()
    try:
        parsed = json.loads(raw)
        return parsed.get("category", "Positive")
    except json.JSONDecodeError:
        # fallback: look for a keyword
        for label in ("Unsubscribe", "Not Interested", "Positive"):
            if label.lower() in raw.lower():
                return label
        return "Positive"


def extract_domain(email: str) -> str:
    """Regex equivalent of Make's @(.*) pattern — extracts the part after @."""
    import re
    match = re.search(r"@(.*)", email)
    return match.group(1) if match else ""
