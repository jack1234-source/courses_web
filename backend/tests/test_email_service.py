import pytest

from backend.app.config import settings
from backend.app.services import email_service


@pytest.mark.parametrize(
    ("port", "connection_name", "starttls"),
    [(465, "SMTP_SSL", False), (587, "SMTP", True)],
)
def test_send_otp_email_uses_configured_tls_mode(monkeypatch, port, connection_name, starttls):
    calls = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            calls.append(("connect", args, kwargs))

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def starttls(self, **kwargs):
            calls.append(("starttls", kwargs))

        def login(self, username, password):
            calls.append(("login", username, password))

        def send_message(self, message):
            calls.append(("send", message))

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PORT", port)
    monkeypatch.setattr(settings, "SMTP_USER", "sender@example.com")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "test-password")
    monkeypatch.setattr(settings, "SMTP_FROM", "sender@example.com")
    monkeypatch.setattr(settings, "SMTP_USE_TLS", True)
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(email_service.smtplib, connection_name, FakeSMTP)

    assert email_service.send_otp_email("learner@example.com", "Learner", "123456") is None
    assert any(call[0] == "starttls" for call in calls) is starttls
    assert any(call[0] == "send" for call in calls)
    assert calls[0][1][1] == port


def test_send_otp_email_fails_when_smtp_is_missing_in_production(monkeypatch):
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "SMTP_USER", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")

    with pytest.raises(RuntimeError, match="Email delivery is not configured"):
        email_service.send_otp_email("learner@example.com", "Learner", "123456")
