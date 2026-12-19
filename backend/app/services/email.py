"""Optional email delivery over SMTP.

The app never claims an email was sent unless the SMTP server accepted it: callers get an
exception on failure and record it on the delivery row.
"""

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from app.core.config import get_settings


@dataclass(frozen=True)
class OutgoingEmail:
    to: str
    subject: str
    text: str


class EmailSender(Protocol):
    def is_configured(self) -> bool: ...
    def send(self, message: OutgoingEmail) -> None: ...


class EmailNotConfiguredError(RuntimeError):
    pass


class SmtpEmailSender:
    def is_configured(self) -> bool:
        return get_settings().smtp_configured

    def send(self, message: OutgoingEmail) -> None:
        s = get_settings()
        if not s.smtp_configured or not s.smtp_host or not s.smtp_from:
            raise EmailNotConfiguredError("SMTP is not configured")
        msg = EmailMessage()
        msg["From"] = s.smtp_from
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.text)
        context = ssl.create_default_context()
        if s.smtp_ssl:
            with smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds, context=context) as smtp:
                self._login_and_send(smtp, msg)
        else:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=s.smtp_timeout_seconds) as smtp:
                if s.smtp_starttls:
                    smtp.starttls(context=context)
                self._login_and_send(smtp, msg)

    @staticmethod
    def _login_and_send(smtp: smtplib.SMTP, msg: EmailMessage) -> None:
        s = get_settings()
        if s.smtp_username and s.smtp_password:
            smtp.login(s.smtp_username, s.smtp_password)
        smtp.send_message(msg)


_sender: EmailSender = SmtpEmailSender()


def get_email_sender() -> EmailSender:
    return _sender


def set_email_sender(sender: EmailSender) -> None:
    """Swap the sender (tests use an in-memory fake)."""
    global _sender
    _sender = sender
