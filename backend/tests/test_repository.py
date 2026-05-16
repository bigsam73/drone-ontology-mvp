"""Tests for repository.py — Neo4j graph CRUD and inference queries.

All Neo4j interactions are mocked using unittest.mock.AsyncMock.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio

from app.models.ontology import (
    DroneNode,
    IncidentNode,
    OntologyNode,
    RelationshipData,
    ResourceNode,
    ZoneNode,
)
from app.services import repository as repo
from tests.conftest import (
    MockNode,
    SAMPLE_TENANT,
    make_node_record,
    make_record_from_dict,
    set_session_fetch_result,
    set_session_single_result,
)


# ══════════════════════════════════════════════════════════════
# CREATE NODE
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_create_node(mock_neo4j_session: AsyncMock) -> None:
    """create_node should MERGE the node and return a dict."""
    node = OntologyNode(
        id="test-1",
        type="DRONE",
        label="Test Drone",
        tenant_id=SAMPLE_TENANT,
        properties={"battery": 100},
    )
    record = make_node_record(node)
    await set_session_single_result(mock_neo4j_session, record)

    result = await repo.create_node(mock_neo4j_session, node)

    assert result is not None
    assert result["id"] == "test-1"
    assert result["type"] == "DRONE"
    assert result["tenant_id"] == SAMPLE_TENANT
    assert result["properties"]["battery"] == 100
    mock_neo4j_session.run.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_node_default_fallback(mock_neo4j_session: AsyncMock) -> None:
    """When session returns None, create_node returns minimal dict with id."""
    node = OntologyNode(
        id="fallback-1", type="DRONE", label="Fallback", tenant_id=SAMPLE_TENANT
    )
    await set_session_single_result(mock_neo4j_session, None)

    result = await repo.create_node(mock_neo4j_session, node)

    assert result == {"id": "fallback-1"}
    mock_neo4j_session.run.assert_awaited_once()


# ══════════════════════════════════════════════════════════════
# GET NODE
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_node_found(mock_neo4j_session: AsyncMock) -> None:
    """get_node should return the node dict when found."""
    node = OntologyNode(
        id="drone-001",
        type="DRONE",
        label="Drone drone-001",
        tenant_id=SAMPLE_TENANT,
        properties={"battery": 85},
    )
    record = make_node_record(node)
    await set_session_single_result(mock_neo4j_session, record)

    result = await repo.get_node(mock_neo4j_session, "drone-001", SAMPLE_TENANT)

    assert result is not None
    assert result["id"] == "drone-001"
    assert result["type"] == "DRONE"
    assert result["properties"]["battery"] == 85


@pytest.mark.asyncio
async def test_get_node_not_found(mock_neo4j_session: AsyncMock) -> None:
    """get_node should return None when no record found."""
    await set_session_single_result(mock_neo4j_session, None)

    result = await repo.get_node(mock_neo4j_session, "nonexistent", SAMPLE_TENANT)

    assert result is None


# ══════════════════════════════════════════════════════════════
# DELETE NODE
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_delete_node_exists(mock_neo4j_session: AsyncMock) -> None:
    """delete_node returns True when a node is deleted."""
    # Simulate count(n) returning 1
    rec = MagicMock()
    rec.__getitem__ = lambda self, k: 1  # rec[0] == 1
    rec.__getitem__ = lambda self, k: 1  # rec[0] == 1

    async def _run(query: str, **params) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=rec)
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    deleted = await repo.delete_node(mock_neo4j_session, "drone-001", SAMPLE_TENANT)

    assert deleted is True


@pytest.mark.asyncio
async def test_delete_node_not_found(mock_neo4j_session: AsyncMock) -> None:
    """delete_node returns False when no node matched."""
    rec = MagicMock()
    rec.__getitem__ = lambda self, k: 0  # rec[0] == 0

    async def _run(query: str, **params) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=rec)
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    deleted = await repo.delete_node(mock_neo4j_session, "nonexistent", SAMPLE_TENANT)

    assert deleted is False


# ══════════════════════════════════════════════════════════════
# LIST NODES
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_list_nodes_all(mock_neo4j_session: AsyncMock) -> None:
    """list_nodes with no type filter returns all nodes."""
    node1 = make_node_record(
        OntologyNode(id="n1", type="DRONE", label="D1", tenant_id=SAMPLE_TENANT)
    )
    node2 = make_node_record(
        OntologyNode(id="n2", type="ZONE", label="Z1", tenant_id=SAMPLE_TENANT)
    )
    await set_session_fetch_result(mock_neo4j_session, [node1, node2])

    results = await repo.list_nodes(mock_neo4j_session, SAMPLE_TENANT)

    assert len(results) == 2
    assert results[0]["id"] == "n1"
    assert results[1]["id"] == "n2"


@pytest.mark.asyncio
async def test_list_nodes_filtered(mock_neo4j_session: AsyncMock) -> None:
    """list_nodes with type filter only queries that type."""
    node = make_node_record(
        OntologyNode(id="n1", type="DRONE", label="D1", tenant_id=SAMPLE_TENANT)
    )
    await set_session_fetch_result(mock_neo4j_session, [node])

    results = await repo.list_nodes(mock_neo4j_session, SAMPLE_TENANT, node_type="DRONE")

    assert len(results) == 1
    assert results[0]["type"] == "DRONE"
    # Verify the query contained the type filter
    call_args = mock_neo4j_session.run.await_args
    assert call_args is not None
    assert "type: $type" in call_args[0][0]


# ══════════════════════════════════════════════════════════════
# GET NODE WITH RELATIONS
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_node_with_relations(mock_neo4j_session: AsyncMock) -> None:
    """get_node_with_relations returns node with incoming/outgoing."""
    node_record = make_node_record(
        OntologyNode(id="n1", type="DRONE", label="D1", tenant_id=SAMPLE_TENANT)
    )
    await set_session_single_result(mock_neo4j_session, node_record)

    # Set up incoming/outgoing results on subsequent runs
    incoming_rec = {
        "src_id": "src-1",
        "src_label": "Source",
        "rel_type": "MONITORS",
        "rel_props": {},
    }
    outgoing_rec = {
        "tgt_id": "tgt-1",
        "tgt_label": "Target",
        "rel_type": "LOCATED_IN",
        "rel_props": {},
    }

    run_count = 0

    async def _run_multi(query: str, **params) -> MagicMock:
        nonlocal run_count
        run_count += 1
        result = AsyncMock()

        if run_count == 1:
            # First call: get_node
            result.single = MagicMock(return_value=node_record)
        elif run_count == 2:
            # Second call: incoming
            async def _iter_incoming():
                yield incoming_rec

            result.__aiter__ = _iter_incoming
            result.single = MagicMock(return_value=None)
        elif run_count == 3:
            # Third call: outgoing
            async def _iter_outgoing():
                yield outgoing_rec

            result.__aiter__ = _iter_outgoing
            result.single = MagicMock(return_value=None)

        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_multi)

    result = await repo.get_node_with_relations(mock_neo4j_session, "n1", SAMPLE_TENANT)

    assert result is not None
    assert result["id"] == "n1"
    assert len(result["incoming_relationships"]) == 1
    assert result["incoming_relationships"][0]["source"]["id"] == "src-1"
    assert len(result["outgoing_relationships"]) == 1
    assert result["outgoing_relationships"][0]["target"]["id"] == "tgt-1"


@pytest.mark.asyncio
async def test_get_node_with_relations_not_found(mock_neo4j_session: AsyncMock) -> None:
    """get_node_with_relations returns None when node not found."""
    await set_session_single_result(mock_neo4j_session, None)

    result = await repo.get_node_with_relations(
        mock_neo4j_session, "nonexistent", SAMPLE_TENANT
    )

    assert result is None


# ══════════════════════════════════════════════════════════════
# ONTOLOGY SUMMARY
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_ontology_summary(mock_neo4j_session: AsyncMock) -> None:
    """get_ontology_summary returns aggregated stats."""
    counts = []
    run_call = 0

    async def _run_summary(query: str, **params) -> MagicMock:
        nonlocal run_call
        run_call += 1
        result = AsyncMock()

        if run_call == 1:
            # total_nodes
            r = MagicMock()
            r.__getitem__ = lambda self, k: 10
            result.single = MagicMock(return_value=r)
        elif run_call == 2:
            # total_rels
            r = MagicMock()
            r.__getitem__ = lambda self, k: 25
            result.single = MagicMock(return_value=r)
        elif run_call == 3:
            # types_result
            async def _iter_types():
                yield {"type": "DRONE", "count": 5}
                yield {"type": "ZONE", "count": 3}
                yield {"type": "INCIDENT", "count": 2}

            result.__aiter__ = _iter_types
            result.single = MagicMock(return_value=None)
        elif run_call == 4:
            # active_incidents
            r = MagicMock()
            r.__getitem__ = lambda self, k: 2
            result.single = MagicMock(return_value=r)

        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_summary)

    summary = await repo.get_ontology_summary(mock_neo4j_session, SAMPLE_TENANT)

    assert summary["total_objects"] == 10
    assert summary["total_relationships"] == 25
    assert summary["active_incidents"] == 2
    assert summary["objects_by_type"] == {"DRONE": 5, "ZONE": 3, "INCIDENT": 2}


# ══════════════════════════════════════════════════════════════
# CREATE RELATIONSHIP
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_create_relationship(mock_neo4j_session: AsyncMock) -> None:
    """create_relationship should MERGE and return relationship data."""
    rel = RelationshipData(
        source_id="drone-001",
        target_id="zone-001",
        type="LOCATED_IN",
        properties={"since": "2026-01-01"},
    )

    from tests.conftest import MockRelationship

    mock_rel = MockRelationship(
        type="LOCATED_IN",
        source_id="drone-001",
        target_id="zone-001",
        since="2026-01-01",
    )
    # _rel_to_dict expects record[0] to be the relationship
    record = [mock_rel]
    await set_session_single_result(mock_neo4j_session, record)

    result = await repo.create_relationship(mock_neo4j_session, rel, SAMPLE_TENANT)

    assert result is not None
    assert result["type"] == "LOCATED_IN"
    mock_neo4j_session.run.assert_awaited_once()


# ══════════════════════════════════════════════════════════════
# FIND NEAREST
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_find_nearest(mock_neo4j_session: AsyncMock) -> None:
    """find_nearest returns geographically nearest nodes."""
    # First call: get_node returns ref node with lat/lng
    ref_record = make_node_record(
        OntologyNode(
            id="ref-1",
            type="DRONE",
            label="Ref Drone",
            tenant_id=SAMPLE_TENANT,
            properties={"latitude": 40.7128, "longitude": -74.0060},
        )
    )

    run_count = 0

    async def _run_nearest(query: str, **params) -> MagicMock:
        nonlocal run_count
        run_count += 1
        result = AsyncMock()

        if run_count == 1:
            # get_node
            result.single = MagicMock(return_value=ref_record)
        else:
            # find_nearest query
            near_node = make_node_record(
                OntologyNode(
                    id="near-1",
                    type="ZONE",
                    label="Near Zone",
                    tenant_id=SAMPLE_TENANT,
                    properties={"latitude": 40.7130, "longitude": -74.0055},
                )
            )

            async def _iter_near():
                yield {"n": near_node[0], "distance_meters": 50.0}

            result.__aiter__ = _iter_near
            result.single = MagicMock(return_value=None)

        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_nearest)

    results = await repo.find_nearest(mock_neo4j_session, "ref-1", SAMPLE_TENANT)

    assert len(results) == 1
    assert results[0]["id"] == "near-1"
    assert results[0]["distance_meters"] == 50.0


@pytest.mark.asyncio
async def test_find_nearest_no_location(mock_neo4j_session: AsyncMock) -> None:
    """find_nearest returns [] when ref node has no lat/lng."""
    ref_record = make_node_record(
        OntologyNode(
            id="ref-1",
            type="DRONE",
            label="No Location",
            tenant_id=SAMPLE_TENANT,
            properties={},
        )
    )
    await set_session_single_result(mock_neo4j_session, ref_record)

    results = await repo.find_nearest(mock_neo4j_session, "ref-1", SAMPLE_TENANT)

    assert results == []


@pytest.mark.asyncio
async def test_find_nearest_ref_not_found(mock_neo4j_session: AsyncMock) -> None:
    """find_nearest returns [] when ref node doesn't exist."""
    await set_session_single_result(mock_neo4j_session, None)

    results = await repo.find_nearest(mock_neo4j_session, "nonexistent", SAMPLE_TENANT)

    assert results == []


# ══════════════════════════════════════════════════════════════
# FIND SHORTEST PATH
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_find_shortest_path_found(mock_neo4j_session: AsyncMock) -> None:
    """find_shortest_path returns path nodes, relationships, and length."""
    rec = MagicMock()
    rec.__getitem__ = lambda self, k: (
        [
            {"id": "a", "label": "Node A", "type": "DRONE"},
            {"id": "b", "label": "Node B", "type": "ZONE"},
        ]
        if k == "nodes"
        else (["LOCATED_IN"] if k == "relationships" else 1)
    )

    async def _run_path(query: str, **params) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=rec)
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_path)

    path = await repo.find_shortest_path(
        mock_neo4j_session, "a", "b", SAMPLE_TENANT, max_depth=5
    )

    assert path is not None
    assert len(path["path"]) == 2
    assert path["path"][0]["id"] == "a"
    assert path["path"][1]["id"] == "b"
    assert path["relationships"] == ["LOCATED_IN"]
    assert path["length"] == 1


@pytest.mark.asyncio
async def test_find_shortest_path_not_found(mock_neo4j_session: AsyncMock) -> None:
    """find_shortest_path returns None when no path exists."""
    async def _run_path(query: str, **params) -> MagicMock:
        result = AsyncMock()
        result.single = MagicMock(return_value=None)
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_path)

    path = await repo.find_shortest_path(
        mock_neo4j_session, "a", "b", SAMPLE_TENANT
    )

    assert path is None


@pytest.mark.asyncio
async def test_find_shortest_path_exception(mock_neo4j_session: AsyncMock) -> None:
    """find_shortest_path returns None on exception."""
    mock_neo4j_session.run = AsyncMock(side_effect=ValueError("DB error"))

    path = await repo.find_shortest_path(
        mock_neo4j_session, "a", "b", SAMPLE_TENANT
    )

    assert path is None


# ══════════════════════════════════════════════════════════════
# INFER RESPONDERS
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_infer_responders_for_incident(mock_neo4j_session: AsyncMock) -> None:
    """infer_responders_for_incident returns ranked responders with ETA."""
    res_node = make_node_record(
        ResourceNode.create(
            resource_id="res-001",
            name="Fire Station 1",
            res_type="FIRE_TRUCK",
            lat=40.7100,
            lng=-74.0080,
            tenant_id=SAMPLE_TENANT,
            available=True,
        )
    )

    async def _run_responders(query: str, **params) -> MagicMock:
        result = AsyncMock()
        rec = {
            "res": res_node[0],
            "distance_meters": 500.0,
            "resource_type": "FIRE_TRUCK",
        }

        async def _iter():
            yield rec

        result.__aiter__ = _iter
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run_responders)

    results = await repo.infer_responders_for_incident(
        mock_neo4j_session, "incident-001", SAMPLE_TENANT, incident_type="FIRE"
    )

    assert len(results) == 1
    assert results[0]["id"] == "res-001"
    assert results[0]["distance_meters"] == 500.0
    assert results[0]["eta_minutes"] >= 1


# ══════════════════════════════════════════════════════════════
# GET RELATIONSHIPS
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_relationships_outgoing(mock_neo4j_session: AsyncMock) -> None:
    """get_relationships returns outgoing relationships."""
    from tests.conftest import MockRelationship

    rel = MockRelationship(
        type="LOCATED_IN",
        source_id="drone-001",
        target_id="zone-001",
    )

    async def _run(query: str, **params) -> MagicMock:
        result = AsyncMock()

        async def _iter():
            yield {"r": rel, "target_id": "zone-001", "target_label": "Zone Alpha"}

        result.__aiter__ = _iter
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    results = await repo.get_relationships(
        mock_neo4j_session, "drone-001", SAMPLE_TENANT, direction="outgoing"
    )

    assert len(results) == 1
    assert results[0]["direction"] == "outgoing"
    assert results[0]["target_id"] == "zone-001"


# ══════════════════════════════════════════════════════════════
# FIND DRONES FOR REASSIGNMENT
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_find_drones_for_reassignment(mock_neo4j_session: AsyncMock) -> None:
    """find_drones_for_reassignment returns ranked drones."""
    drone_record = make_node_record(
        DroneNode.create(
            "drone-002",
            model="DJI M30T",
            status="ACTIVE",
            tenant_id=SAMPLE_TENANT,
            battery=80,
            latitude=40.7110,
            longitude=-74.0070,
            altitude_m=50,
        )
    )

    async def _run(query: str, **params) -> MagicMock:
        result = AsyncMock()

        async def _iter():
            yield {
                "d": drone_record[0],
                "distance_meters": 200.0,
                "battery": 80.0,
                "score": 78.0,
            }

        result.__aiter__ = _iter
        result.single = MagicMock(return_value=None)
        result.fetch = MagicMock(return_value=[])
        return result

    mock_neo4j_session.run = AsyncMock(side_effect=_run)

    results = await repo.find_drones_for_reassignment(
        mock_neo4j_session, "incident-001", SAMPLE_TENANT, min_battery=30
    )

    assert len(results) == 1
    assert results[0]["id"] == "drone-002"
    assert results[0]["distance_meters"] == 200.0
    assert results[0]["battery"] == 80.0
    assert results[0]["score"] == 78.0


# ══════════════════════════════════════════════════════════════
# HELPER: _node_to_dict edge cases
# ══════════════════════════════════════════════════════════════


@pytest.mark.asyncio
async def test_get_node_with_empty_properties(mock_neo4j_session: AsyncMock) -> None:
    """get_node handles nodes with no extra properties."""
    node_record = make_node_record(
        OntologyNode(
            id="empty-prop",
            type="UNKNOWN",
            label="",
            tenant_id=SAMPLE_TENANT,
            properties={},
        )
    )
    await set_session_single_result(mock_neo4j_session, node_record)

    result = await repo.get_node(mock_neo4j_session, "empty-prop", SAMPLE_TENANT)

    assert result is not None
    assert result["properties"] == {}
