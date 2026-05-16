"""Tests for API routes — health check, ontology endpoints, auth.

Uses FastAPI TestClient with mocked dependencies.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_neo4j_session
from app.api.routes import health, auth as auth_routes, ontology
from app.core.auth import create_access_token
from tests.conftest import SAMPLE_TENANT


# ══════════════════════════════════════════════════════════════
# Helpers
# ══════════════════════════════════════════════════════════════


def _make_app(mock_session: AsyncMock) -> FastAPI:
    """Create a test FastAPI app with mocked dependencies."""
    app = FastAPI()

    # Override deps
    async def override_get_neo4j_session():
        yield mock_session

    async def override_get_current_user():
        return {
            "user_id": "admin@test.com",
            "tenant_id": SAMPLE_TENANT,
            "role": "admin",
        }

    app.dependency_overrides[get_neo4j_session] = override_get_neo4j_session
    app.dependency_overrides[get_current_user] = override_get_current_user

    app.include_router(health.router)
    app.include_router(auth_routes.router, prefix="/api/v1")
    app.include_router(ontology.router, prefix="/api/v1")
    return app


def _get_valid_token() -> str:
    return create_access_token(
        subject="admin@test.com",
        tenant_id=SAMPLE_TENANT,
        role="admin",
    )


# ══════════════════════════════════════════════════════════════
# HEALTH ENDPOINT
# ══════════════════════════════════════════════════════════════


def test_health_endpoint() -> None:
    """GET /health returns 200 with service info."""
    app = FastAPI()
    app.include_router(health.router)
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "Drone Ontology API"
    assert data["version"] == "0.1.0"
    assert "timestamp" in data


# ══════════════════════════════════════════════════════════════
# AUTH: LOGIN ENDPOINT
# ══════════════════════════════════════════════════════════════


def test_login_valid(mock_neo4j_session: AsyncMock) -> None:
    """POST /api/v1/auth/login with valid credentials returns token."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "admin123"},
    )

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["role"] == "admin"
    assert data["tenant_id"] == "tenant-default"


def test_login_invalid_password(mock_neo4j_session: AsyncMock) -> None:
    """POST /api/v1/auth/login with wrong password returns 401."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "wrong"},
    )

    assert response.status_code == 401
    data = response.json()
    assert "Invalid email or password" in data["detail"]


def test_login_unknown_user(mock_neo4j_session: AsyncMock) -> None:
    """POST /api/v1/auth/login with unknown email returns 401."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "unknown@test.com", "password": "password123"},
    )

    assert response.status_code == 401


def test_login_operator(mock_neo4j_session: AsyncMock) -> None:
    """POST /api/v1/auth/login with operator credentials."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "operator@test.com", "password": "operator123"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["role"] == "operator"


# ══════════════════════════════════════════════════════════════
# ONTOLOGY: SUMMARY
# ══════════════════════════════════════════════════════════════


def test_ontology_summary_authenticated(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/summary returns summary when authenticated."""
    # Mock the repo.get_ontology_summary calls
    call_count = 0

    async def _run_summary(query: str, **params) -> MagicMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()

        if call_count == 1:
            r = MagicMock()
            r.__getitem__ = lambda self, k: 42
            result.single = MagicMock(return_value=r)
        elif call_count == 2:
            r = MagicMock()
            r.__getitem__ = lambda self, k: 17
            result.single = MagicMock(return_value=r)
        elif call_count == 3:
            async def _iter():
                yield {"type": "DRONE", "count": 20}

            result.__aiter__ = _iter
            result.single = MagicMock(return_value=None)
        elif call_count == 4:
            r = MagicMock()
            r.__getitem__ = lambda self, k: 3
            result.single = MagicMock(return_value=r)

        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_summary)

    app = _make_app(mock_neo4j_session)
    client = TestClient(app)
    token = _get_valid_token()

    response = client.get(
        "/api/v1/ontology/summary",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["total_objects"] == 42
    assert data["total_relationships"] == 17
    assert data["active_incidents"] == 3


# ══════════════════════════════════════════════════════════════
# ONTOLOGY: NODES
# ══════════════════════════════════════════════════════════════


def test_ontology_nodes_authenticated(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/nodes returns node list when authenticated."""
    from tests.conftest import MockNode, make_node_record
    from app.models.ontology import OntologyNode

    node = make_node_record(
        OntologyNode(id="drone-001", type="DRONE", label="D1", tenant_id=SAMPLE_TENANT)
    )

    async def _run_nodes(query: str, **params) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[node])

        async def _aiter():
            yield node

        result.__aiter__ = _aiter
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_nodes)

    app = _make_app(mock_neo4j_session)
    client = TestClient(app)
    token = _get_valid_token()

    response = client.get(
        "/api/v1/ontology/nodes",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert "nodes" in data
    assert len(data["nodes"]) >= 1


# ══════════════════════════════════════════════════════════════
# ONTOLOGY: QUERY NEAREST
# ══════════════════════════════════════════════════════════════


def test_query_nearest_authenticated(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/query/nearest returns nearest nodes."""
    # First call: get_node
    from tests.conftest import make_node_record
    from app.models.ontology import OntologyNode

    ref_record = make_node_record(
        OntologyNode(
            id="ref-1",
            type="DRONE",
            label="Ref",
            tenant_id=SAMPLE_TENANT,
            properties={"latitude": 40.7128, "longitude": -74.0060},
        )
    )

    call_count = 0

    async def _run(query: str, **params) -> MagicMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()

        if call_count == 1:
            result.single = MagicMock(return_value=ref_record)
        else:
            near_node = make_node_record(
                OntologyNode(
                    id="near-1",
                    type="ZONE",
                    label="Near Zone",
                    tenant_id=SAMPLE_TENANT,
                    properties={"latitude": 40.7130, "longitude": -74.0055},
                )
            )

            async def _iter():
                yield {"n": near_node[0], "distance_meters": 55.0}

            result.__aiter__ = _iter
            result.single = MagicMock(return_value=None)

        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    app = _make_app(mock_neo4j_session)
    client = TestClient(app)
    token = _get_valid_token()

    response = client.get(
        "/api/v1/ontology/query/nearest?node_id=ref-1",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["reference_node_id"] == "ref-1"
    assert len(data["results"]) >= 1


# ══════════════════════════════════════════════════════════════
# UNAUTHORIZED ACCESS
# ══════════════════════════════════════════════════════════════


def test_ontology_summary_no_token(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/summary without token returns 401."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.get("/api/v1/ontology/summary")

    assert response.status_code in (401, 403)


def test_ontology_nodes_no_token(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/nodes without token returns 401."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.get("/api/v1/ontology/nodes")

    assert response.status_code in (401, 403)


def test_query_nearest_no_token(mock_neo4j_session: AsyncMock) -> None:
    """GET /api/v1/ontology/query/nearest without token returns 401."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.get("/api/v1/ontology/query/nearest?node_id=ref-1")

    assert response.status_code in (401, 403)


def test_all_endpoints_require_auth(mock_neo4j_session: AsyncMock) -> None:
    """All ontology endpoints return 401 without auth token."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    protected_routes = [
        ("GET", "/api/v1/ontology/summary"),
        ("GET", "/api/v1/ontology/nodes"),
        ("GET", "/api/v1/ontology/nodes/abc"),
        ("DELETE", "/api/v1/ontology/nodes/abc"),
        ("GET", "/api/v1/ontology/query/nearest?node_id=ref-1"),
        ("GET", "/api/v1/ontology/query/path?from_id=a&to_id=b"),
        ("GET", "/api/v1/ontology/query/responders?incident_id=inc-1"),
        ("POST", "/api/v1/ontology/events"),
        ("POST", "/api/v1/ontology/simulate"),
    ]

    for method, path in protected_routes:
        response = client.request(method, path)
        assert response.status_code in (
            401,
            403,
        ), f"{method} {path} should return 401, got {response.status_code}"


# ══════════════════════════════════════════════════════════════
# VALID TOKEN BUT EXPIRED
# ══════════════════════════════════════════════════════════════


def test_expired_token_rejected(mock_neo4j_session: AsyncMock) -> None:
    """Requests with expired token return 401."""
    from datetime import timedelta

    expired_token = create_access_token(
        subject="admin@test.com",
        tenant_id=SAMPLE_TENANT,
        role="admin",
        expires_delta=timedelta(seconds=-1),
    )

    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.get(
        "/api/v1/ontology/summary",
        headers={"Authorization": f"Bearer {expired_token}"},
    )

    assert response.status_code in (401, 403)


# ══════════════════════════════════════════════════════════════
# HEALTH IS PUBLIC
# ══════════════════════════════════════════════════════════════


def test_health_is_public(mock_neo4j_session: AsyncMock) -> None:
    """Health endpoint does not require authentication."""
    app = _make_app(mock_neo4j_session)
    client = TestClient(app)

    response = client.get("/health")
    assert response.status_code == 200
