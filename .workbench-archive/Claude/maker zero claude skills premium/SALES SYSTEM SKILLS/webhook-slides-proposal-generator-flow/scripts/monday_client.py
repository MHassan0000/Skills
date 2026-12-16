"""monday_client.py — Monday.com API helpers (GraphQL).

Env vars:
  MONDAY_API_KEY   — Monday personal API token (no Bearer prefix needed by Monday's API)
"""
import os, requests, json

MONDAY_API_URL = "https://api.monday.com/v2"


def _headers():
    key = os.environ["MONDAY_API_KEY"]
    # API-Version 2023-10 was deprecated 2026-02-15; use 2026-04 (current stable).
    return {"Authorization": key, "Content-Type": "application/json", "API-Version": "2026-04"}


def get_item(pulse_id: int) -> dict:
    """Fetch a Monday item by ID. Returns the item dict with column_values."""
    query = """
    query ($id: [ID!]) {
      items(ids: $id) {
        id
        name
        created_at
        updated_at
        state
        board { id }
        group { id title }
        column_values { id column { title } value text type }
        subitems { id name }
      }
    }
    """
    resp = requests.post(
        MONDAY_API_URL,
        headers=_headers(),
        json={"query": query, "variables": {"id": [str(pulse_id)]}},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    items = data.get("data", {}).get("items", [])
    if not items:
        raise ValueError(f"Monday item {pulse_id} not found")
    return items[0]


def update_item_columns(board_id: str, item_id: int, column_values: dict) -> dict:
    """Set multiple column values on a Monday item.

    column_values should be a dict matching Monday's column_values JSON format,
    e.g. {"link": {"url": "https://...", "text": ""}, "status": {"index": 5}}
    """
    mutation = """
    mutation ($board_id: ID!, $item_id: ID!, $column_values: JSON!) {
      change_multiple_column_values(
        board_id: $board_id,
        item_id: $item_id,
        column_values: $column_values,
        create_labels_if_missing: false
      ) {
        id
        name
      }
    }
    """
    resp = requests.post(
        MONDAY_API_URL,
        headers=_headers(),
        json={
            "query": mutation,
            "variables": {
                "board_id": str(board_id),
                "item_id": str(item_id),
                "column_values": json.dumps(column_values),
            },
        },
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()
