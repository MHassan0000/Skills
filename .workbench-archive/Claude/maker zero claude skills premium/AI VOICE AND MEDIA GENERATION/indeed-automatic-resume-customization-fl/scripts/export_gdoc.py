"""
export_gdoc.py — optional Google Docs export.

Creates one Google Doc per customized resume, returns the webViewLink.
Only runs if GOOGLE_APPLICATION_CREDENTIALS is set.
Auth: GOOGLE_APPLICATION_CREDENTIALS (service account JSON path)
"""
import os

def export_to_gdoc(title: str, markdown_content: str) -> str:
    """
    Creates a Google Doc with the given markdown content (converted to HTML).
    Returns the webViewLink URL, or empty string if credentials not configured.
    """
    creds_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    if not creds_path or not os.path.exists(creds_path):
        return ""

    try:
        import markdown as md_lib
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        SCOPES = ["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/documents"]
        creds = service_account.Credentials.from_service_account_file(creds_path, scopes=SCOPES)

        # Convert markdown to HTML
        html_content = md_lib.markdown(markdown_content, extensions=["extra"])

        # Create the doc via Drive API (upload as HTML, Google converts it)
        drive_service = build("drive", "v3", credentials=creds)

        folder_id = os.environ.get("GOOGLE_DRIVE_FOLDER_ID", "root")

        file_metadata = {
            "name": title,
            "mimeType": "application/vnd.google-apps.document",
            "parents": [folder_id],
        }

        from googleapiclient.http import MediaInMemoryUpload
        media = MediaInMemoryUpload(
            html_content.encode("utf-8"),
            mimetype="text/html",
            resumable=False,
        )

        doc = drive_service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id,webViewLink",
        ).execute()

        return doc.get("webViewLink", "")

    except ImportError as e:
        print(f"[export_gdoc] Missing dependency: {e}. Install with: pip install google-api-python-client markdown")
        return ""
    except Exception as e:
        print(f"[export_gdoc] Export failed: {e}")
        return ""
