"""Email delivery abstraction for verification and related messages.

The application never sends raw user-submitted content or tokens in logs.
Tokens are delivered out of band (email) and only their hashes are stored.

When no email provider is configured, delivery is a no-op: the token is
still generated and stored, but the caller is told delivery is unavailable
and the account remains in a pending-verification state. No fake delivery
is ever claimed.
"""

from __future__ import annotations

import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol


@dataclass(slots=True, frozen=True)
class EmailSendResult:
    """Outcome of an email delivery attempt."""

    sent: bool
    """True when the message was handed to a configured delivery provider."""

    provider: str
    """Name of the provider used, or ``"none"`` when no provider is configured."""

    message: str
    """Human-readable summary (never contains the verification token)."""


class EmailSender(Protocol):
    """Protocol for sending verification emails.

    Implementations must not log or return the raw verification token.
    """

    def send_password_reset_email(self, to_email: str, token: str) -> EmailSendResult:
        """Send a password reset token without exposing it."""
        ...

    def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
        """Send a verification email to ``to_email`` containing ``token``.

        Returns an :class:`EmailSendResult`. The raw token must not appear
        in logs or in the returned message.
        """
        ...  # pragma: no cover - interface only


class NoopEmailSender:
    """Email sender that does not deliver.

    Used when no email provider is configured. The token is not transmitted
    anywhere; the caller must treat the account as pending verification and
    surface an honest "delivery unavailable" state to the user.
    """

    provider = "none"

    def send_password_reset_email(self, to_email: str, token: str) -> EmailSendResult:
        return EmailSendResult(sent=False, provider="none", message="No email provider is configured.")

    def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
        return EmailSendResult(
            sent=False,
            provider="none",
            message=(
                "No email provider is configured. The verification token has "
                "been generated but cannot be delivered. Configure an email "
                "provider to enable delivery."
            ),
        )


class SmtpEmailSender:
    """Email sender that delivers via SMTP.

    Reads credentials exclusively from the passed settings (environment
    variables). Never logs or returns the raw verification token. When
    SMTP_HOST is unset, callers should use ``NoopEmailSender`` instead.
    """

    provider = "smtp"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str,
        from_address: str,
        use_tls: bool,
        timeout_s: float = 10.0,
    ) -> None:
        self._host = host
        self._port = port
        self._user = user
        self._password = password
        self._from_address = from_address
        self._use_tls = use_tls
        self._timeout_s = timeout_s

    def send_password_reset_email(self, to_email: str, token: str) -> EmailSendResult:
        message = EmailMessage()
        message["From"] = self._from_address
        message["To"] = to_email
        message["Subject"] = "Reset your CyberCircle password"
        message.set_content(
            "Use this one-time token on the CyberCircle password reset page: "
            + token
            + "\n\nIt expires in one hour and can be used once. Ignore this email if you did not request it."
        )
        try:
            with smtplib.SMTP(self._host, self._port, timeout=self._timeout_s) as server:
                if self._use_tls:
                    server.starttls(context=ssl.create_default_context())
                if self._user and self._password:
                    server.login(self._user, self._password)
                server.send_message(message)
        except (smtplib.SMTPException, OSError, TimeoutError):
            return EmailSendResult(sent=False, provider="smtp", message="SMTP delivery failed.")
        return EmailSendResult(sent=True, provider="smtp", message="SMTP accepted the reset email.")

    def send_verification_email(self, to_email: str, token: str) -> EmailSendResult:
        """Send a verification email containing ``token`` to ``to_email``.

        The message body contains only the token and a short, fixed instruction.
        The raw token is never logged or returned.
        """
        message = EmailMessage()
        message["From"] = self._from_address
        message["To"] = to_email
        message["Subject"] = "Your CyberCircle verification code"
        message.set_content(
            "Your CyberCircle verification code is: "
            + token
            + "\n\nEnter this code to verify your email address. "
            "The code expires after 24 hours and can be used once.\n"
            "If you did not request this, you can safely ignore this email."
        )

        try:
            with smtplib.SMTP(self._host, self._port, timeout=self._timeout_s) as server:
                if self._use_tls:
                    server.starttls(context=ssl.create_default_context())
                if self._user and self._password:
                    server.login(self._user, self._password)
                server.send_message(message)
        except (smtplib.SMTPException, OSError, TimeoutError):
            return EmailSendResult(
                sent=False,
                provider="smtp",
                message=(
                    "SMTP delivery failed. The verification token has been "
                    "generated but not delivered; configure a working email "
                    "provider to enable delivery."
                ),
            )
        return EmailSendResult(
            sent=True,
            provider="smtp",
            message="The SMTP server accepted the verification email for delivery.",
        )


def build_email_sender(
    *,
    smtp_host: str,
    smtp_port: int,
    smtp_user: str,
    smtp_password: str,
    smtp_from: str,
    smtp_use_tls: bool,
) -> EmailSender:
    """Build the configured email sender.

    Returns an :class:`SmtpEmailSender` when ``smtp_host`` is set, otherwise
    :class:`NoopEmailSender`` (honest unavailable state, no fake delivery).
    """
    if not smtp_host or not smtp_host.strip():
        return NoopEmailSender()

    # A sender address is required, and SMTP authentication must be supplied
    # as a complete pair. Never attempt a connection with partial credentials.
    if (
        not smtp_from
        or not smtp_from.strip()
        or smtp_from.strip().lower().endswith("@localhost")
        or bool(smtp_user.strip()) != bool(smtp_password)
    ):
        return NoopEmailSender()

    if smtp_host and smtp_host.strip():
        return SmtpEmailSender(
            host=smtp_host,
            port=smtp_port,
            user=smtp_user,
            password=smtp_password,
            from_address=smtp_from,
            use_tls=smtp_use_tls,
        )
    return NoopEmailSender()


def _safe_send(send, to_email: str, token: str) -> EmailSendResult:
    """Contain provider exceptions so committed auth flows do not become 500s.

    Tokens are passed only to the sender and are never included in error
    messages, audit details, or returned results.
    """
    try:
        return send(to_email, token)
    except Exception:
        return EmailSendResult(sent=False, provider="unknown", message="Email delivery failed.")


def send_verification_email(sender: EmailSender, to_email: str, token: str) -> EmailSendResult:
    """Send a verification email without leaking tokens or provider exceptions."""
    return _safe_send(sender.send_verification_email, to_email, token)


def send_password_reset_email(sender: EmailSender, to_email: str, token: str) -> EmailSendResult:
    """Send a reset email without leaking tokens or provider exceptions."""
    return _safe_send(sender.send_password_reset_email, to_email, token)
