"""test_drive_live.py — minimal read-only live test for Google Drive API.

Uses the OAuth2 user token at ~/Business/active/config/token.json.
Tests only list (read-only). Does NOT copy, share, or modify any files.

Run from the skill root:
  python3 scripts/test_drive_live.py
"""
import os, sys, json

TOKEN_PATH = os.path.expanduser("~/Business/active/config/token.json")

print("=== Google Drive API — live read-only test ===")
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

    # 1. list files (proves auth + connectivity)
    resp = drive.files().list(
        pageSize=3,
        fields="files(id,name,mimeType,webViewLink)",
    ).execute()
    files = resp.get("files", [])
    print(f"  files().list() -> {len(files)} file(s)")
    for f in files:
        print(f"    {f['id']} | {f['mimeType']} | {f.get('webViewLink', 'no-link')[:60]}")

    # 2. about() to confirm user identity
    about = drive.about().get(fields="user(displayName,emailAddress)").execute()
    user = about.get("user", {})
    print(f"  Authenticated as: {user.get('displayName')} <{user.get('emailAddress')}>")

    print("PASS — Drive API reachable and responding correctly")
    sys.exit(0)

except Exception as e:
    print(f"FAIL — {e}")
    sys.exit(1)
