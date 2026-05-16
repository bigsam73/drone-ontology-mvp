"""Auth routes — login, register, token refresh."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr

from app.core.auth import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

# ── In-memory user store for MVP (replace with PostgreSQL in Phase 2) ──
_users: dict[str, dict[str, Any]] = {
    "admin@test.com": {
        "email": "admin@test.com",
        "password": hash_password("admin123"),
        "tenant_id": "tenant-default",
        "role": "admin",
    },
    "operator@test.com": {
        "email": "operator@test.com",
        "password": hash_password("operator123"),
        "tenant_id": "tenant-default",
        "role": "operator",
    },
}


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_id: str = "tenant-default"
    role: str = "viewer"


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    tenant_id: str


@router.post("/login")
async def login(req: LoginRequest) -> TokenResponse:
    """Authenticate and receive JWT."""
    user = _users.get(req.email)
    if not user or not verify_password(req.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(
        subject=req.email,
        tenant_id=user["tenant_id"],
        role=user["role"],
    )
    return TokenResponse(
        access_token=token,
        role=user["role"],
        tenant_id=user["tenant_id"],
    )


@router.post("/register", status_code=201)
async def register(req: RegisterRequest) -> TokenResponse:
    """Register a new user."""
    if req.email in _users:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )
    _users[req.email] = {
        "email": req.email,
        "password": hash_password(req.password),
        "tenant_id": req.tenant_id,
        "role": req.role,
    }
    token = create_access_token(
        subject=req.email,
        tenant_id=req.tenant_id,
        role=req.role,
    )
    return TokenResponse(
        access_token=token,
        role=req.role,
        tenant_id=req.tenant_id,
    )
