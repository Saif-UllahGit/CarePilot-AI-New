"""Notification service supporting in-app alerts and optional SMTP email delivery."""

from __future__ import annotations

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Dict, Optional

from utils.helpers import get_env
from utils.logger import get_logger
from utils.security import mask_email

logger = get_logger("services.notification")


class NotificationService:
    """Delivers caregiver alerts via SMTP email (optional) and/or in-app logs."""

    def __init__(self) -> None:
        self.smtp_enabled = get_env("SMTP_ENABLED", "false").lower() in {"1", "true", "yes"}
        self.smtp_host = get_env("SMTP_HOST", "smtp.gmail.com")
        self.smtp_port = int(get_env("SMTP_PORT", "587") or 587)
        self.smtp_use_tls = get_env("SMTP_USE_TLS", "true").lower() in {"1", "true", "yes"}
        self.smtp_username = get_env("SMTP_USERNAME")
        self.smtp_password = get_env("SMTP_PASSWORD")
        self.from_email = get_env("SMTP_FROM_EMAIL") or self.smtp_username
        self.from_name = get_env("SMTP_FROM_NAME", "Sehat Saathi AI")

    def is_smtp_configured(self) -> bool:
        """Return True when SMTP email sending is enabled and has credentials."""
        return bool(
            self.smtp_enabled
            and self.smtp_host
            and self.smtp_username
            and self.smtp_password
            and self.from_email
        )

    def send_email(
        self,
        to_email: str,
        subject: str,
        body_text: str,
        smtp_client_factory: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Send an email via SMTP if configured; otherwise return 'logged_only'.

        Never raises on network/auth errors.
        """
        recipient = (to_email or "").strip()
        if not recipient or "@" not in recipient:
            return {
                "ok": False,
                "delivery_status": "failed",
                "error": "Invalid recipient email address.",
            }

        if not self.is_smtp_configured() and smtp_client_factory is None:
            logger.info(
                "SMTP not configured; email logged locally for %s | subject=%s",
                mask_email(recipient),
                subject,
            )
            return {
                "ok": True,
                "delivery_status": "logged_only",
                "error": None,
                "note": "SMTP not configured. Alert saved in-app only.",
            }

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{self.from_name} <{self.from_email}>"
        msg["To"] = recipient
        msg.attach(MIMEText(body_text, "plain", "utf-8"))

        try:
            if smtp_client_factory is not None:
                factory = smtp_client_factory
                use_ssl = False
            elif self.smtp_port == 465 and not self.smtp_use_tls:
                factory = smtplib.SMTP_SSL
                use_ssl = True
            else:
                factory = smtplib.SMTP
                use_ssl = False

            with factory(self.smtp_host, self.smtp_port, timeout=10) as server:
                if self.smtp_use_tls and not use_ssl:
                    server.starttls()
                server.login(self.smtp_username, self.smtp_password)
                server.sendmail(self.from_email, [recipient], msg.as_string())
            logger.info("Email alert delivered to %s", mask_email(recipient))
            return {"ok": True, "delivery_status": "sent", "error": None}
        except Exception as exc:
            logger.error("SMTP delivery failed for %s: %s", mask_email(recipient), exc)
            return {
                "ok": False,
                "delivery_status": "failed",
                "error": str(exc),
            }

    def get_status(self) -> Dict[str, Any]:
        """Return safe (credential-free) status of notification channels."""
        return {
            "in_app_enabled": True,
            "smtp_enabled": self.smtp_enabled,
            "smtp_configured": self.is_smtp_configured(),
            "smtp_host": self.smtp_host if self.smtp_enabled else "",
        }
