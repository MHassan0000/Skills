"""
create_pandadoc.py
Creates a PandaDoc document from the SALES: SYSTEMS PROPOSAL TEMPLATE.
Populates all tokens (client info, problem/solution pitch, milestones, timelines) and pricing tables.

Maps to Make.com node 90 (pandadoc:createADocuments, "Send Proposal")
PandaDoc API docs: https://developers.pandadoc.com/reference/create-document
"""
import os, json, requests

PANDADOC_API_BASE = "https://api.pandadoc.com/public/v1"


def create_document(
    proposal: dict,
    milestones: dict,
    client_first_name: str,
    client_last_name: str,
    client_email: str,
    client_company: str,
    project_price: float,
    platform_costs: float,
    template_id: str = None,
) -> dict:
    """
    Creates a PandaDoc document from the proposal template.
    Returns the PandaDoc API response (includes id, status, links).
    """
    api_key = os.environ["PANDADOC_API_KEY"]
    template_id = template_id or os.environ.get("PANDADOC_TEMPLATE_ID", "dbmxWR7jB6y3E6TzdC2buT")

    sender_first = os.environ.get("SENDER_FIRST_NAME", "Nick")
    sender_last = os.environ.get("SENDER_LAST_NAME", "Saraev")
    sender_email = os.environ.get("SENDER_EMAIL", "info@leftclick.ai")
    sender_company = os.environ.get("SENDER_COMPANY", "LeftClick")

    # Milestone/timeline tokens — node 90 maps all 4 (and repeats timeline-4 for slots 5+6)
    tokens = {
        "Client.Email": client_email,
        "Sender.Email": sender_email,
        "Client.Company": client_company,
        "Sender.Company": sender_company,
        "Client.LastName": client_last_name,
        "Client.Solution": proposal.get("solutionPitch", ""),
        "Sender.LastName": sender_last,
        "Client.FirstName": client_first_name,
        "Client.Timeline1": milestones.get("timeline-1", ""),
        "Client.Timeline2": milestones.get("timeline-2", ""),
        "Client.Timeline3": milestones.get("timeline-3", ""),
        "Client.Timeline4": milestones.get("timeline-4", ""),
        "Client.Timeline5": milestones.get("timeline-4", ""),  # repeats as in source
        "Client.Timeline6": milestones.get("timeline-4", ""),  # repeats as in source
        "Sender.FirstName": sender_first,
        "client.timeline1": milestones.get("timeline-1", ""),  # lowercase token also in template
        "Client.Milestone1": milestones.get("milestone-1", ""),
        "Client.Milestone2": milestones.get("milestone-2", ""),
        "Client.Milestone3": milestones.get("milestone-3", ""),
        "Client.Milestone4": milestones.get("milestone-4", ""),
        "Client.ProblemArea": proposal.get("problemPitch", ""),
        "Client.ProjectDescription": proposal.get("title", ""),
    }

    # Convert flat token dict to PandaDoc API format: list of {name, value}
    tokens_list = [{"name": k, "value": v} for k, v in tokens.items()]

    # Role name must match the template's defined role exactly (case-sensitive).
    # Default template dbmxWR7jB6y3E6TzdC2buT uses role "Client".
    # If you change the template, verify roles via GET /templates/{id}/details.
    recipient_role = os.environ.get("PANDADOC_RECIPIENT_ROLE", "Client")

    payload = {
        "name": proposal.get("title", f"Proposal for {client_company}"),
        "template_uuid": template_id,
        "tags": [],
        "recipients": [
            {
                "email": client_email,
                "first_name": client_first_name,
                "last_name": client_last_name,
                "role": recipient_role,
            }
        ],
        "tokens": tokens_list,
        "fields": {},
        "pricing_tables": [
            {
                "name": "Pricing Table 1",
                "options": {"currency": "USD"},
                "sections": [
                    {
                        "title": "Hidden",
                        "default": True,
                        "rows": [
                            {
                                "data": {
                                    "qty": "1",
                                    "name": f"{proposal.get('title', 'Project')} (total)",
                                    "price": float(project_price),
                                },
                                "options": {
                                    "optional": False,
                                    "qty_editable": False,
                                    "optional_selected": False,
                                },
                            }
                        ],
                    }
                ],
            },
            {
                "name": "Pricing Table 2",
                "options": {"currency": "USD"},
                "sections": [
                    {
                        "title": "Hidden",
                        "default": True,
                        "rows": [
                            {
                                "data": {
                                    "qty": "1",
                                    "name": proposal.get("platformList", "Platforms"),
                                    "price": float(platform_costs) if platform_costs else 0.0,
                                },
                                "options": {
                                    "optional": False,
                                    "qty_editable": False,
                                    "optional_selected": False,
                                },
                            }
                        ],
                    }
                ],
            },
        ],
    }

    headers = {
        "Authorization": f"API-Key {api_key}",
        "Content-Type": "application/json",
    }

    resp = requests.post(
        f"{PANDADOC_API_BASE}/documents",
        headers=headers,
        json=payload,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


if __name__ == "__main__":
    # Quick smoke test with env vars set
    sample_proposal = {
        "title": "Test Proposal",
        "problemPitch": "Test problem",
        "solutionPitch": "Test solution",
        "platformList": "Make.com",
    }
    sample_milestones = {
        "milestone-1": "Discovery", "timeline-1": "3 days",
        "milestone-2": "Build", "timeline-2": "7 days",
        "milestone-3": "Test", "timeline-3": "3 days",
        "milestone-4": "Launch", "timeline-4": "1 day",
    }
    result = create_document(
        proposal=sample_proposal,
        milestones=sample_milestones,
        client_first_name="Jane",
        client_last_name="Doe",
        client_email="jane@example.com",
        client_company="Example Corp",
        project_price=5000,
        platform_costs=200,
    )
    print(json.dumps(result, indent=2))
