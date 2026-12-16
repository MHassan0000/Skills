"""
run.py — orchestrates the full Indeed resume customization pipeline.

Usage:
  python3 scripts/run.py
  python3 scripts/run.py --customize-only data/scraped.csv
  python3 scripts/run.py --input data/searches.csv --resume data/resume.md --output data/results.csv
"""
import argparse, os, sys, json, time
sys.path.insert(0, os.path.dirname(__file__))

from io_store import read_rows, write_rows
from scrape_jobs import run_scraper
from customize_resume import customize
from export_gdoc import export_to_gdoc


def load_resume(resume_path: str) -> str:
    if not os.path.exists(resume_path):
        print(f"[run] Resume not found at {resume_path}.")
        print("Paste your resume below (end with a line containing only 'END'):")
        lines = []
        while True:
            line = input()
            if line.strip() == "END":
                break
            lines.append(line)
        text = "\n".join(lines)
        os.makedirs(os.path.dirname(resume_path) or ".", exist_ok=True)
        with open(resume_path, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"[run] Saved resume to {resume_path}")
        return text
    with open(resume_path, encoding="utf-8") as f:
        return f.read()


def main():
    parser = argparse.ArgumentParser(description="Indeed Automatic Resume Customization")
    parser.add_argument("--input", default="data/input.csv", help="Search config CSV")
    parser.add_argument("--resume", default="data/resume.md", help="Master resume (markdown)")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    parser.add_argument(
        "--customize-only",
        metavar="SCRAPED_CSV",
        help="Skip scraping; customize from an existing scraped CSV",
    )
    args = parser.parse_args()

    resume_text = load_resume(args.resume)

    # --- Phase 1: Scrape ---
    if args.customize_only:
        scraped_jobs = read_rows(args.customize_only)
        print(f"[run] Loaded {len(scraped_jobs)} jobs from {args.customize_only}")
    else:
        searches = read_rows(args.input)
        if not searches:
            print(f"[run] No search rows found in {args.input}. Add rows with columns: position, location, country, max_items")
            sys.exit(1)

        scraped_jobs = []
        for row in searches:
            position = row.get("position", "")
            location = row.get("location", "")
            country = row.get("country", "US")
            max_items = int(row.get("max_items", 20))
            print(f"[run] Scraping: {position} in {location}, {country} (max {max_items})")
            try:
                jobs = run_scraper(position, location, country, max_items)
                scraped_jobs.extend(jobs)
            except Exception as e:
                print(f"[run] Scrape failed for '{position}' in '{location}': {e}")

        print(f"[run] Total scraped: {len(scraped_jobs)} jobs")

    if not scraped_jobs:
        print("[run] No jobs to process.")
        sys.exit(0)

    # --- Phase 2: Customize ---
    output_rows = []
    for i, job in enumerate(scraped_jobs, 1):
        description = job.get("description", job.get("jobDescription", ""))
        position_name = job.get("positionName", job.get("title", "Unknown Role"))
        company = job.get("company", job.get("companyName", ""))
        location = job.get("location", "")
        url = job.get("url", job.get("applyUrl", ""))
        posted_at = job.get("postedAt", "")
        scraped_at = job.get("scrapedAt", "")
        salary = job.get("salary", "")
        job_type = job.get("jobType", job.get("employmentType", ""))
        if isinstance(job_type, list):
            job_type = ", ".join(job_type)

        print(f"[run] [{i}/{len(scraped_jobs)}] Customizing resume for: {position_name} @ {company}")

        if not description:
            print(f"[run]   Skipping — no description available.")
            continue

        try:
            customized_md = customize(resume_text, description)
        except Exception as e:
            print(f"[run]   Customization failed: {e}")
            customized_md = ""

        # Optional Google Docs export
        gdoc_url = ""
        if customized_md:
            doc_title = f"{position_name} — {company} Resume"
            gdoc_url = export_to_gdoc(doc_title, customized_md)

        output_rows.append({
            "position_name": position_name,
            "company": company,
            "location": location,
            "posted_at": posted_at,
            "scraped_at": scraped_at,
            "salary": salary,
            "job_type": job_type,
            "url": url,
            "description": description[:500] + "..." if len(description) > 500 else description,
            "customized_resume_md": customized_md,
            "gdoc_url": gdoc_url,
        })

        # Small delay to avoid rate limits
        time.sleep(1)

    # --- Phase 3: Write output ---
    write_rows(output_rows, args.output)
    print(f"\n[run] Done. {len(output_rows)} resumes written to {args.output}")

    # Summary table
    print(f"\n{'Position':<35} {'Company':<25} {'Location'}")
    print("-" * 80)
    for r in output_rows:
        print(f"{r['position_name'][:34]:<35} {r['company'][:24]:<25} {r['location']}")


if __name__ == "__main__":
    main()
