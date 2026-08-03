"""email_sender.py — send a single HTML email via SMTP."""
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


EMAIL_TEMPLATE_HTML = """\
Hi {first_name},
<br><br>
Thanks for the call earlier &amp; happy I was able to meet you from {source_platform}. \
Just letting you know that I'll work on a proposal immediately and have something over \
to you in the next 2-3 hours.
<br><br>
Stay tuned &amp; let me know if you have any questions.
<br><br>
Thanks,<br>
Nick
"""


def build_html(first_name: str, source_platform: str) -> str:
    return EMAIL_TEMPLATE_HTML.format(
        first_name=first_name,
        source_platform=source_platform,
    )


def send_email(to_address: str, first_name: str, source_platform: str) -> dict:
    """Send the followup email. Returns a result dict with status."""
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))
    smtp_user = os.environ.get("SMTP_USER", "")
    smtp_pass = os.environ.get("SMTP_PASS", "")
    smtp_from = os.environ.get("SMTP_FROM", smtp_user)

    if not smtp_user or not smtp_pass:
        raise EnvironmentError("SMTP_USER and SMTP_PASS env vars must be set.")

    subject = "Thanks for the call"
    html_body = build_html(first_name, source_platform)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_from
    msg["To"] = to_address
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.ehlo()
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(smtp_from, [to_address], msg.as_string())

    return {"status": "sent", "to": to_address, "subject": subject}
