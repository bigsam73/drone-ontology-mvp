"""Neo4j repository — graph CRUD, queries, and inference."""

from __future__ import annotations

import logging
import math
from typing import Any

from neo4j import AsyncSession

from app.models.ontology import (
    OntologyNode,
    RelationshipData,
)

logger = logging.getLogger(__name__)

# ── Filter out internal keys when returning node properties ──
_INTERNAL_KEYS = {"id", "type", "label", "tenant_id", "created_at"}


def _node_to_dict(record: Any) -> dict[str, Any] | None:
    """Convert a Neo4j node record to a flat dict."""
    if record is None:
        return None
    n = record[0]
    props = dict(n)
    return {
        "id": props.pop("id", n.element_id),
        "type": props.pop("type", "UNKNOWN"),
        "label": props.pop("label", ""),
        "tenant_id": props.pop("tenant_id", "default"),
        "created_at": props.pop("created_at", ""),
        "properties": props,
    }


def _rel_to_dict(record: Any) -> dict[str, Any] | None:
    """Convert a Neo4j relationship record to a dict."""
    if record is None:
        return None
    r = record[0] if hasattr(record, "__getitem__") else record
    # If it's already a dict or has .items
    if isinstance(r, dict):
        props = dict(r)
        return {
            "source_id": props.pop("source_id", ""),
            "target_id": props.pop("target_id", ""),
            "type": props.pop("type", "RELATED_TO"),
            "created_at": props.pop("created_at", ""),
            "properties": {k: v for k, v in props.items() if k not in _INTERNAL_KEYS},
        }
    try:
        return {
            "source_id": r.start_node.get("id", r.start_node.element_id),
            "target_id": r.end_node.get("id", r.end_node.element_id),
            "type": r.type,
            "created_at": r.get("created_at", ""),
            "properties": dict(r),
        }
    except Exception:
        return {"type": str(r)}


# ══════════════════════════════════════════════════════════════
# CRUD OPERATIONS
# ══════════════════════════════════════════════════════════════


async def create_node(session: AsyncSession, node: OntologyNode) -> dict[str, Any]:
    """Create or update an ontology node."""
    p = node.to_cypher_params()
    result = await session.run(
        """
        MERGE (n:Object {id: $id, tenant_id: $tenant_id})
        SET n.type = $type,
            n.label = $label,
            n.properties = $properties,
            n.created_at = COALESCE(n.created_at, $created_at)
        RETURN n
        """,
        **p,
    )
    rec = await result.single()
    return _node_to_dict(rec) or {"id": node.id}


async def get_node(
    session: AsyncSession, node_id: str, tenant_id: str
) -> dict[str, Any] | None:
    """Get a single node by ID within a tenant."""
    result = await session.run(
        "MATCH (n:Object {id: $id, tenant_id: $tenant_id}) RETURN n",
        id=node_id,
        tenant_id=tenant_id,
    )
    rec = await result.single()
    return _node_to_dict(rec)


async def delete_node(
    session: AsyncSession, node_id: str, tenant_id: str
) -> bool:
    """Delete a node and all its relationships."""
    result = await session.run(
        """
        MATCH (n:Object {id: $id, tenant_id: $tenant_id})
        DETACH DELETE n
        RETURN count(n) AS deleted
        """,
        id=node_id,
        tenant_id=tenant_id,
    )
    rec = await result.single()
    return rec and rec[0] > 0


async def list_nodes(
    session: AsyncSession,
    tenant_id: str,
    node_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """List nodes, optionally filtered by type."""
    if node_type:
        result = await session.run(
            """
            MATCH (n:Object {tenant_id: $tenant_id, type: $type})
            RETURN n ORDER BY n.created_at DESC
            SKIP $offset LIMIT $limit
            """,
            tenant_id=tenant_id,
            type=node_type.upper(),
            limit=limit,
            offset=offset,
        )
    else:
        result = await session.run(
            """
            MATCH (n:Object {tenant_id: $tenant_id})
            RETURN n ORDER BY n.created_at DESC
            SKIP $offset LIMIT $limit
            """,
            tenant_id=tenant_id,
            limit=limit,
            offset=offset,
        )
    records = await result.fetch(limit)
    return [_node_to_dict(r) for r in records if r]


async def get_node_with_relations(
    session: AsyncSession, node_id: str, tenant_id: str
) -> dict[str, Any] | None:
    """Get a node with all its incoming and outgoing relationships."""
    node = await get_node(session, node_id, tenant_id)
    if not node:
        return None

    # Incoming
    in_result = await session.run(
        """
        MATCH (src:Object)-[r]->(tgt:Object {id: $id, tenant_id: $tenant_id})
        RETURN src.id AS src_id, src.label AS src_label, type(r) AS rel_type,
               properties(r) AS rel_props
        """,
        id=node_id,
        tenant_id=tenant_id,
    )
    incoming = [
        {
            "source": {"id": r["src_id"], "label": r["src_label"]},
            "type": r["rel_type"],
            "properties": dict(r["rel_props"]),
        }
        async for r in in_result
    ]

    # Outgoing
    out_result = await session.run(
        """
        MATCH (src:Object {id: $id, tenant_id: $tenant_id})-[r]->(tgt:Object)
        RETURN tgt.id AS tgt_id, tgt.label AS tgt_label, type(r) AS rel_type,
               properties(r) AS rel_props
        """,
        id=node_id,
        tenant_id=tenant_id,
    )
    outgoing = [
        {
            "target": {"id": r["tgt_id"], "label": r["tgt_label"]},
            "type": r["rel_type"],
            "properties": dict(r["rel_props"]),
        }
        async for r in out_result
    ]

    node["incoming_relationships"] = incoming
    node["outgoing_relationships"] = outgoing
    return node


async def get_ontology_summary(
    session: AsyncSession, tenant_id: str
) -> dict[str, Any]:
    """Get graph summary statistics for a tenant."""
    total_nodes = await session.run(
        "MATCH (n:Object {tenant_id: $tenant_id}) RETURN count(n) AS count",
        tenant_id=tenant_id,
    )
    total_rels = await session.run(
        "MATCH (n:Object {tenant_id: $tenant_id})-[r]-() RETURN count(DISTINCT r) AS count",
        tenant_id=tenant_id,
    )
    types_result = await session.run(
        """
        MATCH (n:Object {tenant_id: $tenant_id})
        RETURN n.type AS type, count(n) AS count
        ORDER BY count DESC
        """,
        tenant_id=tenant_id,
    )
    active_incidents = await session.run(
        """
        MATCH (n:Incident {tenant_id: $tenant_id, status: 'ACTIVE'})
        RETURN count(n) AS count
        """,
        tenant_id=tenant_id,
    )

    tn = await total_nodes.single()
    tr = await total_rels.single()
    ai = await active_incidents.single()

    objects_by_type = {r["type"]: r["count"] async for r in types_result}

    return {
        "total_objects": tn[0] if tn else 0,
        "total_relationships": tr[0] if tr else 0,
        "objects_by_type": objects_by_type,
        "active_incidents": ai[0] if ai else 0,
    }


# ══════════════════════════════════════════════════════════════
# RELATIONSHIPS
# ══════════════════════════════════════════════════════════════


async def create_relationship(
    session: AsyncSession, rel: RelationshipData, tenant_id: str
) -> dict[str, Any] | None:
    """Create a typed relationship between two nodes."""
    result = await session.run(
        """
        MATCH (a:Object {id: $source_id, tenant_id: $tenant_id})
        MATCH (b:Object {id: $target_id, tenant_id: $tenant_id})
        MERGE (a)-[r:$rel_type]->(b)
        SET r.created_at = COALESCE(r.created_at, $created_at),
            r += $properties
        RETURN r
        """,
        source_id=rel.source_id,
        target_id=rel.target_id,
        rel_type=rel.type,
        tenant_id=tenant_id,
        created_at=rel.created_at,
        properties=rel.properties,
    )
    rec = await result.single()
    return _rel_to_dict(rec)


async def get_relationships(
    session: AsyncSession,
    node_id: str,
    tenant_id: str,
    rel_type: str | None = None,
    direction: str = "outgoing",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Get relationships for a node."""
    type_filter = f"AND type(r) = '{rel_type}'" if rel_type else ""
    results = []

    if direction in ("outgoing", "both"):
        query = f"""
            MATCH (src:Object {{id: $id, tenant_id: $tenant_id}})-[r]->(tgt:Object)
            WHERE tgt.tenant_id = $tenant_id {type_filter}
            RETURN r, tgt.id AS target_id, tgt.label AS target_label
            LIMIT $limit
        """
        result = await session.run(
            query, id=node_id, tenant_id=tenant_id, limit=limit
        )
        async for rec in result:
            results.append(
                {
                    "direction": "outgoing",
                    "source_id": node_id,
                    "target_id": rec["target_id"],
                    "target_label": rec["target_label"],
                    "type": rec["r"].type,
                    "properties": dict(rec["r"]),
                }
            )

    if direction in ("incoming", "both"):
        query = f"""
            MATCH (src:Object)-[r]->(tgt:Object {{id: $id, tenant_id: $tenant_id}})
            WHERE src.tenant_id = $tenant_id {type_filter}
            RETURN r, src.id AS source_id, src.label AS source_label
            LIMIT $limit
        """
        result = await session.run(
            query, id=node_id, tenant_id=tenant_id, limit=limit
        )
        async for rec in result:
            results.append(
                {
                    "direction": "incoming",
                    "source_id": rec["source_id"],
                    "source_label": rec["source_label"],
                    "target_id": node_id,
                    "type": rec["r"].type,
                    "properties": dict(rec["r"]),
                }
            )

    return results


# ══════════════════════════════════════════════════════════════
# INFERENCE / REASONING QUERIES
# ══════════════════════════════════════════════════════════════


async def find_nearest(
    session: AsyncSession,
    ref_node_id: str,
    tenant_id: str,
    target_types: list[str] | None = None,
    max_results: int = 5,
) -> list[dict[str, Any]]:
    """Find geographically nearest nodes using Neo4j point distance."""
    # First get the reference node's location
    ref = await get_node(session, ref_node_id, tenant_id)
    if not ref:
        return []

    lat = ref.get("properties", {}).get("latitude")
    lng = ref.get("properties", {}).get("longitude")
    if lat is None or lng is None:
        return []

    type_conditions = ""
    params: dict[str, Any] = {
        "ref_id": ref_node_id,
        "tenant_id": tenant_id,
        "lat": float(lat),
        "lng": float(lng),
        "limit": max_results,
    }

    if target_types:
        type_conditions = "AND n.type IN $types"
        params["types"] = [t.upper() for t in target_types]

    query = f"""
        MATCH (n:Object {{tenant_id: $tenant_id}})
        WHERE n.id <> $ref_id
          AND n.properties.latitude IS NOT NULL
          AND n.properties.longitude IS NOT NULL
          {type_conditions}
        WITH n,
             point({{latitude: toFloat(n.properties.latitude),
                     longitude: toFloat(n.properties.longitude)}}) AS node_point,
             point({{latitude: $lat, longitude: $lng}}) AS ref_point
        RETURN n,
               point.distance(ref_point, node_point) AS distance_meters
        ORDER BY distance_meters
        LIMIT $limit
    """
    result = await session.run(query, **params)
    records = []
    async for rec in result:
        node_data = _node_to_dict([rec["n"]])
        if node_data:
            node_data["distance_meters"] = round(rec["distance_meters"], 1)
            records.append(node_data)
    return records


async def find_shortest_path(
    session: AsyncSession,
    from_id: str,
    to_id: str,
    tenant_id: str,
    max_depth: int = 5,
) -> dict[str, Any] | None:
    """Find shortest relationship path between two nodes."""
    try:
        result = await session.run(
            """
            MATCH (a:Object {id: $from_id, tenant_id: $tenant_id})
            MATCH (b:Object {id: $to_id, tenant_id: $tenant_id})
            MATCH p = shortestPath((a)-[*1..$max_depth]-(b))
            RETURN [n IN nodes(p) | {id: n.id, label: n.label, type: n.type}] AS nodes,
                   [r IN relationships(p) | type(r)] AS relationships,
                   length(p) AS length
            """,
            from_id=from_id,
            to_id=to_id,
            tenant_id=tenant_id,
            max_depth=max_depth,
        )
        rec = await result.single()
        if rec:
            return {
                "path": [
                    {"id": n["id"], "label": n["label"], "type": n["type"]}
                    for n in rec["nodes"]
                ],
                "relationships": list(rec["relationships"]),
                "length": rec["length"],
            }
    except Exception as exc:
        logger.warning("Path query failed: %s", exc)
    return None


async def infer_responders_for_incident(
    session: AsyncSession,
    incident_id: str,
    tenant_id: str,
    incident_type: str = "FIRE",
    max_results: int = 3,
) -> list[dict[str, Any]]:
    """Find response resources for an incident using Cypher."""
    result = await session.run(
        """
        MATCH (inc:Incident {id: $incident_id, tenant_id: $tenant_id})
        MATCH (res:Resource {tenant_id: $tenant_id})
        WHERE res.properties.available = true
          AND res.properties.latitude IS NOT NULL
        OPTIONAL MATCH (res)-[r:RESPONDS_TO]->(it:Object)
        WHERE it.properties.incident_type = $incident_type
           OR it.label CONTAINS $incident_type
        WITH inc, res, r,
             point({latitude: toFloat(res.properties.latitude),
                    longitude: toFloat(res.properties.longitude)}) AS res_point,
             point({latitude: toFloat(inc.properties.latitude),
                    longitude: toFloat(inc.properties.longitude)}) AS inc_point
        WHERE r IS NOT NULL
           OR res.properties.resource_type CONTAINS $incident_type
        RETURN res,
               point.distance(inc_point, res_point) AS distance_meters,
               res.properties.resource_type AS resource_type
        ORDER BY distance_meters
        LIMIT $limit
        """,
        incident_id=incident_id,
        tenant_id=tenant_id,
        incident_type=incident_type,
        limit=max_results,
    )

    results = []
    async for rec in result:
        node_data = _node_to_dict([rec["res"]])
        if node_data:
            dist = rec["distance_meters"]
            # ETA: 60 km/h average speed
            eta_min = max(1, round((dist / 1000) / 60 * 60))
            node_data["distance_meters"] = round(dist, 1)
            node_data["eta_minutes"] = eta_min
            results.append(node_data)
    return results


async def find_drones_for_reassignment(
    session: AsyncSession,
    incident_id: str,
    tenant_id: str,
    min_battery: int = 30,
    max_results: int = 5,
) -> list[dict[str, Any]]:
    """Find best drones to reassign to an incident."""
    result = await session.run(
        """
        MATCH (inc:Incident {id: $incident_id, tenant_id: $tenant_id})
        MATCH (d:Drone {tenant_id: $tenant_id})
        WHERE d.properties.battery >= $min_battery
          AND d.properties.latitude IS NOT NULL
        WITH d, inc,
             point({latitude: toFloat(d.properties.latitude),
                    longitude: toFloat(d.properties.longitude)}) AS d_point,
             point({latitude: toFloat(inc.properties.latitude),
                    longitude: toFloat(inc.properties.longitude)}) AS inc_point
        WITH d, inc,
             point.distance(inc_point, d_point) AS distance_meters,
             toFloat(d.properties.battery) AS battery
        RETURN d, distance_meters, battery,
               (battery - distance_meters / 100) AS score
        ORDER BY score DESC
        LIMIT $limit
        """,
        incident_id=incident_id,
        tenant_id=tenant_id,
        min_battery=min_battery,
        limit=max_results,
    )

    results = []
    async for rec in result:
        node_data = _node_to_dict([rec["d"]])
        if node_data:
            node_data["distance_meters"] = round(rec["distance_meters"], 1)
            node_data["battery"] = rec["battery"]
            node_data["score"] = round(rec["score"], 1)
            results.append(node_data)
    return results
