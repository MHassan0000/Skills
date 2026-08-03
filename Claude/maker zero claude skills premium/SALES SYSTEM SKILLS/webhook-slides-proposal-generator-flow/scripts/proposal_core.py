"""proposal_core.py — orchestrates one proposal generation cycle.

Given a Monday pulse_id (or explicit company_name + role_name), this:
  1. Fetches item from Monday (if pulse_id provided)
  2. Copies + fills the Slides template
  3. Shares the deck with anyone-writer
  4. Writes shareLink + sets Stage=Discovery back on the Monday item
  5. Returns a result dict

Used by run_single.py, run_batch.py, and run_webhook_server.py.
"""
import os
from monday_client import get_item, update_item_columns
from slides_client import copy_and_fill_template, share_file_anyone_writer

MONDAY_BOARD_ID = os.environ.get("MONDAY_BOARD_ID", "6057998606")


def _extract_role(item: dict) -> str:
    """Pull the role/title text out of column_values.

    Uses the nested column { title } structure returned by Monday API 2026-04+.
    Falls back to the first non-empty text column when no role-like header is found.
    """
    for cv in item.get("column_values", []):
        col_title = (cv.get("column") or {}).get("title", "").lower()
        if col_title in ("role", "title", "position", "job title"):
            return cv.get("text", "") or cv.get("value", "")
    # Fallback: return first non-empty text column that isn't the item name
    for cv in item.get("column_values", []):
        t = cv.get("text", "")
        if t and t != item.get("name", ""):
            return t
    return ""


def run_for_pulse(pulse_id: int) -> dict:
    """Full pipeline for a single Monday item. Returns result dict."""
    # Step 1: fetch Monday item
    item = get_item(pulse_id)
    company_name = item["name"]
    role_name = _extract_role(item)

    return run_for_names(pulse_id=pulse_id, company_name=company_name, role_name=role_name)


def run_for_names(pulse_id: int | None, company_name: str, role_name: str) -> dict:
    """Create deck and (if pulse_id provided) write back to Monday."""
    # Step 2+3: copy template, fill placeholders, share
    file_meta = copy_and_fill_template(company_name, role_name)
    share_link = share_file_anyone_writer(file_meta["id"])

    result = {
        "pulse_id": str(pulse_id) if pulse_id else "",
        "company_name": company_name,
        "role_name": role_name,
        "slides_id": file_meta["id"],
        "share_link": share_link,
        "status": "ok",
    }

    # Step 4: write back to Monday (only when API key is available)
    if pulse_id and os.environ.get("MONDAY_API_KEY"):
        update_item_columns(
            board_id=MONDAY_BOARD_ID,
            item_id=pulse_id,
            column_values={
                "link": {"url": share_link, "text": ""},
                "status": {"index": 5},  # Discovery
            },
        )

    return result
