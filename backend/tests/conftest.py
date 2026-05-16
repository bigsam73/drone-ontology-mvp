"""pytest fixtures, mocks, and sample data for Drone Ontology tests."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, PropertyMock

import pytest
import pytest_asyncio

from app.models.ontology import (
    DroneNode,
    IncidentNode,
    OntologyNode,
    RelationshipData,
    ResourceNode,
    TelemetryEvent,
    ZoneNode,
)


# ══════════════════════════════════════════════════════════════
# Sample test data
# ══════════════════════════════════════════════════════════════

SAMPLE_TENANT = "tenant-test"

SAMPLE_DRONE_NODE = OntologyNode(
    id="drone-001",
    type="DRONE",
    label="Drone drone-001",
    tenant_id=SAMPLE_TENANT,
    properties={
        "model": "DJI M30T",
        "status": "ACTIVE",
        "battery": 85,
        "latitude": 40.7128,
        "longitude": -74.0060,
        "altitude_m": 100,
        "speed_mps": 15.0,
        "heading": 90,
    },
    created_at="2026-05-16T12:00:00Z",
)

SAMPLE_ZONE_NODE = ZoneNode.create(
    zone_id="zone-001",
    name="Zone Alpha",
    lat=40.7128,
    lng=-74.0060,
    radius_m=1000,
    tenant_id=SAMPLE_TENANT,
)

SAMPLE_INCIDENT_NODE = IncidentNode.create(
    incident_id="incident-001",
    incident_type="FIRE",
    severity="HIGH",
    lat=40.7130,
    lng=-74.0055,
    tenant_id=SAMPLE_TENANT,
    description="Fire at building 42",
    reported_by="drone-001",
    status="ACTIVE",
)

SAMPLE_RESOURCE_NODE = ResourceNode.create(
    resource_id="resource-001",
    name="Fire Station 1",
    res_type="FIRE_TRUCK",
    lat=40.7100,
    lng=-74.0080,
    tenant_id=SAMPLE_TENANT,
    available=True,
)

SAMPLE_PERSON_NODE = OntologyNode(
    id="person-001",
    type="PERSON",
    label="John Doe",
    tenant_id=SAMPLE_TENANT,
    properties={"role": "operator", "email": "john@example.com"},
    created_at="2026-05-16T12:00:00Z",
)

SAMPLE_VEHICLE_NODE = OntologyNode(
    id="vehicle-001",
    type="VEHICLE",
    label="Truck 42",
    tenant_id=SAMPLE_TENANT,
    properties={
        "latitude": 40.7135,
        "longitude": -74.0050,
    },
    created_at="2026-05-16T12:00:00Z",
)


# ══════════════════════════════════════════════════════════════
# Helper to create a mock Neo4j record (node)
# ══════════════════════════════════════════════════════════════


class MockNode:
    """Simulates a Neo4j Node object returned in a record."""

    def __init__(self, **props: Any) -> None:
        self._properties = dict(props)
        self.element_id = props.get("id", "mock-id")
        self.type = props.get("type", "UNKNOWN")

    def __getitem__(self, key: str) -> Any:
        return self._properties.get(key)

    def get(self, key: str, default: Any = None) -> Any:
        return self._properties.get(key, default)

    def __setitem__(self, key: str, value: Any) -> None:
        self._properties[key] = value

    def __contains__(self, key: str) -> bool:
        return key in self._properties

    def __iter__(self):
        return iter(self._properties.items())

    def items(self):
        return self._properties.items()


class MockRelationship:
    """Simulates a Neo4j Relationship object."""

    def __init__(self, **props: Any) -> None:
        self._properties = dict(props)
        self.type = props.get("type", "RELATED_TO")
        self.start_node = MagicMock()
        self.start_node.get.return_value = props.get("source_id", "src")
        self.start_node.element_id = props.get("source_id", "src")
        self.end_node = MagicMock()
        self.end_node.get.return_value = props.get("target_id", "tgt")
        self.end_node.element_id = props.get("target_id", "tgt")

    def get(self, key: str, default: Any = None) -> Any:
        return self._properties.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self._properties.get(key)

    def __iter__(self):
        return iter(self._properties.items())

    def items(self):
        return self._properties.items()


def make_node_record(node: OntologyNode) -> list:
    """Create a mock Neo4j record (list with one MockNode) from an OntologyNode."""
    props = {
        "id": node.id,
        "type": node.type,
        "label": node.label,
        "tenant_id": node.tenant_id,
        "created_at": node.created_at,
        **node.properties,
    }
    return [MockNode(**props)]


def make_record_from_dict(props: dict[str, Any]) -> list:
    """Create a mock Neo4j record from a raw dict."""
    return [MockNode(**props)]


def make_single_record_from_node(node: OntologyNode) -> MagicMock:
    """Create a mock 'single' record result (for session.run().single())."""
    rec = make_node_record(node)
    mock_single = MagicMock()
    mock_single.__getitem__ = lambda self, k: rec[k]
    # For accessing like `rec["n"]`
    mock_single.__getitem__ = lambda self, k: rec[0] if k == "n" else None
    return mock_single


# ══════════════════════════════════════════════════════════════
# Fixtures
# ══════════════════════════════════════════════════════════════


@pytest.fixture
def sample_drone_node() -> OntologyNode:
    return SAMPLE_DRONE_NODE.model_copy(deep=True)


@pytest.fixture
def sample_zone_node() -> ZoneNode:
    return SAMPLE_ZONE_NODE.model_copy(deep=True)


@pytest.fixture
def sample_incident_node() -> IncidentNode:
    return SAMPLE_INCIDENT_NODE.model_copy(deep=True)


@pytest.fixture
def sample_resource_node() -> ResourceNode:
    return SAMPLE_RESOURCE_NODE.model_copy(deep=True)


@pytest.fixture
def sample_tenant() -> str:
    return SAMPLE_TENANT


@pytest_asyncio.fixture
async def mock_neo4j_session() -> AsyncMock:
    """Create a fully mocked Neo4j AsyncSession.

    The returned AsyncMock has:
      - session.run() -> AsyncMock (returns a result mock)
      - result.single() -> MagicMock (returns None by default)
      - result.fetch() -> MagicMock (returns [] by default)
      - async iteration over result yields []
    """
    session = AsyncMock(spec=["run"])

    async def _run(query: str, **params: Any) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        # Make the result async-iterable (empty by default)
        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter
        return result

    session.run = AsyncMock(side_effect=_run)
    return session


@pytest_asyncio.fixture
async def mock_redis_client() -> AsyncMock:
    """Create a mocked Redis async client."""
    client = AsyncMock(spec=["publish", "ping", "get", "set", "exists", "delete"])
    client.publish = AsyncMock(return_value=1)
    client.ping = AsyncMock(return_value=True)
    return client


@pytest.fixture
def telemetry_event() -> TelemetryEvent:
    return TelemetryEvent(
        event_type="TELEMETRY",
        drone_id="drone-001",
        tenant_id=SAMPLE_TENANT,
        timestamp="2026-05-16T12:30:00Z",
        payload={
            "latitude": 40.7128,
            "longitude": -74.0060,
            "battery_pct": 85,
            "altitude_m": 100,
            "speed_mps": 15.0,
            "heading": 90,
            "status": "ACTIVE",
            "model": "DJI M30T",
        },
    )


@pytest.fixture
def incident_event() -> TelemetryEvent:
    return TelemetryEvent(
        event_type="INCIDENT",
        drone_id="drone-001",
        tenant_id=SAMPLE_TENANT,
        timestamp="2026-05-16T12:35:00Z",
        payload={
            "incident_type": "FIRE",
            "severity": "HIGH",
            "latitude": 40.7130,
            "longitude": -74.0055,
            "description": "Fire at building 42",
        },
    )


@pytest.fixture
def detection_event() -> TelemetryEvent:
    return TelemetryEvent(
        event_type="DETECTION",
        drone_id="drone-001",
        tenant_id=SAMPLE_TENANT,
        timestamp="2026-05-16T12:32:00Z",
        payload={
            "latitude": 40.7128,
            "longitude": -74.0060,
            "altitude_m": 80,
            "objects": [
                {
                    "label": "person",
                    "confidence": 0.95,
                    "bbox": [300, 200, 340, 280],
                },
                {
                    "label": "car",
                    "confidence": 0.88,
                    "bbox": [100, 150, 160, 200],
                },
            ],
        },
    )


# ── Helper to set up a session that returns a specific single record ──


async def set_session_single_result(
    session: AsyncMock, records: list | None
) -> None:
    """Configure session.run().single() to return given records.

    The run method returns a result mock whose .single() returns the record.
    """

    async def _run_with_result(query: str, **params: Any) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=records[0] if records else None)
        result.fetch = MagicMock(return_value=records or [])

        async def _aiter():
            for r in (records or []):
                yield r

        result.__aiter__ = _aiter
        return result

    session.run = AsyncMock(side_effect=_run_with_result)


async def set_session_fetch_result(
    session: AsyncMock, records: list[Any]
) -> None:
    """Configure session.run().fetch() to return given list of records."""

    async def _run_with_fetch(query: str, **params: Any) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=records[0] if records else None)
        result.fetch = MagicMock(return_value=records)

        async def _aiter():
            for r in records:
                yield r

        result.__aiter__ = _aiter
        return result

    session.run = AsyncMock(side_effect=_run_with_fetch)
