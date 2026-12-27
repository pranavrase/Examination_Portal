import re
from datetime import timedelta

import httpx
import pytest

from app.core.config import settings
from app.core.security import generate_otp
from app.models.password_reset_otp import PasswordResetOTP
from app.models.signup_otp import SignupOTP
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


def test_password_reset_with_emailed_otp(client, db_session, brevo, register):
    register({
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


def _request_otp(client, email):
    return client.post("/auth/forgot-password/request-otp", json={"email": email})


def test_otp_request_rejects_unregistered_email(client, db_session, brevo):
    res = _request_otp(client, "nobody@example.com")
    assert res.status_code == 404
    assert "invalid user" in res.json()["detail"].lower()
    assert brevo == []


def test_otp_request_rejects_inactive_account(client, db_session, brevo, register):
    register({"email": "inactive@example.com", "password": "OldPass@123", "full_name": "Reset User"})
    db_session.query(User).filter(User.email == "inactive@example.com").update({"is_active": False})
    db_session.commit()

    assert _request_otp(client, "inactive@example.com").status_code == 403
    assert brevo == []


def test_failed_otp_email_is_reported_and_can_be_retried(client, db_session, brevo, monkeypatch, register):
    register({"email": "retry@example.com", "password": "OldPass@123", "full_name": "Reset User"})
    working_post = email_service.httpx.post
    monkeypatch.setattr(email_service.httpx, "post", lambda url, **kwargs: httpx.Response(500))
    assert _request_otp(client, "retry@example.com").status_code == 503

    monkeypatch.setattr(email_service.httpx, "post", working_post)
    assert _request_otp(client, "retry@example.com").status_code == 200


def test_reset_step_limits_wrong_otp_attempts(client, db_session, brevo, register):
    register({"email": "guess@example.com", "password": "OldPass@123", "full_name": "Reset User"})
    assert _request_otp(client, "guess@example.com").status_code == 200
    otp = brevo[0]["json"]["textContent"].split("OTP is: ")[1].split()[0]
    wrong = "000000" if otp != "000000" else "111111"

    def reset(code):
        return client.post("/auth/forgot-password/reset-password", json={
            "email": "guess@example.com", "otp": code,
            "new_password": "NewPass@123", "confirm_password": "NewPass@123",
        })

    for _ in range(settings.OTP_MAX_ATTEMPTS):
        assert reset(wrong).status_code == 400
    # Even the right code is refused once the limit is reached
    assert reset(otp).status_code == 400


# ---------------------------------------------------------------------------
# Email verification at sign-up
# ---------------------------------------------------------------------------

NEW_USER = {"email": "new@example.com", "password": "NewPass@123", "full_name": "New User"}


def _request_signup_otp(client, email="new@example.com"):
    return client.post("/auth/register/request-otp", json={"email": email})


def _emailed_otp(call):
    return call["json"]["textContent"].split("OTP is: ")[1].split()[0]


def test_generated_otps_are_six_digits():
    assert all(re.fullmatch(r"\d{6}", generate_otp()) for _ in range(200))


def test_signup_with_emailed_otp(client, db_session, brevo):
    assert _request_signup_otp(client).status_code == 200
    assert brevo[0]["json"]["to"] == [{"email": "new@example.com"}]
    assert "password reset" not in brevo[0]["json"]["textContent"].lower()

    otp = _emailed_otp(brevo[0])
    assert client.post("/auth/register", json={**NEW_USER, "otp": otp}).status_code == 201
    res = client.post("/auth/login", json={"email": NEW_USER["email"], "password": NEW_USER["password"]})
    assert res.status_code == 200


def test_signup_without_a_valid_otp_creates_no_account(client, db_session, brevo):
    assert client.post("/auth/register", json=NEW_USER).status_code == 422
    assert client.post("/auth/register", json={**NEW_USER, "otp": "123456"}).status_code == 400
    assert db_session.query(User).filter(User.email == NEW_USER["email"]).count() == 0


def test_signup_otp_only_works_for_the_email_it_was_sent_to(client, db_session, brevo):
    _request_signup_otp(client, "mine@example.com")
    otp = _emailed_otp(brevo[0])
    assert client.post("/auth/register", json={**NEW_USER, "otp": otp}).status_code == 400


def test_signup_limits_wrong_otp_attempts(client, db_session, brevo):
    _request_signup_otp(client)
    otp = _emailed_otp(brevo[0])
    wrong = "000000" if otp != "000000" else "111111"
    for _ in range(settings.OTP_MAX_ATTEMPTS):
        assert client.post("/auth/register", json={**NEW_USER, "otp": wrong}).status_code == 400
    assert client.post("/auth/register", json={**NEW_USER, "otp": otp}).status_code == 400


def test_signup_otp_request_rejects_registered_email(client, db_session, brevo, register):
    register(NEW_USER)
    assert _request_signup_otp(client).status_code == 409
    assert brevo == []


def test_signup_otp_resend_has_a_cooldown(client, db_session, brevo):
    assert _request_signup_otp(client).status_code == 200
    assert _request_signup_otp(client).status_code == 429
    assert len(brevo) == 1


# ---------------------------------------------------------------------------
# OTP request limit: 3 per email, then blocked for an hour
# ---------------------------------------------------------------------------

def _age_otps(db_session, model, minutes):
    """Pretend that every OTP sent so far was sent this many minutes earlier."""
    for otp in db_session.query(model).all():
        otp.created_at -= timedelta(minutes=minutes)
    db_session.commit()


@pytest.mark.parametrize("url, model", [
    ("/auth/register/request-otp", SignupOTP),
    ("/auth/forgot-password/request-otp", PasswordResetOTP),
])
def test_fourth_otp_request_is_blocked_for_an_hour(client, db_session, brevo, register, url, model):
    email = "limit@example.com"
    if model is PasswordResetOTP:
        register({"email": email, "password": "OldPass@123", "full_name": "Limit User"})

    def request():
        return client.post(url, json={"email": email})

    for _ in range(3):
        assert request().status_code == 200
        _age_otps(db_session, model, 2)

    blocked = request()
    assert blocked.status_code == 429
    assert "try again in 58 minutes" in blocked.json()["detail"]
    assert len(brevo) == 3

    _age_otps(db_session, model, 57)
    assert request().status_code == 429

    # An hour after the last OTP the email gets a fresh set of three
    _age_otps(db_session, model, 2)
    for _ in range(3):
        assert request().status_code == 200
        _age_otps(db_session, model, 2)
    assert request().status_code == 429


def test_otp_limit_is_per_email(client, db_session, brevo):
    for _ in range(3):
        _request_signup_otp(client, "one@example.com")
        _age_otps(db_session, SignupOTP, 2)
    assert _request_signup_otp(client, "one@example.com").status_code == 429
    assert _request_signup_otp(client, "two@example.com").status_code == 200
