# mypy: ignore-errors
"""email - Send and read email via IMAP/SMTP."""

from __future__ import annotations

import email as email_lib
import imaplib
import os
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

skill_meta = {
    "name": "email",
    "description": "Send and read email via IMAP/SMTP",
    "category": "communication",
    "version": "1.0.0",
}


async def execute(args: dict, context: dict) -> str:
    """Send or read email.

    Configuration (from context["config"] or args):
      - smtp_server / smtp_port / smtp_user / smtp_password
      - imap_server / imap_port / imap_user / imap_password

    Actions:
      - send: Send an email. Requires to, subject, body.
      - read: Read recent inbox emails. Optional: limit, folder.

    Args for send:
      - to (str or list): Recipient(s)
      - subject (str): Email subject
      - body (str): Email body text
      - cc (str or list): CC recipients
      - attachments (list): List of file paths

    Args for read:
      - limit (int): Max emails to fetch (default 5)
      - folder (str): IMAP folder (default "INBOX")
      - mark_read (bool): Mark fetched emails as read (default False)
    """
    action = args.get("action", "read")
    logger = context.get("logger")

    config = context.get("config", {})
    smtp_cfg = _resolve_smtp_config(args, config)
    imap_cfg = _resolve_imap_config(args, config)

    if logger:
        logger.debug("email: action=%s", action)

    try:
        handler = _EMAIL_ACTIONS.get(action)
        if handler is None:
            return f"❌ Unknown action '{action}'. Supported: send, read"
        return handler(args, smtp_cfg, imap_cfg, logger)
    except Exception as e:
        return f"❌ Email error: {e}"


def _resolve_smtp_config(args: dict, config: dict) -> dict:
    return {
        "server": args.get("smtp_server") or config.get("email", {}).get("smtp_server", ""),
        "port": int(args.get("smtp_port") or config.get("email", {}).get("smtp_port", 587)),
        "user": args.get("smtp_user") or config.get("email", {}).get("smtp_user", ""),
        "password": args.get("smtp_password") or config.get("email", {}).get("smtp_password", ""),
    }


def _resolve_imap_config(args: dict, config: dict) -> dict:
    return {
        "server": args.get("imap_server") or config.get("email", {}).get("imap_server", ""),
        "port": int(args.get("imap_port") or config.get("email", {}).get("imap_port", 993)),
        "user": args.get("imap_user") or config.get("email", {}).get("imap_user", ""),
        "password": args.get("imap_password") or config.get("email", {}).get("imap_password", ""),
    }


def _email_send(args: dict, smtp_cfg: dict, imap_cfg: dict, logger: Any) -> str:
    to = args.get("to", "")
    subject = args.get("subject", "")
    body = args.get("body", "")
    cc = args.get("cc", "")
    attachments = args.get("attachments", [])

    if not all([smtp_cfg["server"], smtp_cfg["user"], smtp_cfg["password"]]):
        return "❌ SMTP not configured. Provide smtp_server/user/password."
    if not to or not subject:
        return "❌ 'to' and 'subject' are required."

    return _send_email(
        smtp_cfg["server"],
        smtp_cfg["port"],
        smtp_cfg["user"],
        smtp_cfg["password"],
        to,
        subject,
        body,
        cc,
        attachments,
        logger,
    )


def _email_read(args: dict, smtp_cfg: dict, imap_cfg: dict, logger: Any) -> str:
    limit = int(args.get("limit", 5))
    folder = args.get("folder", "INBOX")
    mark_read = bool(args.get("mark_read", False))

    if not all([imap_cfg["server"], imap_cfg["user"], imap_cfg["password"]]):
        return "❌ IMAP not configured. Provide imap_server/user/password."

    return _read_emails(
        imap_cfg["server"],
        imap_cfg["port"],
        imap_cfg["user"],
        imap_cfg["password"],
        folder,
        limit,
        mark_read,
        logger,
    )


_EMAIL_ACTIONS = {
    "send": _email_send,
    "read": _email_read,
}


def _send_email(
    smtp_server: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    to: str | list[str],
    subject: str,
    body: str,
    cc: str | list[str] | None,
    attachments: list[str] | None,
    logger: Any,
) -> str:
    msg = MIMEMultipart()
    msg["From"] = smtp_user
    msg["To"] = to if isinstance(to, str) else ", ".join(to)
    msg["Subject"] = subject
    if cc:
        msg["Cc"] = cc if isinstance(cc, str) else ", ".join(cc)
    msg.attach(MIMEText(body, "plain", "utf-8"))

    # Attachments
    if attachments:
        for filepath in attachments:
            if not os.path.exists(filepath):
                if logger:
                    logger.warning("email: attachment not found: %s", filepath)
                continue
            with open(filepath, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
                encoders.encode_base64(part)
                part.add_header(
                    "Content-Disposition",
                    f'attachment; filename="{os.path.basename(filepath)}"',
                )
                msg.attach(part)

    try:
        with smtplib.SMTP(smtp_server, smtp_port, timeout=30) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            recipients = [to] if isinstance(to, str) else to
            if cc:
                cc_list = [cc] if isinstance(cc, str) else cc
                recipients.extend(cc_list)
            server.sendmail(smtp_user, recipients, msg.as_string())
    except Exception as e:
        return f"❌ SMTP send failed: {e}"

    return f"✅ Email sent to {to}: '{subject}'"


def _read_emails(
    imap_server: str,
    imap_port: int,
    imap_user: str,
    imap_password: str,
    folder: str,
    limit: int,
    mark_read: bool,
    logger: Any,
) -> str:
    try:
        with imaplib.IMAP4_SSL(imap_server, imap_port) as mail:
            mail.login(imap_user, imap_password)
            mail.select(folder)

            status, messages = mail.search(None, "ALL")
            if status != "OK":
                return "❌ IMAP search failed."

            msg_ids = messages[0].split()
            if not msg_ids:
                return "📭 No emails found in inbox."

            # Fetch the most recent `limit` emails
            recent = msg_ids[-limit:]
            results = []

            for msg_id in recent:
                status, data = mail.fetch(msg_id, "(RFC822)")
                if status != "OK":
                    continue

                raw_email = data[0][1]
                parsed = email_lib.message_from_bytes(raw_email)

                subject = parsed.get("Subject", "(No subject)")
                sender = parsed.get("From", "(Unknown)")
                date = parsed.get("Date", "(Unknown date)")

                # Get body
                body_text = ""
                if parsed.is_multipart():
                    for part in parsed.walk():
                        if part.get_content_type() == "text/plain":
                            payload = part.get_payload(decode=True)
                            if payload:
                                body_text = payload.decode("utf-8", errors="replace")[:300]
                                break
                else:
                    payload = parsed.get_payload(decode=True)
                    if payload:
                        body_text = payload.decode("utf-8", errors="replace")[:300]

                results.append(
                    f"📧 **{subject}**\n"
                    f"   From: {sender}\n"
                    f"   Date: {date}\n"
                    f"   Preview: {body_text[:150].strip()}\n",
                )

                if mark_read:
                    mail.store(msg_id, "+FLAGS", "\\Seen")

            if not results:
                return "📭 No readable emails found."

            return "## Recent Emails\n\n" + "\n".join(results)

    except Exception as e:
        return f"❌ IMAP error: {e}"
