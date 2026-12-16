"""
email_sender.py
Sends the lead magnet delivery email via SMTP.

Maps to Make node 8: email:ActionSendEmail
Subject: "{recipient_name}, your lead magnet is ready"
Body: HTML with a link to the presentation.

Usage:
    from email_sender import send_delivery_email
    send_delivery_email(
        recipient_name="Sarah",
        recipient_email="sarah@example.com",
        lead_magnet_title="Mastering Your Worth: Pricing for Designers",
        share_link="https://docs.google.com/...",
    )
"""

import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_delivery_email(
    recipient_name: str,
    recipient_email: str,
    lead_magnet_title: str,
    share_link: str,
) -> None:
    smtp_host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(os.environ.get("SMTP_PORT", 587))
    smtp_user = os.environ["SMTP_USER"]
    smtp_pass = os.environ["SMTP_PASS"]
    from_addr = os.environ.get("SMTP_FROM", smtp_user)

    subject = f'{recipient_name}, your lead magnet is ready'
    html_body = (
        f'Hi {recipient_name},<br><br>\n'
        f'Your lead magnet, titled "{lead_magnet_title}", is now ready. '
        f'Find it <a href="{share_link}">here</a>.<br><br>\n'
        f'Thanks,<br>\nLeftClick'
    )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = recipient_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        server.ehlo()
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.sendmail(from_addr, [recipient_email], msg.as_string())


if __name__ == "__main__":
    import sys
    send_delivery_email(
        recipient_name=sys.argv[1],
        recipient_email=sys.argv[2],
        lead_magnet_title=sys.argv[3],
        share_link=sys.argv[4],
    )
    print("Email sent.")
