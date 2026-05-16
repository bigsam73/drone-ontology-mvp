"""Tests for engine.py — event processing, inference, and broadcast.

All Neo4j and Redis interactions are mocked.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio

from app.models.ontology import (
    OntologyChange,
    OntologyNode,
    TelemetryEvent,
)
from app.services import engine
from app.services import repository as repo
from tests.conftest import (
    SAMPLE_TENANT,
    make_node_record,
    set_session_fetch_result,
    set_session_single_result,
)


# ══════════════════════════════════════════════════════════════
# PROCESS TELEMETRY
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_process_telemetry_new_drone(
    mock_neo4j_session: AsyncMock,
    telemetry_event: TelemetryEvent,
    mock_redis_client: AsyncMock,
) -> None:
    """process_telemetry creates a new drone node when none exists."""
    # get_node returns None -> new drone
    await set_session_single_result(mock_neo4j_session, None)

    # _find_nearest_zone returns None (no zone)
    async def _run_fallback(query: str, **params) -> AsyncMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_fallback)

    change = await engine.process_telemetry(
        mock_neo4j_session, telemetry_event, mock_redis_client
    )

    assert isinstance(change, OntologyChange)
    assert change.type == "TELEMETRY"
    assert change.drone_id == "drone-001"
    assert any(c["action"] == "NODE_CREATED" for c in change.changes)


@pytest.mark.asyncio
async def test_process_telemetry_existing_drone(
    mock_neo4j_session: AsyncMock,
    telemetry_event: TelemetryEvent,
) -> None:
    """process_telemetry updates an existing drone node."""
    existing_record = make_node_record(
        OntologyNode(
            id="drone-001",
            type="DRONE",
            label="Drone drone-001",
            tenant_id=SAMPLE_TENANT,
            properties={
                "latitude": 40.7120,
                "longitude": -74.0065,
                "battery": 50,
                "altitude_m": 80,
                "speed_mps": 10.0,
                "heading": 45,
                "last_telemetry": "2026-05-16T12:00:00Z",
            },
            created_at="2026-05-16T12:00:00Z",
        )
    )

    # We'll use a counter to track distinct run() calls
    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter

        if call_count == 1:
            # get_node call
            result.single = MagicMock(return_value=existing_record)

        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_telemetry(
        mock_neo4j_session, telemetry_event
    )

    assert isinstance(change, OntologyChange)
    assert any(c["action"] == "TELEMETRY_UPDATED" for c in change.changes)


@pytest.mark.asyncio
async def test_process_telemetry_battery_low(
    mock_neo4j_session: AsyncMock,
    mock_redis_client: AsyncMock,
) -> None:
    """process_telemetry detects low battery (<20%)."""
    event = TelemetryEvent(
        event_type="TELEMETRY",
        drone_id="drone-001",
        tenant_id=SAMPLE_TENANT,
        payload={
            "latitude": 40.7128,
            "longitude": -74.0060,
            "battery_pct": 15,
            "altitude_m": 100,
            "speed_mps": 10,
            "heading": 0,
        },
    )

    existing_record = make_node_record(
        OntologyNode(
            id="drone-001",
            type="DRONE",
            label="Drone drone-001",
            tenant_id=SAMPLE_TENANT,
            properties={
                "latitude": 40.7120,
                "longitude": -74.0065,
                "battery": 50,
                "altitude_m": 80,
                "speed_mps": 10.0,
                "heading": 45,
                "last_telemetry": "2026-05-16T12:00:00Z",
            },
            created_at="2026-05-16T12:00:00Z",
        )
    )

    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter

        if call_count == 1:
            result.single = MagicMock(return_value=existing_record)

        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_telemetry(
        mock_neo4j_session, event, mock_redis_client
    )

    assert any(c["action"] == "BATTERY_LOW" for c in change.changes)
    battery_change = [c for c in change.changes if c["action"] == "BATTERY_LOW"][0]
    assert battery_change["battery_pct"] == 15


@pytest.mark.asyncio
async def test_process_telemetry_drone_moved(
    mock_neo4j_session: AsyncMock,
) -> None:
    """process_telemetry detects significant drone movement (>50m)."""
    event = TelemetryEvent(
        event_type="TELEMETRY",
        drone_id="drone-001",
        tenant_id=SAMPLE_TENANT,
        payload={
            "latitude": 40.7200,  # ~800m north from old lat
            "longitude": -74.0060,
            "battery_pct": 85,
            "altitude_m": 100,
            "speed_mps": 20,
            "heading": 0,
        },
    )

    existing_record = make_node_record(
        OntologyNode(
            id="drone-001",
            type="DRONE",
            label="Drone drone-001",
            tenant_id=SAMPLE_TENANT,
            properties={
                "latitude": 40.7128,
                "longitude": -74.0060,
                "battery": 85,
                "altitude_m": 80,
                "speed_mps": 10.0,
                "heading": 45,
                "last_telemetry": "2026-05-16T12:00:00Z",
            },
            created_at="2026-05-16T12:00:00Z",
        )
    )

    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter

        if call_count == 1:
            result.single = MagicMock(return_value=existing_record)

        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_telemetry(mock_neo4j_session, event)

    assert any(c["action"] == "DRONE_MOVED" for c in change.changes)
    moved = [c for c in change.changes if c["action"] == "DRONE_MOVED"][0]
    assert moved["distance_m"] > 50.0


# ══════════════════════════════════════════════════════════════
# PROCESS INCIDENT
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_process_incident_creates_incident_and_assigns(
    mock_neo4j_session: AsyncMock,
    incident_event: TelemetryEvent,
    mock_redis_client: AsyncMock,
) -> None:
    """process_incident creates incident node, links drone, infers responders."""
    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()

        if call_count == 1:
            # _find_nearest_zone query returns None
            result.single = MagicMock(return_value=None)
        elif call_count == 2:
            # create_node -> returns incident node
            result.single = MagicMock(return_value=None)
        elif call_count == 3:
            # create_relationship (REPORTED_BY)
            result.single = MagicMock(return_value=None)
        elif call_count == 4:
            # _find_nearest_zone for incident
            result.single = MagicMock(return_value=None)
        elif call_count == 5:
            # infer_responders_for_incident returns empty
            async def _aiter():
                return
                yield  # pragma: no cover

            result.__aiter__ = _aiter
            result.single = MagicMock(return_value=None)

        result.fetch = MagicMock(return_value=[])
        async def _aiter_empty():
            return
            yield  # pragma: no cover
        result.__aiter__ = _aiter_empty
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_incident(
        mock_neo4j_session, incident_event, mock_redis_client
    )

    assert isinstance(change, OntologyChange)
    assert any(c["action"] == "INCIDENT_CREATED" for c in change.changes)
    created = [c for c in change.changes if c["action"] == "INCIDENT_CREATED"][0]
    assert created["type"] == "FIRE"
    assert created["severity"] == "HIGH"


@pytest.mark.asyncio
async def test_process_incident_links_zone_and_responders(
    mock_neo4j_session: AsyncMock,
    incident_event: TelemetryEvent,
) -> None:
    """process_incident links to zone and assigns responders."""
    call_count = 0
    zone_result = {"z": MagicMock(), "dist": 100.0}
    zone_result["z"].get = lambda k, d=None: "zone-001" if k == "id" else d

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter

        if call_count == 1:
            # _find_nearest_zone: returns zone
            result.single = MagicMock(return_value=zone_result)
        elif call_count == 2:
            # create_node
            result.single = MagicMock(return_value=None)
        elif call_count == 3:
            # create_relationship (REPORTED_BY)
            result.single = MagicMock(return_value=None)
        elif call_count == 4:
            # _find_nearest_zone
            result.single = MagicMock(return_value=zone_result)
        elif call_count == 5:
            # infer_responders
            # Return a responder record
            res_node = MagicMock()
            res_node.get = lambda k, d=None: (
                "res-001" if k == "id" else
                "RESOURCE" if k == "type" else
                "Fire Station" if k == "label" else
                SAMPLE_TENANT if k == "tenant_id" else
                "2026-01-01" if k == "created_at" else d
            )

            async def _iter_responders():
                yield {
                    "res": res_node,
                    "distance_meters": 300.0,
                    "resource_type": "FIRE_TRUCK",
                }

            result.__aiter__ = _iter_responders
            result.single = MagicMock(return_value=None)

        # Subsequent calls (ASSIGNED_TO relationships)
        if call_count > 5:
            result.single = MagicMock(return_value=None)

        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_incident(mock_neo4j_session, incident_event)

    assert any(c["action"] == "INCIDENT_IN_ZONE" for c in change.changes)
    assert any(c["action"] == "RESPONDER_ASSIGNED" for c in change.changes)


# ══════════════════════════════════════════════════════════════
# PROCESS DETECTION
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_process_detection_creates_objects(
    mock_neo4j_session: AsyncMock,
    detection_event: TelemetryEvent,
) -> None:
    """process_detection creates detected objects and links them."""
    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        async def _aiter():
            return
            yield  # pragma: no cover

        result.__aiter__ = _aiter
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_detection(mock_neo4j_session, detection_event)

    assert isinstance(change, OntologyChange)
    assert change.type == "DETECTION"
    assert len(change.changes) == 4  # 2 object_detected + 2 DETECTED rels
    actions = [c["action"] for c in change.changes]
    assert actions.count("OBJECT_DETECTED") == 2


@pytest.mark.asyncio
async def test_process_detection_with_zone_link(
    mock_neo4j_session: AsyncMock,
    detection_event: TelemetryEvent,
) -> None:
    """process_detection links objects to nearest zone."""
    zone_result = {"z": MagicMock(), "dist": 50.0}
    zone_result["z"].get = lambda k, d=None: "zone-001" if k == "id" else d

    call_count = 0

    async def _run_side_effect(query: str, **params) -> AsyncMock:
        nonlocal call_count
        call_count += 1
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])

        if call_count in (1, 4):
            # _find_nearest_zone call (1 for each object)
            result.single = MagicMock(return_value=zone_result)
        else:
            async def _aiter():
                return
                yield  # pragma: no cover

            result.__aiter__ = _aiter

        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_side_effect)

    change = await engine.process_detection(mock_neo4j_session, detection_event)

    assert isinstance(change, OntologyChange)
    assert len(change.changes) == 4  # 2 objects * (OBJECT_DETECTED + DETECTED rel) = 4


# ══════════════════════════════════════════════════════════════
# HELPER: _label_to_type
# ══════════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "label,expected",
    [
        ("person", "PERSON"),
        ("car", "VEHICLE"),
        ("truck", "VEHICLE"),
        ("fire_truck", "VEHICLE"),
        ("fire", "INCIDENT"),
        ("construction_material", "ASSET"),
        ("crane", "ASSET"),
        ("hose", "EQUIPMENT"),
        ("drone", "DRONE"),
        ("smoke", "INCIDENT"),
        ("unknown_thing", "UNKNOWN"),
        ("Person", "PERSON"),  # case insensitive
        ("CAR", "VEHICLE"),
    ],
)
def test_label_to_type(label: str, expected: str) -> None:
    assert engine._label_to_type(label) == expected


# ══════════════════════════════════════════════════════════════
# HELPER: _estimate_geo_position
# ══════════════════════════════════════════════════════════════


def test_estimate_geo_position_center() -> None:
    """Objects at image center estimate near scan position."""
    lat, lng = engine._estimate_geo_position(
        scan_lat=40.7128,
        scan_lng=-74.0060,
        bbox=[310, 230, 330, 250],  # approx center of 640x480
    )
    assert abs(lat - 40.7128) < 0.001
    assert abs(lng - (-74.0060)) < 0.001


def test_estimate_geo_position_offset() -> None:
    """Objects off-center estimate shifted position."""
    lat, lng = engine._estimate_geo_position(
        scan_lat=40.7128,
        scan_lng=-74.0060,
        bbox=[0, 0, 50, 50],  # top-left corner
    )
    # Should be offset to the west (negative lng delta) and north (positive lat delta)
    assert lat != 40.7128 or lng != -74.0060


# ══════════════════════════════════════════════════════════════
# RECENT EVENTS
# ══════════════════════════════════════════════════════════════


def test_get_recent_events() -> None:
    """get_recent_events returns events from the in-memory log."""
    # Reset event log
    engine._event_log.clear()
    engine._log_event("TEST", "drone-001", {"msg": "hello"})

    events = engine.get_recent_events(limit=10)
    assert len(events) == 1
    assert events[0]["event_type"] == "TEST"
    assert events[0]["source"] == "drone-001"
    assert events[0]["payload"]["msg"] == "hello"


def test_get_recent_events_empty() -> None:
    """get_recent_events returns empty list when no events logged."""
    engine._event_log.clear()
    assert engine.get_recent_events() == []


def test_event_log_capped() -> None:
    """Event log is capped at MAX_EVENT_LOG entries."""
    engine._event_log.clear()
    for i in range(engine.MAX_EVENT_LOG + 50):
        engine._log_event("BULK", f"src-{i}", {"idx": i})
    assert len(engine._event_log) == engine.MAX_EVENT_LOG


# ══════════════════════════════════════════════════════════════
# BROADCAST CHANGE
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_broadcast_change(mock_redis_client: AsyncMock) -> None:
    """broadcast_change publishes to the correct channel."""
    change = OntologyChange(type="TEST", drone_id="drone-001")
    await engine.broadcast_change(mock_redis_client, SAMPLE_TENANT, change)

    mock_redis_client.publish.assert_awaited_once()
    args = mock_redis_client.publish.await_args
    assert args is not None
    assert args[0][0] == f"ontology:changes:{SAMPLE_TENANT}"


@pytest.mark.asyncio
async def test_broadcast_change_no_redis() -> None:
    """broadcast_change is a no-op when redis_client is None."""
    change = OntologyChange(type="TEST", drone_id="drone-001")
    # Should not raise
    await engine.broadcast_change(None, SAMPLE_TENANT, change)


# ══════════════════════════════════════════════════════════════
# _find_nearest_zone
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_find_nearest_zone_found(mock_neo4j_session: AsyncMock) -> None:
    """_find_nearest_zone returns nearest zone info."""
    zone_node = MagicMock()
    zone_node.get = lambda k, d=None: "zone-001" if k == "id" else d

    async def _run(query: str, **params) -> AsyncMock:
        result = AsyncMock()
        result.single = MagicMock(return_value={"z": zone_node, "dist": 100.0})
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    result = await engine._find_nearest_zone(
        mock_neo4j_session, 40.7128, -74.0060, SAMPLE_TENANT
    )

    assert result is not None
    assert result["id"] == "zone-001"
    assert result["distance"] == 100.0


@pytest.mark.asyncio
async def test_find_nearest_zone_not_found(mock_neo4j_session: AsyncMock) -> None:
    """_find_nearest_zone returns None when no zones exist."""
    async def _run(query: str, **params) -> AsyncMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    result = await engine._find_nearest_zone(
        mock_neo4j_session, 40.7128, -74.0060, SAMPLE_TENANT
    )

    assert result is None
