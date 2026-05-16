"""FastAPI dependencies — database session, auth, etc."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from neo4j import AsyncSession

from app.core.auth import decode_access_token
from app.core.database import neo4j_conn

security = HTTPBearer()


async def get_neo4j_session():
    async with neo4j_conn.session() as session:
        yield session


Neo4jSession = Annotated[AsyncSession, Depends(get_neo4j_session)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> dict[str, Any]:
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        )
    return {
        "user_id": payload.get("sub"),
        "tenant_id": payload.get("tenant_id"),
        "role": payload.get("role", "viewer"),
    }


CurrentUser = Annotated[dict[str, Any], Depends(get_current_user)]
