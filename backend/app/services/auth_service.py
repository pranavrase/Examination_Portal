from datetime import datetime, timezone, timedelta
from typing import Callable, Optional, Type, Union
import logging
import math
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from app.models.user import User
from app.models.role import Role
from app.models.activity import LoginSession
from app.models.password_reset_otp import PasswordResetOTP
from app.models.signup_otp import SignupOTP
from app.schemas.auth import (
    UserRegister,
    TokenResponse,
    UserResponse,
    MessageResponse
)
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    create_password_reset_token,
    verify_token,
    generate_otp,
    hash_otp,
    verify_otp
)
from app.core.config import settings
from app.services.email_service import send_otp_email, send_signup_otp_email

logger = logging.getLogger(__name__)


def get_utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


OTPModel = Type[Union[PasswordResetOTP, SignupOTP]]


def _check_otp_request_limit(db: Session, otp_model: OTPModel, email: str) -> None:
    """Block the email for OTP_BLOCK_MINUTES, counted from its last OTP, once it has had OTP_MAX_REQUESTS."""
    block = timedelta(minutes=settings.OTP_BLOCK_MINUTES)
    sent_times = [row.created_at for row in db.query(otp_model.created_at).filter(
        otp_model.email == email
    ).order_by(otp_model.created_at.desc()).limit(settings.OTP_MAX_REQUESTS)]
    if len(sent_times) < settings.OTP_MAX_REQUESTS or sent_times[0] - sent_times[-1] >= block:
        return

    seconds_left = (sent_times[0] + block - get_utc_now()).total_seconds()
    if seconds_left > 0:
        minutes_left = math.ceil(seconds_left / 60)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many OTP requests. Please try again in {minutes_left} minute{'s' if minutes_left != 1 else ''}."
        )


def _issue_otp(db: Session, otp_model: OTPModel, email: str, send: Callable[[str, str, int], bool]) -> None:
    """Create an OTP for the email and send it, enforcing the request limit and resend cooldown."""
    _check_otp_request_limit(db, otp_model, email)

    recent_otp = db.query(otp_model).filter(
        otp_model.email == email,
        otp_model.created_at >= get_utc_now() - timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS),
        otp_model.is_used == False
    ).first()
    if recent_otp:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Please wait {settings.OTP_RESEND_COOLDOWN_SECONDS} seconds before requesting another OTP"
        )

    # Only the newest OTP may be used
    db.query(otp_model).filter(
        otp_model.email == email,
        otp_model.is_used == False
    ).update({"is_used": True})

    otp = generate_otp()
    otp_record = otp_model(
        email=email,
        otp_hash=hash_otp(otp),
        expires_at=get_utc_now() + timedelta(minutes=settings.OTP_EXPIRE_MINUTES),
        is_used=False,
        attempts=0
    )
    db.add(otp_record)
    db.commit()

    if not send(email, otp, settings.OTP_EXPIRE_MINUTES):
        logger.warning(f"Failed to send OTP email to {email}. See the email service log entry above.")
        # Drop the undelivered OTP so it doesn't count towards the cooldown or request limit
        db.delete(otp_record)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="We couldn't send the OTP email right now. Please try again later."
        )

    logger.info(f"OTP email sent successfully to {email}")


def _check_otp(db: Session, otp_model: OTPModel, email: str, otp: str):
    """Return the matching OTP record, or raise 400. Wrong guesses count towards the attempt limit."""
    otp_record = db.query(otp_model).filter(
        otp_model.email == email,
        otp_model.is_used == False,
        otp_model.expires_at > get_utc_now()
    ).first()
    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP"
        )

    if otp_record.attempts >= settings.OTP_MAX_ATTEMPTS:
        otp_record.is_used = True
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Maximum OTP verification attempts exceeded. Please request a new OTP"
        )

    if not verify_otp(otp, otp_record.otp_hash):
        otp_record.attempts += 1
        db.commit()
        remaining_attempts = settings.OTP_MAX_ATTEMPTS - otp_record.attempts
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid OTP. {remaining_attempts} attempts remaining"
        )

    return otp_record


def request_signup_otp_service(db: Session, email: str) -> MessageResponse:
    """Send an OTP that proves a new user owns the email address."""
    normalized_email = email.lower().strip()
    if db.query(User).filter(User.email == normalized_email).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email address is already registered"
        )

    _issue_otp(db, SignupOTP, normalized_email, send_signup_otp_email)
    return MessageResponse(message="An OTP has been sent to your email address.")


def register_user(db: Session, user_in: UserRegister) -> User:
    """
    Registers a new user:
    - Validates uniqueness of email.
    - Checks the OTP sent to that email.
    - Hashes password using bcrypt.
    - Links user to target role in user_roles table.
    - Stores user in DB.
    """
    normalized_email = user_in.email.lower().strip()
    
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email address is already registered"
        )

    target_role_name = user_in.role.lower().strip() if user_in.role else "student"
    if target_role_name in {"admin", "examiner"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration as Examiner or Admin is not permitted"
        )
    
    otp_record = _check_otp(db, SignupOTP, normalized_email, user_in.otp)

    hashed_pwd = hash_password(user_in.password)
    role_obj = db.query(Role).filter(Role.name == target_role_name).first()

    user = User(
        email=normalized_email,
        full_name=user_in.full_name.strip(),
        password_hash=hashed_pwd,
        role=target_role_name,
        is_active=True,
        roll_number=getattr(user_in, 'roll_number', None),
        college=getattr(user_in, 'college', None)
    )

    if role_obj:
        user.roles.append(role_obj)

    otp_record.is_used = True
    otp_record.used_at = get_utc_now()

    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """
    Authenticates user credentials:
    - Finds user by email.
    - Verifies password hash.
    - Checks user is active.
    """
    normalized_email = email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    return user


def create_user_tokens(
    db: Session,
    user: User,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> TokenResponse:
    """
    Generates access and refresh tokens and records a LoginSession in DB.
    """
    refresh_token, refresh_jti = create_refresh_token(user_id=user.id)

    access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        session_id=refresh_jti
    )

    login_session = LoginSession(
        user_id=user.id,
        refresh_jti=refresh_jti,
        ip_address=ip_address,
        user_agent=user_agent,
        login_at=get_utc_now(),
        is_active=True
    )
    db.add(login_session)
    db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
        idle_timeout_seconds=settings.idle_timeout_seconds
    )


def refresh_user_token(db: Session, refresh_token: str) -> TokenResponse:
    """
    Validates a refresh token and generates a new access token.
    Rejects expired, invalid, or revoked refresh tokens.
    """
    payload = verify_token(refresh_token, expected_type="refresh")
    
    user_id_str = payload.get("sub")
    refresh_jti = payload.get("jti")

    if not user_id_str or not refresh_jti:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token claims",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate that session exists and is active (not revoked/logged out)
    login_session = db.query(LoginSession).filter(
        LoginSession.refresh_jti == refresh_jti
    ).first()

    if not login_session or not login_session.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked or session is inactive",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with token not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive"
        )

    # Generate new access token
    new_access_token = create_access_token(
        user_id=user.id,
        email=user.email,
        role=user.role,
        session_id=refresh_jti
    )

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
        idle_timeout_seconds=settings.idle_timeout_seconds
    )


def logout_user(db: Session, refresh_token: str) -> Optional[User]:
    """
    Revokes the refresh token and marks the LoginSession as inactive.
    Returns the user who logged out, or None when the token is not valid.
    """
    try:
        payload = verify_token(refresh_token, expected_type="refresh")
        refresh_jti = payload.get("jti")
    except HTTPException:
        return None

    login_session = None
    if refresh_jti:
        login_session = db.query(LoginSession).filter(
            LoginSession.refresh_jti == refresh_jti
        ).first()

        if login_session and login_session.is_active:
            login_session.is_active = False
            login_session.logout_at = get_utc_now()
            db.commit()

    return login_session.user if login_session else None


def forgot_password_service(db: Session, email: str) -> MessageResponse:
    """
    Generates password reset token if account exists.
    Does NOT reveal whether email exists in the database.
    """
    normalized_email = email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()

    if user and user.is_active:
        reset_token = create_password_reset_token(email=user.email)
        pass

    return MessageResponse(
        message="If an account with that email address exists, a password reset link has been generated."
    )


def reset_password_service(db: Session, token: str, new_password: str) -> MessageResponse:
    """
    Validates token and updates user password.
    """
    payload = verify_token(token, expected_type="reset")
    email = payload.get("sub")

    if not email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid reset token"
        )

    user = db.query(User).filter(User.email == email.lower().strip()).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )

    # Update password
    user.password_hash = hash_password(new_password)

    # Revoke all active login sessions for safety
    active_sessions = db.query(LoginSession).filter(
        LoginSession.user_id == user.id,
        LoginSession.is_active == True
    ).all()

    for s in active_sessions:
        s.is_active = False
        s.logout_at = get_utc_now()

    db.commit()

    return MessageResponse(message="Password has been reset successfully")


def request_otp_service(db: Session, email: str) -> MessageResponse:
    """
    Generate and send OTP for password reset.
    Rejects emails that have no active account.
    """
    normalized_email = email.lower().strip()
    user = db.query(User).filter(User.email == normalized_email).first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid user. No account is registered with this email address."
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive. Please contact the administrator."
        )

    _issue_otp(db, PasswordResetOTP, normalized_email, send_otp_email)
    return MessageResponse(message="An OTP has been sent to your email address.")


def verify_otp_service(db: Session, email: str, otp: str) -> MessageResponse:
    """
    Verify OTP for password reset.
    """
    normalized_email = email.lower().strip()

    _check_otp(db, PasswordResetOTP, normalized_email, otp)
    return MessageResponse(message="OTP verified successfully")


def reset_password_with_otp_service(db: Session, email: str, otp: str, new_password: str) -> MessageResponse:
    """
    Reset password using OTP verification.
    """
    normalized_email = email.lower().strip()

    otp_record = _check_otp(db, PasswordResetOTP, normalized_email, otp)

    # Find user
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found"
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Inactive user account"
        )

    # Update password
    user.password_hash = hash_password(new_password)

    # Mark OTP as used
    otp_record.is_used = True
    otp_record.used_at = get_utc_now()

    # Revoke all active login sessions for safety
    active_sessions = db.query(LoginSession).filter(
        LoginSession.user_id == user.id,
        LoginSession.is_active == True
    ).all()

    for s in active_sessions:
        s.is_active = False
        s.logout_at = get_utc_now()

    db.commit()

    return MessageResponse(message="Password has been reset successfully")
