"""Tests for auth.py — JWT token creation, verification, and password hashing."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from jose import JWTError, jwt

from app.core.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.core.config import settings


# ══════════════════════════════════════════════════════════════
# PASSWORD HASHING
# ══════════════════════════════════════════════════════════════


def test_hash_password() -> None:
    """hash_password returns a bcrypt hash string."""
    hashed = hash_password("mysecret")
    assert isinstance(hashed, str)
    assert hashed != "mysecret"
    assert hashed.startswith("$2b$") or hashed.startswith("$2a$")


def test_verify_password_correct() -> None:
    """verify_password returns True for correct password."""
    hashed = hash_password("mysecret")
    assert verify_password("mysecret", hashed) is True


def test_verify_password_incorrect() -> None:
    """verify_password returns False for incorrect password."""
    hashed = hash_password("mysecret")
    assert verify_password("wrongpassword", hashed) is False


def test_verify_password_empty() -> None:
    """verify_password handles empty strings."""
    hashed = hash_password("mysecret")
    assert verify_password("", hashed) is False


# ══════════════════════════════════════════════════════════════
# JWT TOKEN CREATION
# ══════════════════════════════════════════════════════════════


def test_create_access_token_default_expiry() -> None:
    """create_access_token generates a valid JWT with defaults."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        role="admin",
    )
    assert isinstance(token, str)
    assert len(token) > 20

    # Decode and verify
    payload = jwt.decode(
        token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )
    assert payload["sub"] == "user@test.com"
    assert payload["tenant_id"] == "tenant-default"
    assert payload["role"] == "admin"
    assert payload["type"] == "access"
    assert "exp" in payload
    assert "iat" in payload


def test_create_access_token_custom_expiry() -> None:
    """create_access_token respects custom expires_delta."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        role="viewer",
        expires_delta=timedelta(hours=1),
    )
    payload = jwt.decode(
        token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )
    exp = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    iat = datetime.fromtimestamp(payload["iat"], tz=timezone.utc)
    # Expiry should be approx 1 hour after iat
    diff = (exp - iat).total_seconds()
    assert 3590 < diff < 3610  # 3600s ± 10s


def test_create_access_token_minimal() -> None:
    """create_access_token works with minimal args."""
    token = create_access_token(
        subject="test-user",
        tenant_id="tenant-1",
    )
    payload = jwt.decode(
        token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM]
    )
    assert payload["role"] == "viewer"  # default role


# ══════════════════════════════════════════════════════════════
# JWT TOKEN DECODING / VERIFICATION
# ══════════════════════════════════════════════════════════════


def test_decode_access_token_valid() -> None:
    """decode_access_token returns payload for valid token."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        role="operator",
    )
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user@test.com"
    assert payload["tenant_id"] == "tenant-default"
    assert payload["role"] == "operator"
    assert payload["type"] == "access"


def test_decode_access_token_invalid_signature() -> None:
    """decode_access_token returns None for bad signature."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
    )
    # Tamper with the token
    parts = token.split(".")
    tampered = parts[0] + "." + parts[1] + ".invalidsignature"
    payload = decode_access_token(tampered)
    assert payload is None


def test_decode_access_token_expired() -> None:
    """decode_access_token returns None for expired token."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        expires_delta=timedelta(seconds=-1),  # Already expired
    )
    payload = decode_access_token(token)
    assert payload is None


def test_decode_access_token_wrong_type() -> None:
    """decode_access_token returns None if token type is not 'access'."""
    # Manually create a token with wrong type
    from jose import jwt as jose_jwt

    payload = {
        "sub": "user@test.com",
        "tenant_id": "tenant-default",
        "role": "viewer",
        "type": "refresh",  # wrong type
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iat": datetime.now(timezone.utc),
    }
    token = jose_jwt.encode(
        payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM
    )
    result = decode_access_token(token)
    assert result is None


def test_decode_access_token_garbage() -> None:
    """decode_access_token returns None for garbage input."""
    assert decode_access_token("not.a.token") is None
    assert decode_access_token("") is None
    assert decode_access_token("abcdef.12345.xxxxx") is None


# ══════════════════════════════════════════════════════════════
# ROUND-TRIP: login flow verification
# ══════════════════════════════════════════════════════════════


def test_login_flow_round_trip() -> None:
    """Simulates a login flow: hash, store, verify, create token, decode."""
    password = "secure-p@ss!"
    hashed = hash_password(password)

    # Simulate login verification
    assert verify_password(password, hashed)

    # Create token as server would
    token = create_access_token(
        subject="admin@test.com",
        tenant_id="tenant-default",
        role="admin",
    )

    # Decode token on subsequent request
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "admin@test.com"
    assert payload["tenant_id"] == "tenant-default"
    assert payload["role"] == "admin"


# ══════════════════════════════════════════════════════════════
# TOKEN EXPIRATION EDGE CASES
# ══════════════════════════════════════════════════════════════


def test_token_expiration_exact_time() -> None:
    """Token created with 0-hour expiry is effectively expired."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        expires_delta=timedelta(seconds=0),
    )
    # Should be expired immediately
    payload = decode_access_token(token)
    assert payload is None


def test_token_expiration_future() -> None:
    """Token with future expiry decodes successfully."""
    token = create_access_token(
        subject="user@test.com",
        tenant_id="tenant-default",
        expires_delta=timedelta(days=30),
    )
    payload = decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "user@test.com"
