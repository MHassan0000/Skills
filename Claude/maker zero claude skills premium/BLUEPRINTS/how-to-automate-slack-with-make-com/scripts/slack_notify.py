"""
slack_notify.py
Posts a Block Kit warm-lead notification to a Slack channel.
Mirrors the Make.com slack:CreateMessage node exactly.
"""
import os, json
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

_client = None

def _get_client():
    global _client
    if _client is None:
        token = os.environ.get("SLACK_BOT_TOKEN")
        if not token:
            raise EnvironmentError("SLACK_BOT_TOKEN env var is not set.")
        _client = WebClient(token=token)
    return _client

def post_warm_lead(
    first_name: str,
    last_name: str,
    reply_snippet: str,
    instantly_unibox_url: str = "https://app.instantly.ai/app/unibox",
    campaign_url: str = "https://app.instantly.ai/app/campaign/",
    campaign_label: str = "Instantly (Main)",
    username: str = "Lead Notifier",
    channel_id: str = None,
):
    """Post a Block Kit message to Slack for a warm (Positive) lead."""
    channel = channel_id or os.environ.get("SLACK_CHANNEL_ID")
    if not channel:
        raise EnvironmentError(
            "SLACK_CHANNEL_ID env var is not set (or pass channel_id explicitly)."
        )

    # Sanitize snippet: replace straight quotes with curly equivalent
    safe_snippet = reply_snippet.replace('"', "'")

    blocks = {
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": "A warm lead just came in!",
                    "emoji": True,
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*<{instantly_unibox_url}| {first_name} {last_name}>*",
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": safe_snippet,
                },
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*Sequence*\n<{campaign_url}|{campaign_label}>",
                    }
                ],
            },
        ]
    }

    client = _get_client()
    try:
        resp = client.chat_postMessage(
            channel=channel,
            username=username,
            mrkdwn=True,
            blocks=json.dumps(blocks["blocks"]),
        )
        return resp
    except SlackApiError as e:
        raise RuntimeError(f"Slack API error: {e.response['error']}") from e
