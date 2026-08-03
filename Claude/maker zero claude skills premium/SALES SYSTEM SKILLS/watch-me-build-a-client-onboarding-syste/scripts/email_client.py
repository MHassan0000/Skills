"""
email_client.py

Send the two onboarding emails via SMTP:
  1. Internal team notification (mirrors Make node 6 / email:ActionCreateDraft)
  2. Client welcome email with ClickUp dashboard link (mirrors Make node 7)

All connection params come from env vars — nothing hardcoded.
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def _smtp_conn():
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    port = int(os.environ.get("SMTP_PORT", "587"))
    user = os.environ.get("SMTP_USER")
    password = os.environ.get("SMTP_PASS")
    if not user or not password:
        raise EnvironmentError("SMTP_USER and SMTP_PASS must be set")
    conn = smtplib.SMTP(host, port)
    conn.starttls()
    conn.login(user, password)
    return conn, user


def send_team_notification(customer_email: str, customer_name: str, metadata: dict) -> None:
    """
    Internal team email — mirrors Make node 6 (email:ActionCreateDraft to team).
    """
    team_email = os.environ.get("TEAM_EMAIL")
    from_email = os.environ.get("FROM_EMAIL")
    if not team_email:
        raise EnvironmentError("TEAM_EMAIL must be set")

    meta_str = ", ".join(f"{k}: {v}" for k, v in (metadata or {}).items()) or "(none)"

    html_body = f"""Hello team,<br><br>
A new customer has just joined. Here is their information:<br>
- {customer_email}<br>
- {meta_str}<br>
- {customer_name}<br><br>
Thank you,<br>
System"""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "New Subscription Created"
    msg["From"] = from_email or team_email
    msg["To"] = team_email
    msg.attach(MIMEText(html_body, "html"))

    conn, _ = _smtp_conn()
    try:
        conn.sendmail(msg["From"], [team_email], msg.as_string())
    finally:
        conn.quit()


def send_welcome_email(
    client_email: str,
    first_name: str,
    dashboard_url: str,
    sender_name: str = "Your Team",
) -> None:
    """
    Client welcome email with ClickUp dashboard link — mirrors Make node 7.
    """
    from_email = os.environ.get("FROM_EMAIL")
    if not from_email:
        raise EnvironmentError("FROM_EMAIL must be set")

    html_body = f"""Hello {first_name},<br><br>
Thanks for trusting us with your project&mdash;can't wait to kick off and deliver something beautiful for you.<br><br>
Additional onboarding information&mdash;please review your dashboard, book a kickoff call, and read through the onboarding doc linked inside.<br><br>
<a href="{dashboard_url}">Here's your ClickUp Dashboard link.</a>
<br><br>
Thank you,<br>
{sender_name}"""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Welcome aboard!"
    msg["From"] = from_email
    msg["To"] = client_email
    msg.attach(MIMEText(html_body, "html"))

    conn, _ = _smtp_conn()
    try:
        conn.sendmail(from_email, [client_email], msg.as_string())
    finally:
        conn.quit()
