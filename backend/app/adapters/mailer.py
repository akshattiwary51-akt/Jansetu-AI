"""MOCK mailer. No email is sent.

A real integration implements `Mailer.send_password_reset` with an approved email/SMS provider.
The reset token is written to the server log only in development AND with
MOCK_MAIL_LOG_TOKENS=true: whoever reads that log can take over the account.
"""
import logging
from typing import Protocol

from flask import current_app

log = logging.getLogger("mock_mailer")


class Mailer(Protocol):
    def send_password_reset(self, email: str, token: str) -> None: ...


class MockMailer:
    def send_password_reset(self, email: str, token: str) -> None:
        if (current_app.config["APP_ENV"] == "development"
                and current_app.config["MOCK_MAIL_LOG_TOKENS"]):
            log.warning("[MOCK EMAIL] password reset token for %s: %s", email, token)
        else:
            log.error("No mail provider configured; password reset was not delivered")


def get_mailer() -> Mailer:
    return current_app.extensions.get("mailer") or MockMailer()
