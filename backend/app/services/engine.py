"""Ontology Engine — event processing, inference, and broadcast."""

from __future__ import annotations

import json
import logging
import math
import time
from datetime import datetime, timezone
from typing import Any

from neo4j import AsyncSession
from redis import asyncio as aioredis

from app.core.config import settings
from app.models.ontology import (
    OntologyNode,
    RelationshipData,
    TelemetryEvent,
    OntologyChange,
    DroneNode,
    IncidentNode,
)
from app.services import repository as repo

logger = logging.getLogger(__name__)

# ── Event log (in-memory for MVP, replace with DB in Phase 2) ──
_event_log: list[dict[str, Any]] = []
MAX_EVENT_LOG = 500


def _log_event(event_type: str, source: str, payload: dict) -> None:
    _event_log.append(
        {
            "event_type": event_type,
            "source": source,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": {k: v for k, v in payload.items() if not isinstance(v, (bytes, bytearray))},
        }
    )
    if len(_event_log) > MAX_EVENT_LOG:
        _event_log[:] = _event_log[-MAX_EVENT_LOG:]


def get_recent_events(limit: int = 50) -> list[dict[str, Any]]:
    return _event_log[-limit:]


async def broadcast_change(
    redis_client: aioredis.Redis | None,
    tenant_id: str,
    change: OntologyChange,
) -> None:
    """Broadcast ontology change to WebSocket subscribers via Redis Pub/Sub."""
    if redis_client is None:
        return
    channel = f"ontology:changes:{tenant_id}"
    await redis_client.publish(channel, change.model_dump_json())


# ══════════════════════════════════════════════════════════════
# EVENT HANDLERS
# ══════════════════════════════════════════════════════════════


async def process_telemetry(
    session: AsyncSession,
    event: TelemetryEvent,
    redis_client: aioredis.Redis | None = None,
) -> OntologyChange:
    """Process a TELEMETRY event: update drone position/battery."""
    change = OntologyChange(
        type=event.event_type,
        drone_id=event.drone_id,
        timestamp=event.timestamp,
    )
    p = event.payload

    # Get or create drone node
    node = await repo.get_node(session, event.drone_id, event.tenant_id)
    if node is None:
        drone = DroneNode.create(
            event.drone_id,
            model=p.get("model", "UNKNOWN"),
            status=p.get("status", "TELEMETRY_ONLY"),
            tenant_id=event.tenant_id,
            latitude=p.get("latitude", 0),
            longitude=p.get("longitude", 0),
            battery=p.get("battery_pct", 100),
            last_telemetry=event.timestamp,
        )
        await repo.create_node(session, drone)
        change.changes.append({"action": "NODE_CREATED", "id": event.drone_id, "type": "DRONE"})
    else:
        props = node["properties"]
        old_lat = props.get("latitude")
        old_lng = props.get("longitude")

        props["latitude"] = p.get("latitude", props.get("latitude", 0))
        props["longitude"] = p.get("longitude", props.get("longitude", 0))
        props["battery"] = p.get("battery_pct", props.get("battery", 100))
        props["altitude_m"] = p.get("altitude_m", props.get("altitude_m", 0))
        props["speed_mps"] = p.get("speed_mps", props.get("speed_mps", 0))
        props["heading"] = p.get("heading", props.get("heading", 0))
        props["last_telemetry"] = event.timestamp

        update = OntologyNode(
            id=event.drone_id,
            type="DRONE",
            label=node["label"],
            tenant_id=event.tenant_id,
            properties=props,
            created_at=node["created_at"],
        )
        await repo.create_node(session, update)

        # Detect significant movement
        if old_lat is not None and old_lng is not None:
            dist = math.sqrt(
                (old_lat - props["latitude"]) ** 2 + (old_lng - props["longitude"]) ** 2
            ) * 111_000
            if dist > 50:
                change.changes.append(
                    {
                        "action": "DRONE_MOVED",
                        "id": event.drone_id,
                        "distance_m": round(dist, 1),
                    }
                )

        # Battery warning
        battery = props.get("battery", 100)
        if battery < 20:
            change.changes.append(
                {"action": "BATTERY_LOW", "id": event.drone_id, "battery_pct": battery}
            )

        change.changes.append({"action": "TELEMETRY_UPDATED", "id": event.drone_id})

    # Maintain LOCATED_IN with nearest zone
    lat = p.get("latitude")
    lng = p.get("longitude")
    if lat is not None and lng is not None:
        nearest = await _find_nearest_zone(session, lat, lng, event.tenant_id)
        if nearest:
            rel = RelationshipData(
                source_id=event.drone_id,
                target_id=nearest["id"],
                type="LOCATED_IN",
            )
            await repo.create_relationship(session, rel, event.tenant_id)

    _log_event("TELEMETRY", event.drone_id, p)
    return change


async def process_incident(
    session: AsyncSession,
    event: TelemetryEvent,
    redis_client: aioredis.Redis | None = None,
) -> OntologyChange:
    """Process an INCIDENT event: create incident, run inference."""
    change = OntologyChange(
        type=event.event_type,
        drone_id=event.drone_id,
        timestamp=event.timestamp,
    )
    p = event.payload
    inc_type = p.get("incident_type", "UNKNOWN")
    severity = p.get("severity", "MEDIUM")
    inc_lat = p.get("latitude", 0)
    inc_lng = p.get("longitude", 0)

    incident_id = f"inc_{inc_type.lower()}_{int(time.time())}"

    incident = IncidentNode.create(
        incident_id,
        inc_type,
        severity,
        float(inc_lat),
        float(inc_lng),
        tenant_id=event.tenant_id,
        description=p.get("description", ""),
        reported_by=event.drone_id,
    )
    await repo.create_node(session, incident)
    change.changes.append(
        {
            "action": "INCIDENT_CREATED",
            "id": incident_id,
            "type": inc_type,
            "severity": severity,
        }
    )

    # Link drone → incident
    rel = RelationshipData(
        source_id=event.drone_id,
        target_id=incident_id,
        type="REPORTED_BY",
        properties={"timestamp": event.timestamp},
    )
    await repo.create_relationship(session, rel, event.tenant_id)

    # Link incident → nearest zone
    if inc_lat and inc_lng:
        nearest = await _find_nearest_zone(session, float(inc_lat), float(inc_lng), event.tenant_id)
        if nearest:
            rel2 = RelationshipData(
                source_id=incident_id,
                target_id=nearest["id"],
                type="LOCATED_IN",
            )
            await repo.create_relationship(session, rel2, event.tenant_id)
            change.changes.append({"action": "INCIDENT_IN_ZONE", "zone": nearest["id"]})

    # Infer responders
    responders = await repo.infer_responders_for_incident(
        session, incident_id, event.tenant_id, inc_type
    )
    for res in responders:
        assign_rel = RelationshipData(
            source_id=res["id"],
            target_id=incident_id,
            type="ASSIGNED_TO",
            properties={
                "distance_meters": res.get("distance_meters", 0),
                "eta_minutes": res.get("eta_minutes", 0),
            },
        )
        await repo.create_relationship(session, assign_rel, event.tenant_id)
        change.changes.append(
            {
                "action": "RESPONDER_ASSIGNED",
                "resource_id": res["id"],
                "eta_minutes": res.get("eta_minutes", 0),
                "distance_meters": res.get("distance_meters", 0),
            }
        )

    _log_event("INCIDENT", event.drone_id, p)

    # Broadcast
    if redis_client:
        await broadcast_change(redis_client, event.tenant_id, change)

    return change


async def process_detection(
    session: AsyncSession,
    event: TelemetryEvent,
    redis_client: aioredis.Redis | None = None,
) -> OntologyChange:
    """Process a DETECTION event: create CV-detected objects."""
    change = OntologyChange(
        type=event.event_type,
        drone_id=event.drone_id,
        timestamp=event.timestamp,
    )
    p = event.payload
    objects = p.get("objects", [])
    scan_lat = p.get("latitude")
    scan_lng = p.get("longitude")
    altitude = p.get("altitude_m", 80)

    for obj in objects:
        label = obj.get("label", "unknown")
        confidence = obj.get("confidence", 0.5)
        bbox = obj.get("bbox", [0, 0, 10, 10])
        obj_id = f"det_{event.drone_id}_{label}_{int(time.time() * 1000)}"

        # Estimate position from bbox
        est_lat, est_lng = 0.0, 0.0
        if scan_lat and scan_lng:
            est_lat, est_lng = _estimate_geo_position(
                float(scan_lat), float(scan_lng), bbox, alt_m=float(altitude)
            )

        obj_type = _label_to_type(label)
        node = OntologyNode(
            id=obj_id,
            type=obj_type,
            label=label.title(),
            tenant_id=event.tenant_id,
            properties={
                "source": "detection",
                "drone_id": event.drone_id,
                "confidence": confidence,
                "bbox": bbox,
                "latitude": est_lat,
                "longitude": est_lng,
                "detected_at": event.timestamp,
                "label": label,
            },
        )
        await repo.create_node(session, node)
        change.changes.append(
            {
                "action": "OBJECT_DETECTED",
                "id": obj_id,
                "label": label,
                "confidence": confidence,
            }
        )

        # Link drone → detected object
        det_rel = RelationshipData(
            source_id=event.drone_id,
            target_id=obj_id,
            type="DETECTED",
            properties={"confidence": confidence, "timestamp": event.timestamp},
        )
        await repo.create_relationship(session, det_rel, event.tenant_id)

        # Link object → nearest zone
        if est_lat and est_lng:
            nearest = await _find_nearest_zone(session, est_lat, est_lng, event.tenant_id)
            if nearest:
                zone_rel = RelationshipData(
                    source_id=obj_id,
                    target_id=nearest["id"],
                    type="LOCATED_IN",
                )
                await repo.create_relationship(session, zone_rel, event.tenant_id)

    _log_event("DETECTION", event.drone_id, p)
    return change


# ══════════════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════════════


def _label_to_type(label: str) -> str:
    mapping = {
        "person": "PERSON",
        "car": "VEHICLE",
        "truck": "VEHICLE",
        "fire_truck": "VEHICLE",
        "fire": "INCIDENT",
        "construction_material": "ASSET",
        "crane": "ASSET",
        "hose": "EQUIPMENT",
        "drone": "DRONE",
        "smoke": "INCIDENT",
    }
    return mapping.get(label.lower(), "UNKNOWN")


def _estimate_geo_position(
    scan_lat: float,
    scan_lng: float,
    bbox: list[float],
    img_w: int = 640,
    img_h: int = 480,
    alt_m: float = 80,
) -> tuple[float, float]:
    """Estimate real-world position from bbox center + image coordinates."""
    cx_img = (bbox[0] + bbox[2]) / 2
    cy_img = (bbox[1] + bbox[3]) / 2
    icx, icy = img_w / 2, img_h / 2
    dx_pct = (cx_img - icx) / img_w
    dy_pct = (icy - cy_img) / img_h
    meters_per_px_w = (alt_m * 1.25) / img_w
    meters_per_px_h = (alt_m * 0.94) / img_h
    lat_off = (dy_pct * img_h * meters_per_px_h) / 111_320
    lng_off = (dx_pct * img_w * meters_per_px_w) / (111_320 * math.cos(math.radians(scan_lat)))
    return (scan_lat + lat_off, scan_lng + lng_off)


async def _find_nearest_zone(
    session: AsyncSession, lat: float, lng: float, tenant_id: str
) -> dict[str, Any] | None:
    """Find nearest ZONE node to a coordinate."""
    result = await session.run(
        """
        MATCH (z:Object {tenant_id: $tenant_id, type: 'ZONE'})
        WHERE z.properties.latitude IS NOT NULL
        WITH z,
             point({latitude: toFloat(z.properties.latitude),
                    longitude: toFloat(z.properties.longitude)}) AS zone_point,
             point({latitude: $lat, longitude: $lng}) AS ref_point
        RETURN z, point.distance(ref_point, zone_point) AS dist
        ORDER BY dist
        LIMIT 1
        """,
        tenant_id=tenant_id,
        lat=float(lat),
        lng=float(lng),
    )
    rec = await result.single()
    if rec:
        return {"id": rec["z"].get("id", ""), "distance": rec["dist"]}
    return None
