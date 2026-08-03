"""
drive_share.py
Sets a Google Drive file to "anyone with the link can view" (reader + anyone).
Returns the share link.

Maps to Make node 11: google-drive:shareAFileFolder
  role=reader, type=anyone, allowFileDiscovery=false

Usage:
    from drive_share import share_file
    share_link = share_file(file_id)
"""

import os
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials

SCOPES = ["https://www.googleapis.com/auth/drive"]


def _creds():
    return Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=SCOPES
    )


def share_file(file_id: str) -> str:
    """Grant anyone-with-link reader access. Returns the web view link."""
    creds = _creds()
    drive = build("drive", "v3", credentials=creds)

    drive.permissions().create(
        fileId=file_id,
        body={
            "role": "reader",
            "type": "anyone",
            "allowFileDiscovery": False,
        },
        fields="id",
    ).execute()

    meta = drive.files().get(
        fileId=file_id,
        fields="webViewLink",
    ).execute()

    return meta.get("webViewLink", f"https://docs.google.com/presentation/d/{file_id}/edit")


if __name__ == "__main__":
    import sys
    fid = sys.argv[1]
    print(share_file(fid))
