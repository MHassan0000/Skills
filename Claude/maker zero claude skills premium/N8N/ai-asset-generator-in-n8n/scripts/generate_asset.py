"""
generate_asset.py
-----------------
Core generation logic for the AI Asset Generator skill.
Handles four asset types: logo, style_guide, gradient, edit.

Usage:
  python3 generate_asset.py --type logo --prompt "Minimal logo for a coffee brand, black and white" [--size 1024x1024] [--output data/output.csv]
  python3 generate_asset.py --type style_guide --prompt "Style guide for a SaaS startup, blues and greens"
  python3 generate_asset.py --type gradient --prompt "Mesh gradient background, sunset tones" [--reference-image path/or/url]
  python3 generate_asset.py --type edit --prompt "Remove the text from the top-left corner" --reference-image https://... [--output data/output.csv]
  python3 generate_asset.py --batch --input data/input.csv --output data/output.csv

Env vars required:
  OPENAI_API_KEY   — OpenAI (gpt-image-1)
  REPLICATE_API_KEY — Replicate (upscaling via google/upscaler, optional)

Output: writes result rows to --output CSV (or data/output.csv by default).
Each row: job_id, asset_type, prompt, image_url, local_path, status, error
"""

import argparse, base64, json, os, sys, time, uuid
import urllib.request, urllib.error

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _openai_headers():
    key = os.environ.get("OPENAI_API_KEY", "")
    if not key:
        raise RuntimeError("OPENAI_API_KEY env var not set.")
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

def _post_json(url, payload, headers):
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}")

def _post_multipart(url, fields, file_fields, headers):
    """Minimal multipart/form-data POST.
    file_fields: {name: (filename, bytes)} or {name: (filename, bytes, content_type)}.
    """
    _MIME_MAP = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
    boundary = uuid.uuid4().hex
    body_parts = []
    for k, v in fields.items():
        body_parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    for k, entry in file_fields.items():
        if len(entry) == 3:
            fname, fbytes, ctype = entry
        else:
            fname, fbytes = entry
            ext = os.path.splitext(fname)[1].lower()
            ctype = _MIME_MAP.get(ext, "image/png")
        body_parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{fname}"\r\nContent-Type: {ctype}\r\n\r\n'.encode()
            + fbytes
            + b'\r\n'
        )
    body_parts.append(f'--{boundary}--\r\n'.encode())
    body = b''.join(body_parts)
    h = {k: v for k, v in headers.items() if k != "Content-Type"}
    h["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    req = urllib.request.Request(url, data=body, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body_err = e.read().decode()
        raise RuntimeError(f"HTTP {e.code} from {url}: {body_err}")

def _fetch_bytes(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()

def _save_image_b64(b64_str, out_path):
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(b64_str))


# ---------------------------------------------------------------------------
# Generation functions
# ---------------------------------------------------------------------------

def generate_logo(prompt, size="1024x1024"):
    """
    Calls OpenAI Images Generate (gpt-image-1).
    Maps: Logo_Generator subworkflow — OpenAI node (resource=image, model=gpt-image-1).
    """
    payload = {
        "model": "gpt-image-1",
        "prompt": prompt,
        "n": 1,
        "size": size,
        "quality": "low",
    }
    resp = _post_json("https://api.openai.com/v1/images/generations", payload, _openai_headers())
    b64 = resp["data"][0]["b64_json"]
    return b64


def generate_with_reference(prompt, reference_image_source, size="1024x1024"):
    """
    Calls OpenAI Images Edits (gpt-image-1) with a reference image.
    Maps: Gradient_Image, Style_Guide_Generator, Design_Editor_Revisor subworkflows
    — all use POST /v1/images/edits with multipart form-data.

    reference_image_source: local file path OR http(s) URL.
    """
    if reference_image_source.startswith("http"):
        img_bytes = _fetch_bytes(reference_image_source)
    else:
        with open(reference_image_source, "rb") as f:
            img_bytes = f.read()

    headers = {"Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', '')}"}
    fields = {
        "model": "gpt-image-1",
        "prompt": prompt,
        "size": size,
    }
    file_fields = {"image[]": ("image.png", img_bytes)}
    resp = _post_multipart(
        "https://api.openai.com/v1/images/edits",
        fields,
        file_fields,
        headers,
    )
    b64 = resp["data"][0]["b64_json"]
    return b64


def upscale_image(image_url, upscale_factor="x2"):
    """
    Calls Replicate google/upscaler model.
    Maps: Upscale Image httpRequestTool node.
    upscale_factor: 'x2' or 'x4'.
    """
    key = os.environ.get("REPLICATE_API_KEY", "")
    if not key:
        raise RuntimeError("REPLICATE_API_KEY env var not set for upscaling.")
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Prefer": "wait=60",
    }
    payload = {"input": {"image": image_url, "upscale_factor": upscale_factor}}
    resp = _post_json(
        "https://api.replicate.com/v1/models/google/upscaler/predictions",
        payload,
        headers,
    )
    output_val = resp.get("output")
    # google/upscaler returns output as a single URI string (not a list)
    if isinstance(output_val, str):
        return output_val
    if isinstance(output_val, list):
        return output_val[0] if output_val else None
    return None


# ---------------------------------------------------------------------------
# Run a single job
# ---------------------------------------------------------------------------

def run_job(asset_type, prompt, reference_image=None, size="1024x1024"):
    """
    Returns dict: {image_b64, status, error}
    asset_type: logo | style_guide | gradient | edit
    """
    asset_type = asset_type.lower().strip()
    try:
        if asset_type == "logo":
            b64 = generate_logo(prompt, size=size)
        elif asset_type in ("style_guide", "gradient", "edit"):
            if not reference_image:
                # For style_guide/gradient with no reference, fall back to generations endpoint
                b64 = generate_logo(prompt, size=size)
            else:
                b64 = generate_with_reference(prompt, reference_image, size=size)
        else:
            return {"image_b64": None, "status": "error", "error": f"Unknown asset_type: {asset_type}"}
        return {"image_b64": b64, "status": "ok", "error": ""}
    except Exception as exc:
        return {"image_b64": None, "status": "error", "error": str(exc)}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="AI Asset Generator")
    ap.add_argument("--type", choices=["logo", "style_guide", "gradient", "edit"], help="Asset type")
    ap.add_argument("--prompt", help="Generation prompt")
    ap.add_argument("--reference-image", help="Local path or URL of reference image (for edits/gradient/style)")
    ap.add_argument("--size", default="1024x1024", help="Image size (e.g. 1024x1024, 1792x1024)")
    ap.add_argument("--batch", action="store_true", help="Batch mode: read from --input CSV")
    ap.add_argument("--input", default="data/input.csv", help="Input CSV (batch mode)")
    ap.add_argument("--output", default="data/output.csv", help="Output CSV path")
    args = ap.parse_args()

    # Lazy import so io_store path resolution works whether run from skill root or scripts/
    sys.path.insert(0, os.path.dirname(__file__))
    from io_store import read_rows, write_rows

    results = []

    if args.batch:
        rows = read_rows(args.input)
        if not rows:
            print(f"No rows found in {args.input}. Add jobs and re-run.")
            return
        for row in rows:
            job_id = row.get("job_id") or str(uuid.uuid4())[:8]
            asset_type = row.get("asset_type", "logo")
            prompt = row.get("prompt", "")
            reference = row.get("reference_image", "") or None
            size = row.get("size", "1024x1024") or "1024x1024"
            print(f"[{job_id}] Generating {asset_type}...")
            result = run_job(asset_type, prompt, reference, size)
            local_path = ""
            if result["image_b64"]:
                local_path = f"data/outputs/{job_id}.png"
                _save_image_b64(result["image_b64"], local_path)
                print(f"  Saved: {local_path}")
            results.append({
                "job_id": job_id,
                "asset_type": asset_type,
                "prompt": prompt,
                "local_path": local_path,
                "status": result["status"],
                "error": result["error"],
            })
        write_rows(results, args.output)
        print(f"\nDone. Results written to {args.output}")

    else:
        if not args.type or not args.prompt:
            ap.print_help()
            sys.exit(1)
        job_id = str(uuid.uuid4())[:8]
        print(f"Generating {args.type}...")
        result = run_job(args.type, args.prompt, args.reference_image, args.size)
        local_path = ""
        if result["image_b64"]:
            local_path = f"data/outputs/{job_id}.png"
            _save_image_b64(result["image_b64"], local_path)
            print(f"Saved: {local_path}")
        else:
            print(f"Error: {result['error']}")
        results.append({
            "job_id": job_id,
            "asset_type": args.type,
            "prompt": args.prompt,
            "local_path": local_path,
            "status": result["status"],
            "error": result["error"],
        })
        write_rows(results, args.output)
        print(f"Result appended to {args.output}")


if __name__ == "__main__":
    main()
