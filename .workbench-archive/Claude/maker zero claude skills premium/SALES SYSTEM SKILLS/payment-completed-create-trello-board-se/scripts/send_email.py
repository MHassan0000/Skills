"""
send_email.py — SMTP welcome email for the payment-completed skill.

Env vars required:
  SMTP_HOST
  SMTP_PORT      (e.g. 587)
  SMTP_USER
  SMTP_PASSWORD
  EMAIL_FROM     (display name / address shown in From header)
"""
import os, smtplib, argparse
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_welcome(
    to_email: str,
    first_name: str,
    company_name: str,
    salesperson: str,
    board_url: str,
    board_short_url: str,
) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.environ["SMTP_PORT"])
    user = os.environ["SMTP_USER"]
    password = os.environ["SMTP_PASSWORD"]
    from_addr = os.environ.get("EMAIL_FROM", user)

    subject = f"Welcome aboard, {first_name}!"

    html = f"""Hey {first_name},
<br><br>
Just wanted to extend a warm welcome. {salesperson} ran me through {company_name} and I'm excited to build together.
<br><br>
Below you'll find a link to our project management board. Unlike other companies, we actually show you exactly how far along we are in every project that we do for you. Clients love this level of transparency and (anecdotally) I find it leads to healthier communication & expectations.
<br><br>
<a href="{board_url}">Here's the link: {board_short_url}</a>
<br><br>
Looking forward to kicking this off for you!
<br><br>
Thanks,<br>
Nick"""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_email
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP(host, port) as server:
        server.ehlo()
        server.starttls()
        server.login(user, password)
        server.sendmail(from_addr, [to_email], msg.as_string())
    print(f"Email sent to {to_email}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--to_email", required=True)
    parser.add_argument("--first_name", required=True)
    parser.add_argument("--company_name", required=True)
    parser.add_argument("--salesperson", required=True)
    parser.add_argument("--board_url", required=True)
    parser.add_argument("--board_short_url", required=True)
    args = parser.parse_args()
    send_welcome(
        args.to_email,
        args.first_name,
        args.company_name,
        args.salesperson,
        args.board_url,
        args.board_short_url,
    )
