"""Pydantic models matching the Drone Ontology API event schema."""

from __future__ import annotations

import enum
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EventType(str, enum.Enum):
    """Known event types for drone telemetry and operations."""

    TELEMETRY = "TELEMETRY"
    DETECTION = "DETECTION"
    INCIDENT = "INCIDENT"
    STATUS = "STATUS"
    COMMAND = "COMMAND"


# ── Registration ──────────────────────────────────────────────────────


class RegistrationMessage(BaseModel):
    """Sent by a drone on initial WebSocket connect."""

    drone_id: str = Field(..., description="Unique drone identifier")
    tenant_id: str = Field(..., description="Tenant / organisation identifier")


class AgentRegistered(BaseModel):
    """Server response after successful registration."""

    type: str = "AGENT_REGISTERED"
    drone_id: str
    tenant_id: str


# ── Events ────────────────────────────────────────────────────────────


class EventMessage(BaseModel):
    """An event sent from the drone to the server."""

    event_type: EventType
    drone_id: str
    timestamp: Optional[str] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


class EventAck(BaseModel):
    """Server acknowledgement of a received event."""

    type: str = "EVENT_ACK"
    event_type: str
    changes: List[Dict[str, Any]] = Field(default_factory=list)


# ── Payload schemas (informative — the server may accept arbitrary keys) ─


class TelemetryPayload(BaseModel):
    """Typical fields in a TELEMETRY payload."""

    lat: float
    lon: float
    alt_m: float
    heading_deg: float
    speed_mps: float
    battery_pct: float
    altitude_agl_m: Optional[float] = None
    hdop: Optional[float] = None
    satellites: Optional[int] = None


class DetectionPayload(BaseModel):
    """Fields for a DETECTION event (e.g. fire / object)."""

    detection_type: str = Field(..., description="e.g. fire, smoke, person, vehicle")
    confidence: float = Field(..., ge=0.0, le=1.0)
    lat: float
    lon: float
    alt_m: Optional[float] = None
    radius_m: Optional[float] = None
    description: Optional[str] = None


class IncidentPayload(BaseModel):
    """Fields for an INCIDENT event."""

    incident_type: str = Field(..., description="e.g. wildfire, flood, crash")
    severity: str = Field(default="info", description="info | warning | critical")
    lat: float
    lon: float
    description: str
    reported_by: Optional[str] = None
    area_m2: Optional[float] = None
    status: Optional[str] = None
