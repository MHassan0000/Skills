"""
slides_builder.py
Copies a Google Slides template, then does a batchUpdate to replace all
{{placeholder}} text with the generated copy values.

Returns the new presentation's file ID and web link.

Usage:
    from slides_builder import build_slide
    slide_id, slide_url = build_slide(copy_dict, title="My Lead Magnet")
"""

import os
from googleapiclient.discovery import build
from google.oauth2.service_account import Credentials

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/presentations",
]

# Map from copy dict keys to the placeholder text in the template.
# The original Make flow used {{fieldName}} via the google-slides createPresentation
# "copy + replace" module. We replicate the same replacements here.
FIELD_NAMES = [
    "title", "subheading",
    "sectionOneHeading", "sectionTwoHeading", "sectionThreeHeading",
    "sectionFourHeading", "sectionFiveHeading",
    "sectionOneParagraph", "sectionOneBulletOne", "sectionOneBulletTwo",
    "sectionTwoSubheadingOne", "sectionTwoSubheadingTwo",
    "sectionTwoParagraphOne", "sectionTwoParagraphTwo",
    "sectionThreeSubheadingOne", "sectionThreeSubheadingTwo", "sectionThreeSubheadingThree",
    "sectionThreeParagraphOne", "sectionThreeParagraphTwo", "sectionThreeParagraphThree",
    "sectionFourSubheadingOne", "sectionFourSubheadingTwo",
    "sectionFourSubheadingThree", "sectionFourSubheadingFour",
    "sectionFourParagraphOne", "sectionFourParagraphTwo",
    "sectionFourParagraphThree", "sectionFourParagraphFour",
    "sectionFiveSubheadingOne", "sectionFiveSubheadingTwo",
    "sectionFiveSubheadingThree", "sectionFiveSubheadingFour",
    "sectionFiveSubheadingFive", "sectionFiveSubheadingSix",
    "sectionFiveParagraphOne", "sectionFiveParagraphTwo",
    "sectionFiveParagraphThree", "sectionFiveParagraphFour",
    "sectionFiveParagraphFive", "sectionFiveParagraphSix",
]


def _creds():
    return Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=SCOPES
    )


def build_slide(copy: dict, title: str = "Lead Magnet") -> tuple[str, str]:
    """
    Copy the template, replace placeholders, return (file_id, web_view_link).
    """
    creds = _creds()
    drive = build("drive", "v3", credentials=creds)
    slides = build("slides", "v1", credentials=creds)

    template_id = os.environ["GOOGLE_SLIDES_TEMPLATE_ID"]

    # Step 1: copy the template
    copied = drive.files().copy(
        fileId=template_id,
        body={"name": title},
        fields="id,webViewLink",
    ).execute()

    file_id = copied["id"]
    web_link = copied.get("webViewLink", f"https://docs.google.com/presentation/d/{file_id}/edit")

    # Step 2: replace all placeholders via batchUpdate
    requests = []
    for field in FIELD_NAMES:
        value = copy.get(field, "")
        if value:
            requests.append({
                "replaceAllText": {
                    "containsText": {"text": "{{" + field + "}}", "matchCase": False},
                    "replaceText": value,
                }
            })

    if requests:
        slides.presentations().batchUpdate(
            presentationId=file_id,
            body={"requests": requests},
        ).execute()

    return file_id, web_link


if __name__ == "__main__":
    import json, sys
    copy_path = sys.argv[1] if len(sys.argv) > 1 else "data/sample_copy.json"
    with open(copy_path) as f:
        copy = json.load(f)
    fid, url = build_slide(copy, title=copy.get("title", "Lead Magnet"))
    print(f"file_id: {fid}\nurl: {url}")
