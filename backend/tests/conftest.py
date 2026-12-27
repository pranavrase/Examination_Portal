import os
# Ensure tests use isolated in-memory database
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
# Tests use the simulated runner; they must not depend on the live Judge0 service
os.environ["EXECUTION_PROVIDER"] = "mock"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.main import app
from app.db.base import Base
from app.core.dependencies import get_db

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    """Create a fresh in-memory database for each test function."""
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    """FastAPI TestClient configured with test database session override."""
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def register(client, db_session):
    """Register an account through the API, supplying a valid sign-up OTP."""
    def _register(payload):
        from datetime import timedelta
        from app.core.security import hash_otp
        from app.models.signup_otp import SignupOTP, utc_now

        db_session.add(SignupOTP(
            email=payload["email"].lower(),
            otp_hash=hash_otp("123456"),
            expires_at=utc_now() + timedelta(minutes=5),
        ))
        db_session.commit()
        return client.post("/auth/register", json={**payload, "otp": "123456"})

    return _register
