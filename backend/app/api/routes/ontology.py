"""Ontology REST API routes."""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query

from app.api.deps import CurrentUser, Neo4jSession
from app.models.ontology import TelemetryEvent
from app.services import repository as repo
from app.services import engine
from app.core.redis import redis_conn

router = APIRouter(prefix="/ontology", tags=["ontology"])


@router.get("/summary")
async def get_summary(
    session: Neo4jSession,
    user: CurrentUser,
) -> dict[str, Any]:
    """Get ontology node/edge counts."""
    return await repo.get_ontology_summary(session, user["tenant_id"])


@router.get("/nodes")
async def list_nodes(
    session: Neo4jSession,
    user: CurrentUser,
    type: Optional[str] = Query(None, description="Filter by node type (e.g. DRONE)"),
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List ontology nodes, optionally filtered by type."""
    nodes = await repo.list_nodes(session, user["tenant_id"], type, limit, offset)
    return {"nodes": nodes, "total": len(nodes)}


@router.get("/nodes/{node_id}")
async def get_node(
    node_id: str,
    session: Neo4jSession,
    user: CurrentUser,
) -> dict[str, Any]:
    """Get a single node with all its relationships."""
    result = await repo.get_node_with_relations(session, node_id, user["tenant_id"])
    if not result:
        raise HTTPException(status_code=404, detail=f"Node {node_id} not found")
    return result


@router.delete("/nodes/{node_id}", status_code=204)
async def delete_node(
    node_id: str,
    session: Neo4jSession,
    user: CurrentUser,
) -> None:
    """Delete a node and all its relationships."""
    deleted = await repo.delete_node(session, node_id, user["tenant_id"])
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Node {node_id} not found")


@router.get("/query/nearest")
async def query_nearest(
    session: Neo4jSession,
    user: CurrentUser,
    node_id: str = Query(...),
    types: Optional[str] = Query(None, description="Comma-separated target types"),
    max_results: int = Query(5, ge=1, le=50),
) -> dict[str, Any]:
    """Find geographically nearest nodes to a reference node."""
    target_types = types.split(",") if types else None
    results = await repo.find_nearest(
        session, node_id, user["tenant_id"], target_types, max_results
    )
    return {"reference_node_id": node_id, "results": results}


@router.get("/query/path")
async def query_path(
    session: Neo4jSession,
    user: CurrentUser,
    from_id: str = Query(...),
    to_id: str = Query(...),
) -> dict[str, Any]:
    """Find shortest relationship path between two nodes."""
    path = await repo.find_shortest_path(session, from_id, to_id, user["tenant_id"])
    if not path:
        return {"path": None, "message": "No path found"}
    return path


@router.get("/query/responders")
async def query_responders(
    session: Neo4jSession,
    user: CurrentUser,
    incident_id: str = Query(...),
    incident_type: str = Query("FIRE"),
    max_results: int = Query(3, ge=1, le=20),
) -> dict[str, Any]:
    """Find response resources for an incident."""
    results = await repo.infer_responders_for_incident(
        session, incident_id, user["tenant_id"], incident_type, max_results
    )
    return {"incident_id": incident_id, "responders": results}


@router.get("/query/drone-reassignment")
async def query_drone_reassignment(
    session: Neo4jSession,
    user: CurrentUser,
    incident_id: str = Query(...),
    min_battery: int = Query(30, ge=0, le=100),
    max_results: int = Query(5, ge=1, le=20),
) -> dict[str, Any]:
    """Find best drones for reassignment to an incident."""
    results = await repo.find_drones_for_reassignment(
        session, incident_id, user["tenant_id"], min_battery, max_results
    )
    return {"incident_id": incident_id, "candidates": results}


@router.get("/events")
async def get_events(
    limit: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    """Get recent event log."""
    return {"events": engine.get_recent_events(limit)}


@router.get("/incidents/active")
async def get_active_incidents(
    session: Neo4jSession,
    user: CurrentUser,
) -> dict[str, Any]:
    """Get all active incidents."""
    nodes = await repo.list_nodes(session, user["tenant_id"], "INCIDENT")
    active = [n for n in nodes if n.get("properties", {}).get("status") == "ACTIVE"]
    return {"active_incidents": active}


# ══════════════════════════════════════════════════════════════
# EVENT INGESTION
# ══════════════════════════════════════════════════════════════


@router.post("/events", status_code=201)
async def inject_event(
    event: TelemetryEvent,
    session: Neo4jSession,
    user: CurrentUser,
) -> dict[str, Any]:
    """
    Inject a single event (telemetry, detection, incident).
    Processes through the ontology engine and returns changes.
    """
    if not event.tenant_id or event.tenant_id == "default":
        event.tenant_id = user["tenant_id"]

    try:
        redis_client = redis_conn.client
    except RuntimeError:
        redis_client = None

    if event.event_type == "TELEMETRY":
        change = await engine.process_telemetry(session, event, redis_client)
    elif event.event_type == "INCIDENT":
        change = await engine.process_incident(session, event, redis_client)
    elif event.event_type == "DETECTION":
        change = await engine.process_detection(session, event, redis_client)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown event type: {event.event_type}")

    return change.model_dump()


@router.post("/simulate", status_code=201)
async def simulate_batch(
    events: list[TelemetryEvent],
    session: Neo4jSession,
    user: CurrentUser,
) -> dict[str, Any]:
    """Inject a batch of events."""
    try:
        redis_client = redis_conn.client
    except RuntimeError:
        redis_client = None

    all_changes = []
    for event in events:
        if not event.tenant_id or event.tenant_id == "default":
            event.tenant_id = user["tenant_id"]
        if event.event_type == "TELEMETRY":
            change = await engine.process_telemetry(session, event, redis_client)
        elif event.event_type == "INCIDENT":
            change = await engine.process_incident(session, event, redis_client)
        elif event.event_type == "DETECTION":
            change = await engine.process_detection(session, event, redis_client)
        else:
            continue
        all_changes.append(change.model_dump())

    return {"processed": len(all_changes), "changes": all_changes}
