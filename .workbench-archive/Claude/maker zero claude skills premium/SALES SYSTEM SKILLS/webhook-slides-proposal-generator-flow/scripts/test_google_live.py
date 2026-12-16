"""test_google_live.py — minimal read-only live test for Google Drive + Slides APIs.

Uses the OAuth2 user token at active/config/token.json (Drive scope) for Drive.
Uses GOOGLE_APPLICATION_CREDENTIALS / GOOGLE_SERVICE_ACCOUNT for slides_client if available.

Run from the skill root:
  python3 scripts/test_google_live.py
"""
import os, sys, json

TOKEN_PATH = os.path.expanduser("~/Business/active/config/token.json")
CREDS_PATH = os.path.expanduser("~/Business/active/config/credentials.json")

results = {}

# ── 1. Drive API: list 1 file (read-only, proves connectivity + token) ────────
print("=== Google Drive API (OAuth2 token) ===")
try:
    import google.oauth2.credentials
    from googleapiclient.discovery import build

    tok = json.load(open(TOKEN_PATH))
    creds = google.oauth2.credentials.Credentials(
        token=tok["token"],
        refresh_token=tok["refresh_token"],
        token_uri=tok["token_uri"],
        client_id=tok["client_id"],
        client_secret=tok["client_secret"],
        scopes=tok["scopes"],
    )
    drive = build("drive", "v3", credentials=creds, cache_discovery=False)
    resp = drive.files().list(pageSize=1, fields="files(id,name,mimeType)").execute()
    files = resp.get("files", [])
    print(f"  OK — Drive API reachable. First file: {files[0] if files else '(no files)'}")
    results["drive_list"] = {"status": "PASS", "note": f"Listed {len(files)} file(s)"}

except Exception as e:
    print(f"  FAIL — {e}")
    results["drive_list"] = {"status": "FAIL", "error": str(e)}

# ── 2. slides_client._creds() with GOOGLE_APPLICATION_CREDENTIALS ────────────
print("\n=== slides_client._creds() (service account path) ===")
sa_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT") or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
if not sa_path:
    print("  SKIP — neither GOOGLE_SERVICE_ACCOUNT nor GOOGLE_APPLICATION_CREDENTIALS is set")
    results["slides_sa_creds"] = {"status": "SKIP", "note": "env var not set"}
else:
    # Resolve relative path
    if not os.path.isabs(sa_path):
        sa_path = os.path.join(os.path.expanduser("~/Business"), sa_path)
    print(f"  Trying path: {sa_path}")
    try:
        creds_data = json.load(open(sa_path))
        cred_type = creds_data.get("type", "unknown")
        print(f"  Credentials file type: {cred_type}")
        if cred_type == "service_account":
            from google.oauth2 import service_account
            from googleapiclient.discovery import build
            scopes = ["https://www.googleapis.com/auth/drive"]
            sa_creds = service_account.Credentials.from_service_account_file(sa_path, scopes=scopes)
            drive_sa = build("drive", "v3", credentials=sa_creds, cache_discovery=False)
            resp = drive_sa.about().get(fields="user").execute()
            print(f"  OK — service account connected, user: {resp.get('user', {}).get('emailAddress', '?')}")
            results["slides_sa_creds"] = {"status": "PASS", "note": "Service account authenticated"}
        else:
            print(f"  FAIL — credentials file is type '{cred_type}', not 'service_account'.")
            print("  slides_client.py requires a service-account JSON; the available file is an OAuth2 'installed' app credential.")
            print("  slides_client._creds() would raise ValueError when called.")
            results["slides_sa_creds"] = {
                "status": "FAIL",
                "note": f"GOOGLE_APPLICATION_CREDENTIALS points to OAuth2 '{cred_type}' file, not service_account. "
                        "slides_client.py requires a service account JSON. "
                        "Set GOOGLE_SERVICE_ACCOUNT to a service-account JSON to enable Google Slides/Drive write operations."
            }
    except Exception as e:
        print(f"  ERROR — {e}")
        results["slides_sa_creds"] = {"status": "FAIL", "error": str(e)}

# ── 3. Slides API scope check ─────────────────────────────────────────────────
print("\n=== Google Slides API scope check ===")
tok_data = json.load(open(TOKEN_PATH))
scopes = tok_data.get("scopes", [])
slides_scope = "https://www.googleapis.com/auth/presentations"
if slides_scope in scopes:
    print("  presentations scope PRESENT in OAuth2 token")
    results["slides_scope"] = {"status": "PASS"}
else:
    print(f"  presentations scope NOT in token scopes: {scopes}")
    results["slides_scope"] = {
        "status": "FAIL",
        "note": "OAuth2 token lacks presentations scope; Slides API write ops require re-auth with that scope added."
    }

print("\n=== Summary ===")
for k, v in results.items():
    print(f"  {k}: {v['status']} — {v.get('note', v.get('error', ''))}")

sys.exit(0)
