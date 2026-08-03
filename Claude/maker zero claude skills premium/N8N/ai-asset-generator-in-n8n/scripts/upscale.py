"""
upscale.py
----------
Upscale an image via Replicate's google/upscaler model.
Maps: Upscale Image httpRequestTool node in the original n8n workflow.

Usage:
  python3 upscale.py --image-url https://... --factor x2 [--output data/output.csv]
  python3 upscale.py --image-url https://... --factor x4

Env vars:
  REPLICATE_API_KEY  — required
"""

import argparse, json, os, sys, uuid
import urllib.request, urllib.error

sys.path.insert(0, os.path.dirname(__file__))
from io_store import write_rows


def upscale(image_url, factor="x2"):
    key = os.environ.get("REPLICATE_API_KEY", "")
    if not key:
        sys.exit("ERROR: REPLICATE_API_KEY env var not set.")
    if factor not in ("x2", "x4"):
        sys.exit("ERROR: factor must be x2 or x4.")

    payload = json.dumps({"input": {"image": image_url, "upscale_factor": factor}}).encode()
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "wait=60",
    }
    req = urllib.request.Request(
        "https://api.replicate.com/v1/models/google/upscaler/predictions",
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            resp = json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()}")

    output_val = resp.get("output")
    # google/upscaler returns output as a single URI string (not a list)
    if isinstance(output_val, str):
        output_url = output_val
    elif isinstance(output_val, list):
        output_url = output_val[0] if output_val else None
    else:
        output_url = None
    return output_url


def main():
    ap = argparse.ArgumentParser(description="Upscale an image via Replicate")
    ap.add_argument("--image-url", required=True, help="URL of image to upscale")
    ap.add_argument("--factor", default="x2", choices=["x2", "x4"], help="Upscale factor")
    ap.add_argument("--output", default="data/output.csv", help="Output CSV to append result to")
    args = ap.parse_args()

    print(f"Upscaling {args.image_url} by {args.factor}...")
    output_url = upscale(args.image_url, args.factor)

    if output_url:
        print(f"Upscaled image: {output_url}")
    else:
        print("No output URL returned from Replicate.")

    row = {
        "job_id": str(uuid.uuid4())[:8],
        "asset_type": f"upscale_{args.factor}",
        "prompt": f"upscale {args.factor}",
        "input_url": args.image_url,
        "output_url": output_url or "",
        "status": "ok" if output_url else "error",
        "error": "" if output_url else "No output from Replicate",
    }

    # Append to existing CSV if it exists
    import csv
    existing = []
    if os.path.exists(args.output):
        with open(args.output, newline="", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))

    # Merge columns
    all_keys = list({k for r in existing + [row] for k in r.keys()})
    merged = [{k: r.get(k, "") for k in all_keys} for r in existing + [row]]
    write_rows(merged, args.output)
    print(f"Result written to {args.output}")


if __name__ == "__main__":
    main()
