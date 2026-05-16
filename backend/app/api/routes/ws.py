"""WebSocket handlers for real-time ontology updates and drone telemetry."""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.auth import decode_access_token
from app.core.database import neo4j_conn
from app.core.redis import redis_conn
from app.models.ontology import TelemetryEvent
from app.services import engine

logger = logging.getLogger(__name__)

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    """Manages WebSocket subscriber connections."""

    def __init__(self) -> None:
        self._subscribers: dict[str, list[WebSocket]] = {}  # tenant_id → [ws]
        self._agents: dict[str, WebSocket] = {}  # drone_id → ws

    async def subscribe(self, ws: WebSocket, tenant_id: str) -> None:
        await ws.accept()
        if tenant_id not in self._subscribers:
            self._subscribers[tenant_id] = []
        self._subscribers[tenant_id].append(ws)
        await ws.send_json({
            "type": "WELCOME",
            "tenant_id": tenant_id,
            "message": "Connected to Drone Ontology WebSocket",
        })

    def unsubscribe(self, ws: WebSocket, tenant_id: str) -> None:
        subs = self._subscribers.get(tenant_id, [])
        if ws in subs:
            subs.remove(ws)

    async def broadcast(self, tenant_id: str, message: dict) -> None:
        subs = self._subscribers.get(tenant_id, [])
        dead = []
        for ws in subs:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self._subscribers[tenant_id].remove(ws)

    def register_agent(self, drone_id: str, ws: WebSocket) -> None:
        self._agents[drone_id] = ws

    def unregister_agent(self, drone_id: str) -> None:
        self._agents.pop(drone_id, None)


manager = ConnectionManager()


@router.websocket("/ws")
async def websocket_subscribe(ws: WebSocket) -> None:
    """WebSocket endpoint for subscribers to receive ontology changes."""
    # Authenticate via query param
    token = ws.query_params.get("token", "")
    payload = decode_access_token(token)
    if not payload:
        await ws.close(code=4001, reason="Invalid token")
        return

    tenant_id = payload.get("tenant_id", "default")
    await manager.subscribe(ws, tenant_id)

    try:
        # Subscribe to Redis Pub/Sub for cross-replica broadcast
        redis_client = redis_conn.client
        pubsub = redis_client.pubsub()
        channel = f"ontology:changes:{tenant_id}"
        await pubsub.subscribe(channel)

        async def listen_redis() -> None:
            """Listen for Redis Pub/Sub messages and forward to WS."""
            async for msg in pubsub.listen():
                if msg["type"] == "message":
                    try:
                        data = json.loads(msg["data"])
                        await ws.send_json(data)
                    except Exception:
                        pass

        import asyncio
        redis_task = asyncio.create_task(listen_redis())

        # Keep connection alive with pings
        while True:
            data = await ws.receive_text()
            if data.strip().lower() == "ping":
                await ws.send_json({"type": "PONG"})

    except WebSocketDisconnect:
        manager.unsubscribe(ws, tenant_id)
    except Exception:
        manager.unsubscribe(ws, tenant_id)


@router.websocket("/ws/telemetry")
async def websocket_telemetry(ws: WebSocket) -> None:
    """WebSocket endpoint for drone agents to push telemetry."""
    await ws.accept()

    try:
        # Wait for registration
        reg_data = await ws.receive_json()
        drone_id = reg_data.get("drone_id", "unknown")
        tenant_id = reg_data.get("tenant_id", "default")
        manager.register_agent(drone_id, ws)

        await ws.send_json({
            "type": "AGENT_REGISTERED",
            "drone_id": drone_id,
            "tenant_id": tenant_id,
        })

        async with neo4j_conn.session() as session:
            while True:
                raw = await ws.receive_json()
                event = TelemetryEvent(**raw)
                if not event.tenant_id or event.tenant_id == "default":
                    event.tenant_id = tenant_id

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
                    await ws.send_json({"type": "ERROR", "message": f"Unknown type: {event.event_type}"})
                    continue

                # ACK back to drone
                await ws.send_json({
                    "type": "EVENT_ACK",
                    "event_type": event.event_type,
                    "changes": change.changes,
                })

                # Broadcast to subscribers
                await manager.broadcast(tenant_id, change.model_dump())

    except WebSocketDisconnect:
        manager.unregister_agent(drone_id)
    except Exception as exc:
        logger.error("WebSocket telemetry error: %s", exc)
        manager.unregister_agent(drone_id)
        try:
            await ws.send_json({"type": "ERROR", "message": str(exc)})
        except Exception:
            pass
