"""slides_client.py — Google Slides + Drive helpers, with local .pptx fallback.

DEFAULT (no Google credentials configured):
  Proposals are written as .pptx files to ./output/  using python-pptx.
  copy_and_fill_template() returns {"id": "<filename>", "name": "Proposal for ..."}
  share_file_anyone_writer() returns a file:// URI to the local file.

GOOGLE MODE (opt-in):
  Set GOOGLE_SERVICE_ACCOUNT to a service-account JSON file with Drive + Slides scopes.
  The skill will copy the Slides template, replace placeholders, and share the deck.

Env vars:
  GOOGLE_SERVICE_ACCOUNT   — path to service-account JSON (enables Google mode)
  SLIDES_TEMPLATE_ID       — source presentation to copy (Google mode only)
  OUTPUT_FOLDER_ID         — Drive folder for new decks (Google mode, optional)
  LOCAL_OUTPUT_DIR         — directory for local .pptx files (default: ./output)
"""
import os, re

_DEFAULT_TEMPLATE_ID = "1r8OLMI3H057RmbTLCtD5zl7B0xVtW_gkcDL-tSq1cJA"

_SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/presentations",
]


def _is_local_mode() -> bool:
    sa_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT", "").strip()
    return not sa_path


# ── local .pptx helpers ───────────────────────────────────────────────────────

def _safe_filename(s: str) -> str:
    return re.sub(r"[^\w\s-]", "", s).strip().replace(" ", "_")[:80]


def _local_output_dir() -> str:
    d = os.environ.get("LOCAL_OUTPUT_DIR", "output")
    os.makedirs(d, exist_ok=True)
    return d


def _build_local_pptx(company_name: str, role_name: str) -> str:
    """Create a minimal .pptx outline and return the file path."""
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    slide_layout = prs.slide_layouts[0]  # title slide

    # Slide 1 — title
    slide = prs.slides.add_slide(slide_layout)
    slide.shapes.title.text = f"Proposal for {company_name}"
    if slide.placeholders and len(slide.placeholders) > 1:
        slide.placeholders[1].text = role_name

    # Slide 2 — overview placeholder
    blank_layout = prs.slide_layouts[6]  # blank
    slide2 = prs.slides.add_slide(blank_layout)
    txBox = slide2.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(5))
    tf = txBox.text_frame
    tf.word_wrap = True
    tf.text = (
        f"Company: {company_name}\n"
        f"Role: {role_name}\n\n"
        "[Add proposal content here]"
    )

    fname = f"Proposal_for_{_safe_filename(company_name)}.pptx"
    fpath = os.path.join(_local_output_dir(), fname)
    prs.save(fpath)
    return os.path.abspath(fpath)


# ── Google helpers ────────────────────────────────────────────────────────────

def _creds():
    from google.oauth2 import service_account
    sa_path = os.environ.get("GOOGLE_SERVICE_ACCOUNT", "").strip()
    if not sa_path:
        raise EnvironmentError(
            "Set GOOGLE_SERVICE_ACCOUNT to a service-account JSON path with Drive + Slides scopes. "
            "Without it, the skill runs in local mode (writes .pptx files to ./output/)."
        )
    return service_account.Credentials.from_service_account_file(sa_path, scopes=_SCOPES)


def _drive():
    from googleapiclient.discovery import build
    return build("drive", "v3", credentials=_creds(), cache_discovery=False)


def _slides():
    from googleapiclient.discovery import build
    return build("slides", "v1", credentials=_creds(), cache_discovery=False)


# ── public API ────────────────────────────────────────────────────────────────

def copy_and_fill_template(company_name: str, role_name: str) -> dict:
    """Create a proposal deck for company_name/role_name.

    Local mode (default): writes a .pptx to ./output/ — no credentials needed.
    Google mode: copies the Slides template, replaces placeholders, returns Drive file metadata.
    """
    if _is_local_mode():
        fpath = _build_local_pptx(company_name, role_name)
        return {"id": os.path.basename(fpath), "name": f"Proposal for {company_name}", "local_path": fpath}

    # Google Slides path
    template_id = os.environ.get("SLIDES_TEMPLATE_ID", _DEFAULT_TEMPLATE_ID)
    folder_id = os.environ.get("OUTPUT_FOLDER_ID", "")

    drive = _drive()

    copy_body = {"name": f"Proposal for {company_name}"}
    if folder_id:
        copy_body["parents"] = [folder_id]

    copied = drive.files().copy(fileId=template_id, body=copy_body).execute()
    new_id = copied["id"]

    slides_svc = _slides()
    requests_body = [
        {
            "replaceAllText": {
                "containsText": {"text": "{{companyName}}", "matchCase": False},
                "replaceText": company_name,
            }
        },
        {
            "replaceAllText": {
                "containsText": {"text": "{{roleName}}", "matchCase": False},
                "replaceText": role_name,
            }
        },
    ]
    slides_svc.presentations().batchUpdate(
        presentationId=new_id, body={"requests": requests_body}
    ).execute()

    return {"id": new_id, "name": f"Proposal for {company_name}"}


def share_file_anyone_writer(file_id: str) -> str:
    """Return a shareable link for the proposal.

    Local mode: returns a file:// URI pointing to the .pptx in ./output/.
    Google mode: sets Drive permission to anyone-with-link writer, returns webViewLink.
    """
    if _is_local_mode():
        fpath = os.path.abspath(os.path.join(_local_output_dir(), file_id))
        return f"file://{fpath}"

    drive = _drive()
    drive.permissions().create(
        fileId=file_id,
        body={"type": "anyone", "role": "writer", "allowFileDiscovery": False},
        fields="id",
    ).execute()
    meta = drive.files().get(fileId=file_id, fields="webViewLink").execute()
    return meta["webViewLink"]
