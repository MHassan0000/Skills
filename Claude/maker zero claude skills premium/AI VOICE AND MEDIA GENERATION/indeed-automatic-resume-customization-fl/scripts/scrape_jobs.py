"""
scrape_jobs.py — fires the Apify indeed-scraper actor and returns job listings.

Actor: misceres/indeed-scraper (hMvNSpz3JnHgl5jkh)
Auth: APIFY_API_TOKEN env var
"""
import os, time, json, requests

ACTOR_ID = "hMvNSpz3JnHgl5jkh"
APIFY_BASE = "https://api.apify.com/v2"


def _token():
    tok = os.environ.get("APIFY_API_TOKEN", "")
    if not tok:
        raise EnvironmentError("APIFY_API_TOKEN is not set.")
    return tok


def run_scraper(position: str, location: str, country: str = "US", max_items: int = 20) -> list[dict]:
    """
    Starts the Apify indeed-scraper actor, waits for it to finish,
    and returns a list of job dicts with keys:
      positionName, postedAt, scrapedAt, salary, jobType, company, location, description, url
    """
    token = _token()
    headers = {"Content-Type": "application/json"}

    # 1. Start the run
    run_resp = requests.post(
        f"{APIFY_BASE}/acts/{ACTOR_ID}/runs",
        params={"token": token},
        headers=headers,
        json={
            "country": country,
            "followApplyRedirects": True,
            "location": location,
            "maxConcurrency": 5,
            "maxItems": max_items,
            "parseCompanyDetails": False,
            "position": position,
            "saveOnlyUniqueItems": True,
        },
        timeout=30,
    )
    run_resp.raise_for_status()
    run_id = run_resp.json()["data"]["id"]
    dataset_id = run_resp.json()["data"]["defaultDatasetId"]
    print(f"[scrape_jobs] Run started: {run_id}")

    # 2. Poll until SUCCEEDED or FAILED
    for attempt in range(120):  # max 20 minutes
        time.sleep(10)
        status_resp = requests.get(
            f"{APIFY_BASE}/actor-runs/{run_id}",
            params={"token": token},
            timeout=15,
        )
        status_resp.raise_for_status()
        status = status_resp.json()["data"]["status"]
        print(f"[scrape_jobs] Status: {status}")
        if status == "SUCCEEDED":
            break
        if status in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Apify run {run_id} ended with status: {status}")
    else:
        raise TimeoutError(f"Apify run {run_id} did not complete within 20 minutes.")

    # 3. Fetch dataset items
    items_resp = requests.get(
        f"{APIFY_BASE}/datasets/{dataset_id}/items",
        params={"token": token, "format": "json", "clean": "true", "limit": 100},
        timeout=30,
    )
    items_resp.raise_for_status()
    items = items_resp.json()
    print(f"[scrape_jobs] Fetched {len(items)} jobs.")
    return items


if __name__ == "__main__":
    import argparse, csv, sys

    parser = argparse.ArgumentParser(description="Scrape Indeed jobs via Apify")
    parser.add_argument("--position", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument("--country", default="US")
    parser.add_argument("--max-items", type=int, default=20)
    parser.add_argument("--output", default="data/scraped.csv")
    args = parser.parse_args()

    jobs = run_scraper(args.position, args.location, args.country, args.max_items)
    if not jobs:
        print("No jobs returned.")
        sys.exit(0)

    os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(jobs[0].keys()))
        writer.writeheader()
        writer.writerows(jobs)
    print(f"Saved {len(jobs)} jobs to {args.output}")
