"""Drone Connector SDK — WebSocket client for the Drone Ontology SaaS MVP."""

from .client import DroneClient
from .models import (
    RegistrationMessage,
    EventMessage,
    TelemetryPayload,
    DetectionPayload,
    IncidentPayload,
    AgentRegistered,
    EventAck,
    EventType,
)
from .events import (
    telemetry_event,
    detection_event,
    incident_event,
    status_event,
    command_event,
    make_timestamp,
)

__all__ = [
    "DroneClient",
    "RegistrationMessage",
    "EventMessage",
    "TelemetryPayload",
    "DetectionPayload",
    "IncidentPayload",
    "AgentRegistered",
    "EventAck",
    "EventType",
    "telemetry_event",
    "detection_event",
    "incident_event",
    "status_event",
    "command_event",
    "make_timestamp",
]

__version__ = "0.1.0"
