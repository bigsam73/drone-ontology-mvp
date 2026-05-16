"""Async WebSocket drone client — connects, registers, sends events, handles reconnection."""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, List, Optional

import websockets
from websockets.exceptions import ConnectionClosed, WebSocketException

from .models import AgentRegistered, EventAck, EventMessage, RegistrationMessage

logger = logging.getLogger(__name__)

# Type alias for a user-defined callback invoked on every received message
OnMessageCb = Callable[[Dict[str, Any]], Awaitable[None]]


@dataclass
class DroneClient:
    """Async WebSocket client that connects to the Drone Ontology telemetry hub.

    Usage::

        client = DroneClient(
            uri="ws://localhost:8000/ws/telemetry",
            drone_id="drone-001",
            tenant_id="tenant-default",
        )
        await client.connect()
        await client.send_telemetry(lat=..., lon=..., ...)
        await client.close()

    Reconnection is automatic when *auto_reconnect* is True (default). The
    client will attempt up to *max_retries* with exponential backoff.
    """

    uri: str = "ws://localhost:8000/ws/telemetry"
    drone_id: str = "drone-001"
    tenant_id: str = "tenant-default"

    # Connection behaviour
    auto_reconnect: bool = True
    max_retries: int = 5
    reconnect_delay_s: float = 1.0
    reconnect_backoff: float = 2.0

    # Timeouts (seconds)
    connect_timeout_s: float = 10.0
    send_timeout_s: float = 5.0
    close_timeout_s: float = 5.0

    # Internal state — not to be set by caller
    _ws: Optional[websockets.WebSocketClientProtocol] = field(default=None, repr=False)
    _listener_task: Optional[asyncio.Task] = field(default=None, repr=False)
    _connected: bool = field(default=False, repr=False)
    _retry_count: int = field(default=0, repr=False)

    # User callbacks
    on_register: Optional[OnMessageCb] = None
    on_ack: Optional[OnMessageCb] = None
    on_message: Optional[OnMessageCb] = None
    on_disconnect: Optional[Callable[[], Awaitable[None]]] = None

    # ── Public API ────────────────────────────────────────────────────

    async def connect(self) -> None:
        """Open WebSocket, register, and start the background listener."""
        self._retry_count = 0
        await self._connect_and_register()

    async def close(self) -> None:
        """Gracefully close the WebSocket and cancel the listener."""
        self.auto_reconnect = False  # prevent reconnection loops
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        if self._ws and not self._ws.close_code:
            try:
                await asyncio.wait_for(
                    self._ws.close(), timeout=self.close_timeout_s
                )
            except Exception:
                pass
        self._ws = None
        self._listener_task = None
        self._connected = False

    # ── Convenience send helpers ──────────────────────────────────────

    async def send_telemetry(
        self,
        lat: float,
        lon: float,
        alt_m: float,
        heading_deg: float = 0.0,
        speed_mps: float = 0.0,
        battery_pct: float = 100.0,
        **extra: Any,
    ) -> Optional[Dict[str, Any]]:
        """Build and send a TELEMETRY event. Returns the ACK dict or None."""
        from .events import telemetry_event

        evt = telemetry_event(
            drone_id=self.drone_id,
            lat=lat,
            lon=lon,
            alt_m=alt_m,
            heading_deg=heading_deg,
            speed_mps=speed_mps,
            battery_pct=battery_pct,
            **extra,
        )
        return await self.send_event(evt)

    async def send_detection(
        self,
        detection_type: str,
        confidence: float,
        lat: float,
        lon: float,
        **extra: Any,
    ) -> Optional[Dict[str, Any]]:
        """Build and send a DETECTION event."""
        from .events import detection_event

        evt = detection_event(
            drone_id=self.drone_id,
            detection_type=detection_type,
            confidence=confidence,
            lat=lat,
            lon=lon,
            **extra,
        )
        return await self.send_event(evt)

    async def send_incident(
        self,
        incident_type: str,
        severity: str = "info",
        lat: float = 0.0,
        lon: float = 0.0,
        description: str = "",
        **extra: Any,
    ) -> Optional[Dict[str, Any]]:
        """Build and send an INCIDENT event."""
        from .events import incident_event

        evt = incident_event(
            drone_id=self.drone_id,
            incident_type=incident_type,
            severity=severity,
            lat=lat,
            lon=lon,
            description=description,
            **extra,
        )
        return await self.send_event(evt)

    async def send_event(
        self, event: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """Send a raw event dict and return the ACK dict (or None on failure).

        The event dict must contain at minimum ``event_type``, ``drone_id``,
        and ``payload``.
        """
        if not self._connected or not self._ws:
            logger.warning("Client not connected — cannot send event")
            return None
        try:
            raw = json.dumps(event, ensure_ascii=False)
            await asyncio.wait_for(
                self._ws.send(raw), timeout=self.send_timeout_s
            )
            logger.debug("Sent: %s", raw[:200])
        except (OSError, WebSocketException, asyncio.TimeoutError) as exc:
            logger.error("Send failed: %s", exc)
            self._connected = False
            return None
        return event  # caller can await the ACK via on_ack

    @property
    def is_connected(self) -> bool:
        return self._connected

    # ── Internal helpers ──────────────────────────────────────────────

    async def _connect_and_register(self) -> None:
        """Connect and run registration handshake."""
        attempt = 0
        while True:
            attempt += 1
            try:
                logger.info(
                    "Connecting to %s (attempt %d / %d)",
                    self.uri,
                    attempt,
                    self.max_retries,
                )
                self._ws = await asyncio.wait_for(
                    websockets.connect(self.uri, ping_interval=20),
                    timeout=self.connect_timeout_s,
                )
                self._connected = True
                self._retry_count = 0

                # Register
                reg = RegistrationMessage(
                    drone_id=self.drone_id, tenant_id=self.tenant_id
                )
                await self._ws.send(reg.model_dump_json())
                logger.info("Registration sent for %s", self.drone_id)

                # Wait for AGENT_REGISTERED
                raw = await self._ws.recv()
                msg: Dict[str, Any] = json.loads(raw)
                if msg.get("type") == "AGENT_REGISTERED":
                    logger.info(
                        "Registered as %s on tenant %s",
                        msg["drone_id"],
                        msg["tenant_id"],
                    )
                    if self.on_register:
                        await self.on_register(msg)
                else:
                    logger.warning(
                        "Unexpected initial message: %s", raw[:200]
                    )

                # Start background listener
                self._listener_task = asyncio.create_task(
                    self._listener_loop()
                )
                return  # success

            except (OSError, WebSocketException, asyncio.TimeoutError) as exc:
                logger.error("Connection failed: %s", exc)
                if self._ws:
                    try:
                        await self._ws.close()
                    except Exception:
                        pass
                self._ws = None
                self._connected = False

                if not self.auto_reconnect or attempt >= self.max_retries:
                    raise ConnectionError(
                        f"Could not connect after {attempt} attempt(s)"
                    ) from exc

                delay = self.reconnect_delay_s * (
                    self.reconnect_backoff ** (attempt - 1)
                )
                logger.info("Reconnecting in %.1f s ...", delay)
                await asyncio.sleep(delay)

    async def _listener_loop(self) -> None:
        """Continuously read messages from the WebSocket."""
        try:
            async for raw in self._ws:
                try:
                    msg: Dict[str, Any] = json.loads(raw)
                except json.JSONDecodeError:
                    logger.warning("Ignoring non-JSON message: %s", raw[:100])
                    continue

                msg_type = msg.get("type", "")

                if msg_type == "EVENT_ACK":
                    logger.debug(
                        "ACK for %s: %s",
                        msg.get("event_type", "?"),
                        msg.get("changes", []),
                    )
                    if self.on_ack:
                        await self.on_ack(msg)
                elif msg_type == "AGENT_REGISTERED":
                    if self.on_register:
                        await self.on_register(msg)
                else:
                    if self.on_message:
                        await self.on_message(msg)

        except asyncio.CancelledError:
            pass
        except websockets.ConnectionClosed:
            logger.info("WebSocket connection closed")
        except Exception as exc:
            logger.error("Listener error: %s", exc)
        finally:
            self._connected = False
            if self.on_disconnect:
                await self.on_disconnect()
            # Attempt reconnection if configured
            if self.auto_reconnect and self._retry_count < self.max_retries:
                self._retry_count += 1
                delay = self.reconnect_delay_s * (
                    self.reconnect_backoff ** (self._retry_count - 1)
                )
                logger.info("Reconnecting in %.1f s ...", delay)
                await asyncio.sleep(delay)
                await self._connect_and_register()
