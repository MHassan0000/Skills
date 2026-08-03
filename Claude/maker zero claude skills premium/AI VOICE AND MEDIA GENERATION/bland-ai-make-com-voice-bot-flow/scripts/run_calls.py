"""
run_calls.py
Ports the Make.com "1. Launch Bland.ai Call" scenario to a local Python script.

Flow:
  1. Read rows from data/input.csv (phone_number + task per row)
  2. POST to Bland.ai /v1/calls  ->  capture call_id
  3. Sleep CALL_WAIT_SECONDS (default 300, matches original Make.com sleep node)
  4. POST to Bland.ai /v1/calls/{call_id}/analyze  ->  capture analysis
  5. Write enriched rows to data/output.csv

Usage:
  python3 scripts/run_calls.py
  python3 scripts/run_calls.py --input data/my_leads.csv --output data/results.csv
  python3 scripts/run_calls.py --analyze-only data/calls_with_ids.csv
  python3 scripts/run_calls.py --wait 60   # shorter wait for testing (call must actually finish)

Env vars:
  BLAND_AI_API_KEY  (required)
  SKILL_STORE       set to "sheets" to use Google Sheets via io_store.py (default: csv)
  GOOGLE_APPLICATION_CREDENTIALS + SKILL_SHEET_URL  (only if SKILL_STORE=sheets)
"""

import argparse
import json
import os
import sys
import time

import requests

# Resolve scripts/ parent so io_store imports cleanly when run from any cwd
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

BLAND_API_BASE = "https://api.bland.ai/v1"

DEFAULT_ANALYSIS_GOAL = (
    "Identify if the appointment was rescheduled, and if so, what time it was rescheduled for. "
    "Write the time in military (24hr) format, i.e 13:00."
)

DEFAULT_QUESTIONS = [
    ["Was the appointment rescheduled?", "true or false"],
    ["What time was the appointment rescheduled to?", "string"],
]

CALL_WAIT_SECONDS = int(os.environ.get("CALL_WAIT_SECONDS", "300"))


def _headers():
    api_key = os.environ.get("BLAND_AI_API_KEY")
    if not api_key:
        sys.exit("ERROR: BLAND_AI_API_KEY env var is not set.")
    return {
        "Content-Type": "application/json",
        "authorization": api_key,
    }


def bland_call(phone_number: str, task: str) -> dict:
    """POST /v1/calls — returns full parsed JSON response."""
    payload = {"phone_number": phone_number, "task": task}
    resp = requests.post(
        f"{BLAND_API_BASE}/calls",
        headers=_headers(),
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def bland_analyze(call_id: str, goal: str, questions: list) -> dict:
    """POST /v1/calls/{call_id}/analyze — returns full parsed JSON response."""
    payload = {"goal": goal, "questions": questions}
    resp = requests.post(
        f"{BLAND_API_BASE}/calls/{call_id}/analyze",
        headers=_headers(),
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def process_row(row: dict, wait_seconds: int) -> dict:
    """Run a single row through call -> wait -> analyze. Returns enriched row dict."""
    phone = row.get("phone_number", "").strip()
    task = row.get("task", "").strip()

    if not phone or not task:
        print(f"  SKIP: missing phone_number or task in row: {row}")
        return {**row, "call_id": "", "call_status": "skipped", "rescheduled": "", "reschedule_time": "", "analysis_raw": ""}

    # Step 1: place the call
    print(f"  -> Calling {phone} ...")
    call_resp = bland_call(phone, task)
    call_id = call_resp.get("call_id", "")
    print(f"     call_id={call_id}")

    # Step 2: wait for the call to complete (mirrors Make.com sleep node, 300s)
    print(f"     Waiting {wait_seconds}s for call to complete...")
    time.sleep(wait_seconds)

    # Step 3: analyze
    goal = row.get("reschedule_goal", "").strip() or DEFAULT_ANALYSIS_GOAL
    raw_questions = row.get("questions_json", "").strip()
    try:
        questions = json.loads(raw_questions) if raw_questions else DEFAULT_QUESTIONS
    except json.JSONDecodeError:
        print(f"  WARN: could not parse questions_json for {phone}, using defaults.")
        questions = DEFAULT_QUESTIONS

    print(f"     Analyzing call {call_id} ...")
    analysis = bland_analyze(call_id, goal, questions)

    # Extract answers from the standard two-question format (graceful fallback for custom questions)
    answers = analysis.get("answers", [])
    rescheduled = answers[0] if len(answers) > 0 else ""
    reschedule_time = answers[1] if len(answers) > 1 else ""

    return {
        **row,
        "call_id": call_id,
        "call_status": call_resp.get("status", ""),
        "rescheduled": rescheduled,
        "reschedule_time": reschedule_time,
        "analysis_raw": json.dumps(analysis),
    }


def analyze_only(input_path: str, output_path: str):
    """Skip dialing; just run analyze on rows that already have a call_id."""
    rows = read_rows(input_path)
    if not rows:
        print("No rows found.")
        return

    results = []
    for i, row in enumerate(rows, 1):
        call_id = row.get("call_id", "").strip()
        if not call_id:
            print(f"Row {i}: no call_id, skipping.")
            results.append({**row, "rescheduled": "", "reschedule_time": "", "analysis_raw": ""})
            continue

        goal = row.get("reschedule_goal", "").strip() or DEFAULT_ANALYSIS_GOAL
        raw_questions = row.get("questions_json", "").strip()
        try:
            questions = json.loads(raw_questions) if raw_questions else DEFAULT_QUESTIONS
        except json.JSONDecodeError:
            questions = DEFAULT_QUESTIONS

        print(f"Row {i}: analyzing call_id={call_id} ...")
        analysis = bland_analyze(call_id, goal, questions)
        answers = analysis.get("answers", [])
        results.append({
            **row,
            "rescheduled": answers[0] if len(answers) > 0 else "",
            "reschedule_time": answers[1] if len(answers) > 1 else "",
            "analysis_raw": json.dumps(analysis),
        })

    write_rows(results, output_path)
    print(f"\nDone. Results -> {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Bland.ai voice bot runner")
    parser.add_argument("--input", default="data/input.csv", help="Input CSV path")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    parser.add_argument("--wait", type=int, default=CALL_WAIT_SECONDS, help="Seconds to wait after placing call (default 300)")
    parser.add_argument("--analyze-only", metavar="CSV_WITH_IDS", default=None,
                        help="Skip dialing; analyze existing call_ids in this CSV")
    args = parser.parse_args()

    if args.analyze_only:
        analyze_only(args.analyze_only, args.output)
        return

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows in {args.input}. Add data and rerun.")
        return

    print(f"Processing {len(rows)} row(s) from {args.input}. Wait per call: {args.wait}s.")
    results = []
    for i, row in enumerate(rows, 1):
        print(f"\n[{i}/{len(rows)}] phone={row.get('phone_number', '?')}")
        result = process_row(row, args.wait)
        results.append(result)

    write_rows(results, args.output)
    print(f"\nAll done. Output -> {args.output}")


if __name__ == "__main__":
    main()
