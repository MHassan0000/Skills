#!/usr/bin/env python3
"""
youtube_content_ideas.py
Make workflow: YouTube Content Idea Generator
Source nodes: apify:finishedActorRuns -> apify:fetchDatasetItems -> openai (filter/idea)
              -> openai (hook+outline) -> google-sheets:addRow
Local CSV replaces the google-sheets write step via io_store.
Usage:
  python scripts/youtube_content_ideas.py \
    --input data/input.csv \
    --output data/output.csv \
    [--apify-run-id RUN_ID]  # omit to use rows from input CSV directly
Env vars required:
  OPENAI_API_KEY
  APIFY_API_TOKEN        (only needed if fetching live from Apify)
"""
import argparse, json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

FILTER_SYSTEM = (
    "You are a YouTube content strategist. Given a list of scraped posts/articles, "
    "decide which ones have the best potential as a YouTube video idea for a tech/AI channel. "
    "Return a JSON array of objects with keys: title, source_url, why_good."
)
HOOK_SYSTEM = (
    "You are a YouTube script writer. Given a video idea, return a JSON object with keys: "
    "hook (first 30 seconds hook script), outline (array of section titles), call_to_action."
)


def fetch_apify_dataset(run_id: str, limit: int = 50) -> list:
    import urllib.request
    token = os.environ["APIFY_API_TOKEN"]
    url = f"https://api.apify.com/v2/actor-runs/{run_id}/dataset/items?token={token}&limit={limit}&format=json"
    with urllib.request.urlopen(url) as r:
        return json.loads(r.read())


def openai_complete(messages: list, model: str = "gpt-4o", temperature: float = 0.7) -> str:
    import urllib.request, urllib.error
    key = os.environ["OPENAI_API_KEY"]
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
    }).encode()
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def run(input_path: str, output_path: str, apify_run_id: str | None):
    if apify_run_id:
        print(f"Fetching Apify dataset for run {apify_run_id}...")
        raw_items = fetch_apify_dataset(apify_run_id)
        raw_text = json.dumps(raw_items[:50], indent=2)
    else:
        rows = read_rows(input_path)
        if not rows:
            print("No input rows found. Add scraped items to data/input.csv or pass --apify-run-id.")
            sys.exit(1)
        raw_text = json.dumps(rows, indent=2)

    # Step 1: filter + create ideas
    print("Filtering content ideas via OpenAI...")
    ideas_raw = openai_complete([
        {"role": "system", "content": FILTER_SYSTEM},
        {"role": "user", "content": f"Here are the scraped items:\n{raw_text}\n\nReturn up to 5 best ideas."},
    ])
    ideas = json.loads(ideas_raw)
    idea_list = ideas if isinstance(ideas, list) else ideas.get("ideas", [ideas])

    # Step 2: hook + outline per idea
    output_rows = []
    for idea in idea_list:
        print(f"  Generating hook+outline for: {idea.get('title','?')}")
        hook_raw = openai_complete([
            {"role": "system", "content": HOOK_SYSTEM},
            {"role": "user", "content": f"Video idea: {json.dumps(idea)}"},
        ])
        hook_data = json.loads(hook_raw)
        output_rows.append({
            "title": idea.get("title", ""),
            "source_url": idea.get("source_url", ""),
            "why_good": idea.get("why_good", ""),
            "hook": hook_data.get("hook", ""),
            "outline": " | ".join(hook_data.get("outline", [])),
            "call_to_action": hook_data.get("call_to_action", ""),
        })
        time.sleep(0.5)

    written = write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} ideas written to {written or output_path}.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--apify-run-id", default=None)
    args = p.parse_args()
    run(args.input, args.output, args.apify_run_id)
