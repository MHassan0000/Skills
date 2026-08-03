"""
generate_proposal_doc.py
Replicates the "Generate Google Doc Proposal" sub-workflow.

Flow (default — local):
  1. Call OpenAI to get structured proposal JSON (titleOfSystem, briefExplanationOfSystem, etc.)
  2. Render the proposal as a local .md file in data/proposals/<title>.md
  3. Return the file path as "url"

Flow (Google Docs — opt-in):
  1. Same OpenAI step
  2. Copy the user's Google Doc template via Drive API
  3. Make the copy publicly readable (share)
  4. Replace {{placeholders}} in the doc via Docs API
  5. Return the Google Doc URL

Env vars required (always):
  OPENAI_API_KEY

Env vars required only for Google Docs (both must be set to enable Google path):
  GOOGLE_APPLICATION_CREDENTIALS   path to service-account JSON (type=service_account)
  PROPOSAL_TEMPLATE_DOC_ID         Google Doc ID of the template (without the URL cruft)

Optional:
  PROPOSAL_DRIVE_FOLDER_ID         Google Drive folder to drop copied docs into
"""

import os, json, sys, re
from openai import OpenAI

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SYSTEM_PROMPT = "You are a helpful, intelligent proposal writer."

USER_TEMPLATE = """\
I'm an automation specialist applying to jobs on freelance platforms.

Your task is to take as input an Upwork job description and return as output JSON for a customized proposal (which I'll upload to Google Docs).

High-performing proposals are typically templated as follows:

```
# {{titleOfSystem}}
## {{briefExplanationOfSystem}}

Hi. As mentioned, I'm so confident I'm the right fit for this I went ahead and created a proposal for you, including a step-by-step of how I'd do it.

I've done the below many times and working with {{specificPartOfTheirRequest}} is actually one of my favorite things to do. Talk about serendipity!

Anyway, here's how we'll build {{paraphrasedSystem}}:
{{stepByStepBulletPoints}}

So basically, {{leftToRightFlowWithArrows}}.

A little about me:
{{aboutMeBulletPoints}}
```

Output your results in JSON using this schema exactly:
{{
  "titleOfSystem": "...",
  "briefExplanationOfSystem": "...",
  "specificPartOfTheirRequest": "...",
  "paraphrasedSystem": "...",
  "stepByStepBulletPoints": "...",
  "leftToRightFlowWithArrows": "...",
  "aboutMeBulletPoints": "..."
}}

About me:
{about_me}

Job description:
{job_description}
"""


def _openai_proposal(job_description: str, about_me: str, model: str = "gpt-4o-mini") -> dict:
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    response = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_TEMPLATE.format(
                about_me=about_me,
                job_description=job_description,
            )},
        ],
    )
    return json.loads(response.choices[0].message.content)


def _local_md_file(proposal: dict, output_dir: str) -> str:
    """Render proposal as a local .md file. Returns the absolute file path."""
    title = proposal.get("titleOfSystem", "proposal")
    safe_title = re.sub(r"[^\w\s-]", "", title).strip().replace(" ", "_")[:80] or "proposal"

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{safe_title}.md")

    content = (
        f"# {proposal.get('titleOfSystem', '')}\n"
        f"## {proposal.get('briefExplanationOfSystem', '')}\n\n"
        "Hi. As mentioned, I'm so confident I'm the right fit for this I went ahead and "
        "created a proposal for you, including a step-by-step of how I'd do it.\n\n"
        f"I've done the below many times and working with "
        f"{proposal.get('specificPartOfTheirRequest', '')} is actually one of my favorite "
        "things to do. Talk about serendipity!\n\n"
        f"Anyway, here's how we'll build {proposal.get('paraphrasedSystem', '')}:\n"
        f"{proposal.get('stepByStepBulletPoints', '')}\n\n"
        f"So basically, {proposal.get('leftToRightFlowWithArrows', '')}.\n\n"
        "A little about me:\n"
        f"{proposal.get('aboutMeBulletPoints', '')}\n"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)

    return os.path.abspath(path)


def _google_doc_url(proposal: dict) -> str:
    """Copy template, fill placeholders, return public URL."""
    from googleapiclient.discovery import build
    from google.oauth2 import service_account

    creds = service_account.Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"],
        scopes=[
            "https://www.googleapis.com/auth/drive",
            "https://www.googleapis.com/auth/documents",
        ],
    )
    drive = build("drive", "v3", credentials=creds)
    docs  = build("docs",  "v1", credentials=creds)

    template_id = os.environ["PROPOSAL_TEMPLATE_DOC_ID"]

    # 1. Copy the template
    copy_body = {"name": proposal["titleOfSystem"]}
    folder_id = os.environ.get("PROPOSAL_DRIVE_FOLDER_ID")
    if folder_id:
        copy_body["parents"] = [folder_id]
    copied = drive.files().copy(fileId=template_id, body=copy_body).execute()
    doc_id = copied["id"]

    # 2. Share publicly (reader)
    drive.permissions().create(
        fileId=doc_id,
        body={"type": "anyone", "role": "reader"},
    ).execute()

    # 3. Replace all placeholders
    replacements = {
        "{{titleOfSystem}}":              proposal.get("titleOfSystem", ""),
        "{{briefExplanationOfSystem}}":   proposal.get("briefExplanationOfSystem", ""),
        "{{specificPartOfTheirRequest}}": proposal.get("specificPartOfTheirRequest", ""),
        "{{paraphrasedSystem}}":          proposal.get("paraphrasedSystem", ""),
        "{{stepByStepBulletPoints}}":     proposal.get("stepByStepBulletPoints", ""),
        "{{leftToRightFlowWithArrows}}":  proposal.get("leftToRightFlowWithArrows", ""),
        "{{aboutMeBulletPoints}}":        proposal.get("aboutMeBulletPoints", ""),
    }
    requests = [
        {
            "replaceAllText": {
                "containsText": {"text": k, "matchCase": True},
                "replaceText": v,
            }
        }
        for k, v in replacements.items()
    ]
    docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()

    return f"https://docs.google.com/document/d/{doc_id}/edit"


def generate(
    job_description: str,
    about_me: str,
    local: bool = False,
    output_dir: str = None,
) -> dict:
    """
    Returns dict with keys: proposal_json (dict), url (str).

    local=True  → writes data/proposals/<title>.md and returns the absolute path as url.
    local=False → copies Google Doc template, fills placeholders, returns Google Doc URL.

    output_dir is only used in local mode; defaults to data/proposals/ under the skill root.
    """
    if output_dir is None:
        output_dir = os.path.join(SKILL_ROOT, "data", "proposals")

    proposal = _openai_proposal(job_description, about_me)
    if local:
        path = _local_md_file(proposal, output_dir)
        return {"proposal_json": proposal, "url": path}
    url = _google_doc_url(proposal)
    return {"proposal_json": proposal, "url": url}


if __name__ == "__main__":
    local_mode = "--local" in sys.argv
    jd = next((a for a in sys.argv[1:] if not a.startswith("--")),
               "Build me an n8n workflow that scrapes leads and sends emails.")
    about = "I build automation systems. I've grown companies from $10K to $92K/mo in 12 months."
    result = generate(jd, about, local=local_mode)
    print(json.dumps(result, indent=2))
