"""
run_agent.py — main entry point for the Upwork AI Agent skill.

Reads job descriptions from data/input.csv (or SKILL_SHEET_URL if SKILL_STORE=sheets),
runs all three generators for each row, writes results to data/output.csv.

Usage:
  python scripts/run_agent.py                          # batch mode (CSV in/out)
  python scripts/run_agent.py --job "paste job here"  # single job, prints to stdout

Env vars:
  OPENAI_API_KEY                    required
  OPENAI_MODEL                      optional, default gpt-4o-mini
  ABOUT_ME                          optional override for the "about me" block
  SKIP_GOOGLE_DOCS                  set to "1" to skip Drive/Docs API (URL will be blank)
  GOOGLE_APPLICATION_CREDENTIALS   required for Google Docs output
  PROPOSAL_TEMPLATE_DOC_ID         required for Google Docs output
  PROPOSAL_DRIVE_FOLDER_ID         optional
  SKILL_STORE                      "sheets" to use Google Sheets instead of CSV
  GOOGLE_APPLICATION_CREDENTIALS   (shared with Google Docs above)
  SKILL_SHEET_URL                  required if SKILL_STORE=sheets
"""

import os, sys, json, argparse
sys.path.insert(0, os.path.dirname(__file__))

from io_store import read_rows, write_rows
import generate_application as app_gen
import generate_mermaid as mermaid_gen
import generate_proposal_doc as doc_gen

DEFAULT_ABOUT_ME = (
    "I'm an AI and automation freelancer that builds outreach systems, CRM systems, "
    "project management systems, no-code systems, and integrations. "
    "Some notable things I've done: "
    "- End to end project management for a $1M/yr copywriting agency "
    "- Outbound acquisition system that grew a content company from $10K/mo to $92K/mo in 12 months "
    "- Monday.com CRM and PM for a recruiting company doing >$1M/yr "
    "- Automated content generation system for an SEO agency doing >$10M/yr "
    "- ClickUp CRM build for a marketing company doing $1M/yr"
)


def process_one(job_description: str, about_me: str, model: str, skip_gdocs: bool) -> dict:
    print(f"  [1/3] Generating application copy...", flush=True)
    proposal_text = app_gen.generate(job_description, about_me, model=model)

    print(f"  [2/3] Generating Mermaid flowchart...", flush=True)
    mermaid_code = mermaid_gen.generate(job_description, model=model)

    mode_label = "local .md" if skip_gdocs else "Google Doc"
    print(f"  [3/3] Generating proposal ({mode_label})...", flush=True)
    doc_result = doc_gen.generate(job_description, about_me, local=skip_gdocs)
    doc_url = doc_result.get("url") or ""

    # Replace $$$ in application copy with the Google Doc URL (mirrors original workflow).
    # Only swap in an HTTP URL — local file paths are not useful in an Upwork proposal.
    if doc_url and doc_url.startswith("http"):
        proposal_text = proposal_text.replace("$$$", doc_url)

    return {
        "application_copy": proposal_text,
        "mermaid_code": mermaid_code,
        "proposal_doc_url": doc_url,
        "proposal_json": json.dumps(doc_result.get("proposal_json", {})),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", type=str, help="Single job description (skips CSV, prints to stdout)")
    parser.add_argument("--input",  default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    about_me    = os.environ.get("ABOUT_ME", DEFAULT_ABOUT_ME)
    model       = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    # Auto-detect: use local .md unless both Google creds vars are present (and not overridden).
    _has_gcreds = bool(
        os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") and
        os.environ.get("PROPOSAL_TEMPLATE_DOC_ID")
    )
    skip_gdocs = os.environ.get("SKIP_GOOGLE_DOCS", "0") == "1" or not _has_gcreds

    if args.job:
        result = process_one(args.job, about_me, model, skip_gdocs)
        print("\n=== APPLICATION COPY ===")
        print(result["application_copy"])
        print("\n=== MERMAID FLOWCHART ===")
        print(result["mermaid_code"])
        if result["proposal_doc_url"]:
            is_url = result["proposal_doc_url"].startswith("http")
            label = "GOOGLE DOC PROPOSAL" if is_url else "PROPOSAL FILE"
            print(f"\n=== {label} ===")
            print(result["proposal_doc_url"])
        return

    # Batch mode
    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Add job descriptions and re-run.")
        sys.exit(0)

    output_rows = []
    for i, row in enumerate(rows):
        job_title = row.get("job_title", f"Job {i+1}")
        job_description = row.get("job_description", "")
        if not job_description.strip():
            print(f"[{i+1}/{len(rows)}] Skipping '{job_title}' — no job_description.")
            continue
        print(f"\n[{i+1}/{len(rows)}] Processing: {job_title}")
        result = process_one(job_description, about_me, model, skip_gdocs)
        output_rows.append({
            "job_title": job_title,
            "job_description": job_description,
            **result,
        })

    write_rows(output_rows, args.output)
    print(f"\nDone. {len(output_rows)} jobs processed. Output: {args.output}")


if __name__ == "__main__":
    main()
