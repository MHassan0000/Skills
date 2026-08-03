"""
trello_ops.py — Trello API helpers for the payment-completed skill.

Env vars required:
  TRELLO_API_KEY
  TRELLO_TOKEN
"""
import os, sys, argparse, requests
from datetime import datetime, timedelta, timezone

BASE = "https://api.trello.com/1"

def _auth():
    key = os.environ.get("TRELLO_API_KEY")
    token = os.environ.get("TRELLO_TOKEN")
    if not key or not token:
        raise EnvironmentError("TRELLO_API_KEY and TRELLO_TOKEN must be set.")
    return {"key": key, "token": token}

def create_board(company_name: str) -> dict:
    """Create a new Trello board named '{company_name} Board'. Returns board info."""
    params = {
        **_auth(),
        "name": f"{company_name} Board",
        "prefs_permissionLevel": "public",
        "prefs_voting": "public",
        "prefs_comments": "public",
        "prefs_invitations": "admins",
        "prefs_selfJoin": "true",
        "prefs_background": "sky",
        "defaultLists": "true",
    }
    r = requests.post(f"{BASE}/boards/", params=params)
    r.raise_for_status()
    data = r.json()
    return {"id": data["id"], "url": data["url"], "shortUrl": data["shortUrl"]}

def get_first_list(board_id: str) -> dict:
    """Return the first list on a board."""
    params = {**_auth(), "filter": "all", "limit": "1"}
    r = requests.get(f"{BASE}/boards/{board_id}/lists", params=params)
    r.raise_for_status()
    lists = r.json()
    if not lists:
        raise ValueError(f"No lists found on board {board_id}")
    return {"id": lists[0]["id"], "name": lists[0]["name"]}

def create_card(list_id: str, name: str, description: str, position: str, due_days: int) -> dict:
    """Create a card on the given list. due_days is relative to now."""
    due_dt = datetime.now(timezone.utc) + timedelta(days=due_days)
    params = {
        **_auth(),
        "idList": list_id,
        "name": name,
        "desc": description,
        "pos": position,
        "due": due_dt.isoformat(),
        "dueComplete": "false",
    }
    r = requests.post(f"{BASE}/cards", params=params)
    r.raise_for_status()
    data = r.json()
    return {"id": data["id"], "url": data["url"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd")

    p_board = sub.add_parser("create_board")
    p_board.add_argument("--company_name", required=True)

    p_list = sub.add_parser("get_first_list")
    p_list.add_argument("--board_id", required=True)

    p_card = sub.add_parser("create_card")
    p_card.add_argument("--list_id", required=True)
    p_card.add_argument("--name", required=True)
    p_card.add_argument("--description", default="")
    p_card.add_argument("--position", default="top")
    p_card.add_argument("--due_days", type=int, default=2)

    args = parser.parse_args()

    if args.cmd == "create_board":
        import json; print(json.dumps(create_board(args.company_name)))
    elif args.cmd == "get_first_list":
        import json; print(json.dumps(get_first_list(args.board_id)))
    elif args.cmd == "create_card":
        import json; print(json.dumps(create_card(
            args.list_id, args.name, args.description, args.position, args.due_days
        )))
    else:
        parser.print_help(); sys.exit(1)
