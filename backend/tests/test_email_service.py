import httpx
import pytest

from app.core.config import settings
from app.models.user import User
from app.services import email_service


@pytest.fixture
def brevo(monkeypatch):
    """Configure Brevo with fake values and capture requests instead of sending them."""
    monkeypatch.setattr(settings, "BREVO_API_KEY", "test-key")
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", "sender@example.com")
    monkeypatch.setattr(settings, "SMTP_FROM_NAME", "Exam Portal")

    def no_smtp(*args, **kwargs):
        raise AssertionError("SMTP must not be used when Brevo is configured")

    monkeypatch.setattr(email_service.smtplib, "SMTP", no_smtp)

    calls = []

    def fake_post(url, **kwargs):
        calls.append({"url": url, **kwargs})
        return httpx.Response(201, json={"messageId": "<1@example.com>"})

    monkeypatch.setattr(email_service.httpx, "post", fake_post)
    return calls


def test_otp_email_is_sent_through_brevo(brevo):
    assert email_service.send_otp_email("student@example.com", "123456", 10) is True

    call = brevo[0]
    assert call["url"] == "https://api.brevo.com/v3/smtp/email"
    assert call["headers"]["api-key"] == "test-key"
    assert call["json"]["sender"] == {"name": "Exam Portal", "email": "sender@example.com"}
    assert call["json"]["to"] == [{"email": "student@example.com"}]
    assert "123456" in call["json"]["htmlContent"]
    assert "123456" in call["json"]["textContent"]


def test_brevo_rejection_is_logged_without_the_key(brevo, monkeypatch, caplog):
    monkeypatch.setattr(
        email_service.httpx, "post",
        lambda url, **kwargs: httpx.Response(401, json={"message": "Key not found"}),
    )
    assert email_service.send_email("student@example.com", "Hi", "<p>Hi</p>") is False
    assert "401" in caplog.text and "Key not found" in caplog.text
    assert "test-key" not in caplog.text


def test_brevo_connection_failure_returns_false(brevo, monkeypatch):
    def fail(url, **kwargs):
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(email_service.httpx, "post", fail)
    assert email_service.send_email("student@example.com", "Hi", "<p>Hi</p>") is False


def test_brevo_needs_a_sender_address(brevo, monkeypatch):
    monkeypatch.setattr(settings, "SMTP_FROM_EMAIL", None)
    assert email_service.send_email("student@example.com", "Hi", "<p>Hi</p>") is False
    assert brevo == []


def test_smtp_is_still_used_without_a_brevo_key(brevo, monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port):
            sent.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            sent.append(msg["To"])

    monkeypatch.setattr(settings, "BREVO_API_KEY", None)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_PORT", 587)
    monkeypatch.setattr(settings, "SMTP_USER", "user")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "password")
    monkeypatch.setattr(email_service.smtplib, "SMTP", FakeSMTP)

    assert email_service.send_email("student@example.com", "Hi", "<p>Hi</p>") is True
    assert sent == [("smtp.example.com", 587), "student@example.com"]
    assert brevo == []


def test_password_reset_with_emailed_otp(client, db_session, brevo):
    client.post("/auth/register", json={
        "email": "reset@example.com", "password": "OldPass@123", "full_name": "Reset User",
    })
    assert db_session.query(User).filter(User.email == "reset@example.com").count() == 1

    res = client.post("/auth/forgot-password/request-otp", json={"email": "reset@example.com"})
    assert res.status_code == 200
    otp = brevo[0]["json"]["textContent"].split("OTP is: ")[1].split()[0]

    res = client.post("/auth/forgot-password/reset-password", json={
        "email": "reset@example.com", "otp": otp, "new_password": "NewPass@123",
        "confirm_password": "NewPass@123",
    })
    assert res.status_code == 200, res.text
    res = client.post("/auth/login", json={"email": "reset@example.com", "password": "NewPass@123"})
    assert res.status_code == 200
