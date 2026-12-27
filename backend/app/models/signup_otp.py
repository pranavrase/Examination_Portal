from sqlalchemy import Column, Integer, BigInteger, String, Boolean, DateTime
from app.db.base import Base
from app.models.password_reset_otp import utc_now


class SignupOTP(Base):
    """One-time code proving that a new user owns the email they are registering."""
    __tablename__ = "signup_otps"

    id = Column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, index=True, autoincrement=True)
    email = Column(String(255), nullable=False, index=True)
    otp_hash = Column(String(255), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    used_at = Column(DateTime, nullable=True)
