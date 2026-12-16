"""
generate_icebreakers.py — Step 2: for each lead, crawl their website (up to 3
internal pages), summarize each page with GPT-4.1, then generate a multiline
icebreaker. Writes data/output.csv.

Usage:
    python scripts/generate_icebreakers.py --input data/leads_raw.csv --output data/output.csv

Dependencies (pip install):
    openai requests markdownify beautifulsoup4
"""
import argparse
import csv
import os
import sys
import time
from urllib.parse import urlparse, urljoin

import requests
from openai import OpenAI

sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows

# --------------------------------------------------------------------- helpers

def html_to_markdown(html: str) -> str:
    """Convert HTML to Markdown, stripping <script>/<style> content first.

    markdownify's strip= parameter removes tag wrappers but retains the text
    content of those tags, leaking inline JS/CSS into the output. We decompose
    with BeautifulSoup before calling markdownify to remove the content too.
    Falls back to a plain-text extractor when markdownify is absent.
    """
    try:
        from bs4 import BeautifulSoup
        from markdownify import markdownify as md
        soup = BeautifulSoup(html or "<div>empty</div>", "html.parser")
        for tag in soup.find_all(["script", "style"]):
            tag.decompose()
        return md(str(soup))
    except ImportError:
        from html.parser import HTMLParser

        class _TextExtract(HTMLParser):
            def __init__(self):
                super().__init__()
                self._parts: list[str] = []
                self._skip = False

            def handle_starttag(self, tag, attrs):
                if tag in ("script", "style"):
                    self._skip = True

            def handle_endtag(self, tag):
                if tag in ("script", "style"):
                    self._skip = False

            def handle_data(self, data: str):
                if not self._skip:
                    self._parts.append(data)

            def get_text(self):
                return " ".join(self._parts)

        p = _TextExtract()
        p.feed(html or "")
        return p.get_text()[:8000]


def extract_links(html: str, base_url: str) -> list[str]:
    """Pull all <a href> links from HTML, return normalised root-relative paths."""
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        # Fallback: simple regex
        import re
        hrefs = re.findall(r'href=["\']([^"\']+)["\']', html)
        return _normalise(hrefs, base_url)

    soup = BeautifulSoup(html, "html.parser")
    hrefs = [a.get("href", "") for a in soup.find_all("a", href=True)]
    return _normalise(hrefs, base_url)


def _normalise(hrefs: list[str], base_url: str) -> list[str]:
    """
    Convert hrefs to root-relative paths, keeping only same-domain internal links.
    Mirrors the n8n Filter + Code nodes:
      - keep links starting with "/"
      - convert absolute same-host URLs → relative path
      - drop cross-domain, mailto:, tel:, etc.
    """
    parsed_base = urlparse(base_url)
    base_host = parsed_base.netloc

    seen: set[str] = set()
    result: list[str] = []

    for href in hrefs:
        href = (href or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        if href.startswith("/"):
            path = href
        elif href.startswith("http://") or href.startswith("https://"):
            p = urlparse(href)
            if p.netloc != base_host:
                continue
            path = p.path or "/"
            if path != "/" and path.endswith("/"):
                path = path.rstrip("/")
        else:
            continue

        if path not in seen:
            seen.add(path)
            result.append(path)

    return result


def scrape_homepage(url: str) -> tuple[str, str]:
    """Fetch homepage HTML. Returns (html, canonical_base_url)."""
    try:
        resp = requests.get(url, timeout=15, allow_redirects=True,
                            headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        base = f"{urlparse(resp.url).scheme}://{urlparse(resp.url).netloc}"
        return resp.text, base
    except Exception as e:
        return "", url


def fetch_page(base_url: str, path: str) -> str:
    """Fetch a sub-page and return its HTML (or empty string on error)."""
    full_url = base_url.rstrip("/") + path
    try:
        resp = requests.get(full_url, timeout=15,
                            headers={"User-Agent": "Mozilla/5.0"})
        if resp.ok:
            return resp.text
    except Exception:
        pass
    return ""


# ----------------------------------------------------------------- GPT helpers

_SUMMARIZE_SYSTEM = "You're a helpful, intelligent website scraping assistant."
_SUMMARIZE_USER = (
    "You're provided a Markdown scrape of a website page. Your task is to provide "
    "a two-paragraph abstract of what this page is about.\n\n"
    "Return in this JSON format:\n\n{\"abstract\":\"your abstract goes here\"}\n\n"
    "Rules:\n"
    "- Your extract should be comprehensive—similar level of detail as an abstract to a published paper.\n"
    "- Use a straightforward, spartan tone of voice.\n"
    "- If it's empty, just say \"no content\"."
)

_ICEBREAKER_SYSTEM = "You're a helpful, intelligent sales assistant."
_ICEBREAKER_USER_TEMPLATE = (
    "We just scraped a series of web pages for a business. Your task is to take their "
    "summaries and turn them into catchy, personalized openers for a cold email campaign "
    "to imply that the rest of the campaign is personalized.\n\n"
    "You'll return your icebreakers in the following JSON format:\n\n"
    "{\"icebreaker\":\"Hey {name}. Love {thing}—also doing/like/a fan of {otherThing}. "
    "Wanted to run something by you.\\n\\nI hope you'll forgive me, but I creeped you/"
    "your site quite a bit, and know that {anotherThing} is important to you guys (or at "
    "least I'm assuming this given the focus on {fourthThing}). I put something together a "
    "few months ago that I think could help. To make a long story short, it's an outreach "
    "system that uses AI to find people hiring website devs. Then pitches them with templates "
    "(actually makes them a demo website). Costs just a few cents to run, very high converting, "
    "and I think it's in line with {someImpliedBeliefTheyHave}\"}\n\n"
    "Rules:\n"
    "- Write in a spartan/laconic tone of voice.\n"
    "- Make sure to use the above format when constructing your icebreakers. We wrote it this "
    "way on purpose.\n"
    "- Shorten the company name wherever possible (say, \"XYZ\" instead of \"XYZ Agency\"). "
    "More examples: \"Love AMS\" instead of \"Love AMS Professional Services\", \"Love Mayo\" "
    "instead of \"Love Mayo Inc.\", etc.\n"
    "- Do the same with locations. \"San Fran\" instead of \"San Francisco\", \"BC\" instead "
    "of \"British Columbia\", etc.\n"
    "- For your variables, focus on small, non-obvious things to paraphrase. The idea is to "
    "make people think we *really* dove deep into their website, so don't use something obvious. "
    "Do not say cookie-cutter stuff like \"Love your website!\" or \"Love your take on marketing!\"."
)

# Few-shot example (from the original workflow)
_ICEBREAKER_EXAMPLE_INPUT = (
    "Profile: Aina Rakotoarinaly, CEO founder - Maki Agency / Ti'bouffe, Maki agency, "
    "outsourcing/offshoring, Antananarivo, Madagascar\n\n"
    "Website: This webpage presents Maki Agency, a professional digital outsourcing company "
    "based in Madagascar..."
)
_ICEBREAKER_EXAMPLE_OUTPUT = (
    "{\"icebreaker\":\"Hey Aina,\\n\\nLove what you're doing at Maki. Also doing some "
    "outsourcing right now, wanted to run something by you.\\n\\nSo I hope you'll forgive me, "
    "but I creeped you/Maki quite a bit. I know that discretion is important to you guys (or "
    "at least I'm assuming this given the part on your website about white-labelling your "
    "services) and I put something together a few months ago that I think could help. To make "
    "a long story short, it's an outreach system that uses AI to find people hiring website "
    "devs. Then pitches them with templates (actually makes them a white-labelled demo website). "
    "Costs just a few cents to run, very high converting, and I think it's in line with Maki's "
    "emphasis on scalability.\"}"
)


def summarize_page(client: OpenAI, markdown_text: str) -> str:
    """Call GPT-4.1 to get a two-paragraph abstract. Returns abstract string."""
    try:
        resp = client.chat.completions.create(
            model="gpt-4.1",
            messages=[
                {"role": "system", "content": _SUMMARIZE_SYSTEM},
                {"role": "user", "content": _SUMMARIZE_USER},
                {"role": "user", "content": markdown_text[:12000]},
            ],
            response_format={"type": "json_object"},
        )
        import json
        data = json.loads(resp.choices[0].message.content)
        return data.get("abstract", "")
    except Exception as e:
        print(f"    summarize_page error: {e}")
        return ""


def generate_icebreaker(client: OpenAI, first_name: str, last_name: str,
                         headline: str, abstracts: list[str]) -> str:
    """Generate the multiline icebreaker for one lead."""
    profile_line = f"Profile: {first_name} {last_name} {headline}"
    website_line = f"Website: {' / '.join(a for a in abstracts if a)}"
    user_msg = f"{profile_line}\n\n{website_line}"

    try:
        resp = client.chat.completions.create(
            model="gpt-4.1",
            messages=[
                {"role": "system", "content": _ICEBREAKER_SYSTEM},
                {"role": "user", "content": _ICEBREAKER_USER_TEMPLATE},
                {"role": "user", "content": _ICEBREAKER_EXAMPLE_INPUT},
                {"role": "assistant", "content": _ICEBREAKER_EXAMPLE_OUTPUT},
                {"role": "user", "content": user_msg},
            ],
            response_format={"type": "json_object"},
            temperature=0.5,
        )
        import json
        data = json.loads(resp.choices[0].message.content)
        return data.get("icebreaker", "")
    except Exception as e:
        print(f"    generate_icebreaker error: {e}")
        return ""


# ----------------------------------------------------------------------- main

def process_lead(lead: dict, client: OpenAI) -> dict:
    website_url = lead.get("organization_website_url", "").strip()
    first_name = lead.get("first_name", "")
    last_name = lead.get("last_name", "")
    headline = lead.get("headline", "")

    print(f"  Processing: {first_name} {last_name} — {website_url}")

    # Scrape homepage, extract links
    homepage_html, base_url = scrape_homepage(website_url)
    if not homepage_html:
        print(f"    Could not fetch homepage. Skipping icebreaker.")
        return _output_row(lead, "", error=True)

    all_links = extract_links(homepage_html, base_url)
    # Deduplicate, keep only relative paths starting with /
    relative_links = [l for l in all_links if l.startswith("/") and l != "/"]
    seen: set[str] = set()
    unique_links: list[str] = []
    for l in relative_links:
        if l not in seen:
            seen.add(l)
            unique_links.append(l)
    # Take up to 3 sub-pages
    pages_to_fetch = unique_links[:3]
    print(f"    Found {len(unique_links)} unique links; fetching {len(pages_to_fetch)}")

    abstracts: list[str] = []
    for path in pages_to_fetch:
        html = fetch_page(base_url, path)
        if not html:
            continue
        md = html_to_markdown(html)
        abstract = summarize_page(client, md)
        if abstract and abstract != "no content":
            abstracts.append(abstract)
        time.sleep(0.3)  # light throttle

    if not abstracts:
        print(f"    No abstracts extracted.")
        return _output_row(lead, "", error=True)

    icebreaker = generate_icebreaker(client, first_name, last_name, headline, abstracts)
    return _output_row(lead, icebreaker)


def _output_row(lead: dict, icebreaker: str, error: bool = False) -> dict:
    return {
        "first_name": lead.get("first_name", ""),
        "last_name": lead.get("last_name", ""),
        "email": lead.get("email", ""),
        "website_url": lead.get("organization_website_url", ""),
        "headline": lead.get("headline", ""),
        "location": lead.get("location", ""),
        "phone_number": lead.get("phone_number", ""),
        "multiline_icebreaker": icebreaker if not error else "scrape_error",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/leads_raw.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        sys.exit("ERROR: OPENAI_API_KEY env var not set.")

    client = OpenAI(api_key=api_key)

    leads = read_rows(args.input)
    if not leads:
        sys.exit(f"ERROR: No leads in {args.input}. Run scrape_leads.py first.")

    print(f"Processing {len(leads)} leads...")
    output_rows: list[dict] = []

    for i, lead in enumerate(leads, 1):
        print(f"[{i}/{len(leads)}]")
        row = process_lead(lead, client)
        output_rows.append(row)

        # Write incrementally so progress isn't lost on interruption
        os.makedirs(os.path.dirname(args.output) or ".", exist_ok=True)
        write_mode = "w" if i == 1 else "a"
        with open(args.output, write_mode, newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(row.keys()))
            if i == 1:
                w.writeheader()
            w.writerow(row)

        time.sleep(0.5)  # avoid hammering target sites in rapid succession

    print(f"\nDone. {len(output_rows)} rows written to {args.output}")


if __name__ == "__main__":
    main()
