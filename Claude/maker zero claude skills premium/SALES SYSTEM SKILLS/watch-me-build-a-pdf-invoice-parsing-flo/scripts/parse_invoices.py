#!/usr/bin/env python3
"""
parse_invoices.py
-----------------
Node map from source Make scenario "Parse Invoice -> Add to Sheet":
  Node 5  google-sheets:filterRows      -> read_rows() from io_store
  Node 6  pdf-co:PDFToAnything          -> pdf_to_text()
  Node 7  openai-gpt-3:CreateCompletion -> extract_fields()
  Node 8  json:ParseJSON                -> json.loads()
  Node 10 util:SetVariables strippedTotal -> float cast
  Node 9  google-sheets:updateRow       -> write_rows() from io_store

Usage:
    python scripts/parse_invoices.py [--input data/input.csv] [--output data/output.csv]
"""

import os
import sys
import json
import argparse
import requests
from pathlib import Path

# Allow running from the skill root dir
sys.path.insert(0, str(Path(__file__).parent))
from io_store import read_rows, write_rows

PDFCO_API_KEY = os.environ.get("PDFCO_API_KEY", "")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")

SYSTEM_PROMPT = "You are a helpful, intelligent data extraction assistant."
USER_INSTRUCTION = (
    "You extract data from PDF invoices. You'll receive a text scrape of the invoice data, "
    "and your job is to turn that invoice data into three structured fields: Total, Line Items, "
    "From Address (not the email, but the actual address of the sender). "
    "Return the results in JSON using this format:\n\n"
    '{\"total\":\"totalgoeshere\", \"lineItems\":\"lineitemstringgoeshere\",\"fromAddress\":\"fromaddressgoeshere\"}\n\n'
    "Respond only in JSON. The first character of your response should be a {. "
    "Do not output ```json or any other sort of formatting."
)


def pdf_to_text(url: str) -> str:
    """Node 6: pdf-co:PDFToAnything (toTextSimple, inline).
    Conditional page logic: if URL contains 'canadapost', extract page 0 only."""
    if not PDFCO_API_KEY:
        raise EnvironmentError("PDFCO_API_KEY is not set")

    payload = {
        "url": url,
        "inline": True,
        "async": False,
    }
    # Conditional from source node 6 mapper: pages = 0 for canadapost URLs only
    if "canadapost" in url.lower():
        payload["pages"] = "0"

    resp = requests.post(
        "https://api.pdf.co/v1/pdf/convert/to/text",
        headers={"x-api-key": PDFCO_API_KEY, "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("error"):
        raise RuntimeError(f"PDF.co error: {data.get('message', data)}")
    return data.get("body", "")


def extract_fields(pdf_text: str) -> dict:
    """Node 7: openai-gpt-3:CreateCompletion (gpt-4o) + Node 8: json:ParseJSON."""
    if not OPENAI_API_KEY:
        raise EnvironmentError("OPENAI_API_KEY is not set")

    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": "gpt-4o",
            "max_tokens": 4096,
            "temperature": 0.7,
            "top_p": 1,
            "n": 1,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": USER_INSTRUCTION},
                {"role": "user", "content": pdf_text},
            ],
        },
        timeout=60,
    )
    resp.raise_for_status()
    raw = resp.json()["choices"][0]["message"]["content"]
    return json.loads(raw)


def strip_total(total_str: str) -> float:
    """Node 10: util:SetVariables strippedTotal — parseNumber() equivalent."""
    cleaned = "".join(c for c in str(total_str) if c.isdigit() or c == ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def run(input_path: str, output_path: str):
    rows = read_rows(input_path)
    if not rows:
        print(f"No rows found in {input_path}. Nothing to do.")
        return

    results = []
    for i, row in enumerate(rows):
        url = row.get("invoice_url", "").strip()
        if not url:
            print(f"Row {i+1}: empty invoice_url, skipping.")
            continue

        print(f"Row {i+1}: processing {url}")
        try:
            text = pdf_to_text(url)
            fields = extract_fields(text)
            stripped_total = strip_total(fields.get("total", ""))
            results.append({
                "invoice_url": url,
                "total": stripped_total,
                "line_items": fields.get("lineItems", ""),
                "from_address": fields.get("fromAddress", ""),
            })
            print(f"  -> total={stripped_total}, extracted ok")
        except Exception as e:
            print(f"  -> ERROR: {e}")
            results.append({
                "invoice_url": url,
                "total": "",
                "line_items": "",
                "from_address": "",
                "error": str(e),
            })

    write_rows(results, output_path)
    print(f"\nDone. {len(results)} rows written to {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Parse PDF invoices via PDF.co + GPT-4o")
    parser.add_argument("--input", default="data/input.csv", help="Path to input CSV")
    parser.add_argument("--output", default="data/output.csv", help="Path to output CSV")
    args = parser.parse_args()
    run(args.input, args.output)
