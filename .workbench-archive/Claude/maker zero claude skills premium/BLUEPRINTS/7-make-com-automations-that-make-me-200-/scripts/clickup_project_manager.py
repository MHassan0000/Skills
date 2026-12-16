#!/usr/bin/env python3
"""
clickup_project_manager.py
Make workflow: ClickUp Project Manager
Source nodes: clickup:getATask -> clickup:editATask (status updates)
              -> google-drive:createAFolder -> google-docs:createADocumentFromTemplate
              -> google-drive:shareAFileFolder -> harvest:createAProject
Local CSV: input rows = ClickUp task IDs to process,
           output = Google Drive folder URLs + Harvest project IDs.
Usage:
  python scripts/clickup_project_manager.py \
    --input data/input.csv \
    --output data/output.csv \
    [--dry-run]
Env vars required:
  CLICKUP_API_KEY
  GOOGLE_SA_JSON_PATH          (path to service account JSON file)
  GDRIVE_PROJECTS_FOLDER_ID    (parent folder ID in Drive for new project folders)
  GDRIVE_TEMPLATE_ID           (Google Doc template file ID)
  HARVEST_ACCOUNT_ID
  HARVEST_ACCESS_TOKEN
  HARVEST_CLIENT_ID            (default Harvest client ID for new projects)
"""
import argparse, json, os, sys, time
import urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


# ---------------------------------------------------------------------------
# ClickUp
# ---------------------------------------------------------------------------

def cu_request(method: str, path: str, body: dict | None = None) -> dict:
    key = os.environ["CLICKUP_API_KEY"]
    url = f"https://api.clickup.com/api/v2{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                  headers={"Authorization": key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def get_task(task_id: str) -> dict:
    return cu_request("GET", f"/task/{task_id}")


def update_task_status(task_id: str, status: str):
    cu_request("PUT", f"/task/{task_id}", {"status": status})


def add_comment(task_id: str, text: str):
    cu_request("POST", f"/task/{task_id}/comment", {"comment_text": text, "notify_all": False})


# ---------------------------------------------------------------------------
# Google Drive / Docs (via service account)
# ---------------------------------------------------------------------------

def gdrive_token() -> str:
    """Get access token from service account JSON."""
    import time as t, base64, hashlib, hmac
    sa_path = os.environ["GOOGLE_SA_JSON_PATH"]
    sa = json.load(open(sa_path))
    # Use google-auth library if available, else warn
    try:
        from google.oauth2 import service_account
        import google.auth.transport.requests
        creds = service_account.Credentials.from_service_account_file(
            sa_path, scopes=["https://www.googleapis.com/auth/drive"]
        )
        creds.refresh(google.auth.transport.requests.Request())
        return creds.token
    except ImportError:
        raise RuntimeError("Install google-auth: pip install google-auth")


def create_drive_folder(name: str, parent_id: str, token: str) -> str:
    payload = json.dumps({
        "name": name, "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }).encode()
    req = urllib.request.Request(
        "https://www.googleapis.com/drive/v3/files",
        data=payload, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["id"]


def copy_template(template_id: str, name: str, parent_id: str, token: str) -> str:
    payload = json.dumps({"name": name, "parents": [parent_id]}).encode()
    req = urllib.request.Request(
        f"https://www.googleapis.com/drive/v3/files/{template_id}/copy",
        data=payload, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["id"]


def share_file(file_id: str, token: str):
    payload = json.dumps({"role": "reader", "type": "anyone"}).encode()
    req = urllib.request.Request(
        f"https://www.googleapis.com/drive/v3/files/{file_id}/permissions",
        data=payload, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    urllib.request.urlopen(req).read()


# ---------------------------------------------------------------------------
# Harvest
# ---------------------------------------------------------------------------

def create_harvest_project(name: str, client_id: int) -> int:
    account_id = os.environ["HARVEST_ACCOUNT_ID"]
    token = os.environ["HARVEST_ACCESS_TOKEN"]
    payload = json.dumps({
        "name": name, "client_id": client_id,
        "is_active": True, "bill_by": "Hours", "budget_by": "Hours",
    }).encode()
    req = urllib.request.Request(
        "https://api.harvestapp.com/v2/projects",
        data=payload, method="POST",
        headers={"Authorization": f"Bearer {token}", "Harvest-Account-Id": account_id,
                 "Content-Type": "application/json", "User-Agent": "ProjectManager/1.0"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())["id"]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run(input_path: str, output_path: str, dry_run: bool):
    rows = read_rows(input_path)
    if not rows:
        print("No input rows. Add ClickUp task IDs to data/input.csv.")
        sys.exit(1)

    token = gdrive_token() if not dry_run else ""
    projects_folder = os.environ.get("GDRIVE_PROJECTS_FOLDER_ID", "")
    template_id = os.environ.get("GDRIVE_TEMPLATE_ID", "")
    harvest_client = int(os.environ.get("HARVEST_CLIENT_ID", 0))

    output_rows = []
    for row in rows:
        task_id = row.get("clickup_task_id", "")
        task_name = row.get("task_name", "New Project")
        print(f"Processing task: {task_id} ({task_name})")

        folder_url = ""
        doc_url = ""
        harvest_project_id = ""

        if not dry_run and task_id:
            update_task_status(task_id, "creating_project_folder")
            add_comment(task_id, "ProjectManager: starting setup...")

            folder_id = create_drive_folder(task_name, projects_folder, token)
            folder_url = f"https://drive.google.com/drive/folders/{folder_id}"

            update_task_status(task_id, "creating_google_doc")
            doc_id = copy_template(template_id, f"Brief: {task_name}", folder_id, token)
            share_file(doc_id, token)
            doc_url = f"https://docs.google.com/document/d/{doc_id}/edit"

            time.sleep(10)  # original workflow had a 10s delay before Harvest
            harvest_project_id = str(create_harvest_project(task_name, harvest_client))

            update_task_status(task_id, "setup_complete")
            add_comment(task_id, f"ProjectManager: done. Folder: {folder_url} | Doc: {doc_url} | Harvest: {harvest_project_id}")
            time.sleep(1)

        output_rows.append({
            "clickup_task_id": task_id,
            "task_name": task_name,
            "drive_folder_url": folder_url,
            "google_doc_url": doc_url,
            "harvest_project_id": harvest_project_id,
            "status": "setup_complete" if not dry_run and task_id else "dry_run",
        })

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} projects set up.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.dry_run)
