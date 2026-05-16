"""Helper functions to create drone event payloads."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional


def make_timestamp() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def telemetry_event(
    drone_id: str,
    lat: float,
    lon: float,
    alt_m: float,
    heading_deg: float,
    speed_mps: float,
    battery_pct: float,
    altitude_agl_m: Optional[float] = None,
    hdop: Optional[float] = None,
    satellites: Optional[int] = None,
    timestamp: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build a TELEMETRY event dict ready for JSON serialisation."""
    payload: Dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "alt_m": alt_m,
        "heading_deg": heading_deg,
        "speed_mps": speed_mps,
        "battery_pct": battery_pct,
    }
    if altitude_agl_m is not None:
        payload["altitude_agl_m"] = altitude_agl_m
    if hdop is not None:
        payload["hdop"] = hdop
    if satellites is not None:
        payload["satellites"] = satellites
    payload.update(extra)

    return {
        "event_type": "TELEMETRY",
        "drone_id": drone_id,
        "timestamp": timestamp or make_timestamp(),
        "payload": payload,
    }


def detection_event(
    drone_id: str,
    detection_type: str,
    confidence: float,
    lat: float,
    lon: float,
    alt_m: Optional[float] = None,
    radius_m: Optional[float] = None,
    description: Optional[str] = None,
    timestamp: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build a DETECTION event dict."""
    payload: Dict[str, Any] = {
        "detection_type": detection_type,
        "confidence": confidence,
        "lat": lat,
        "lon": lon,
    }
    if alt_m is not None:
        payload["alt_m"] = alt_m
    if radius_m is not None:
        payload["radius_m"] = radius_m
    if description is not None:
        payload["description"] = description
    payload.update(extra)

    return {
        "event_type": "DETECTION",
        "drone_id": drone_id,
        "timestamp": timestamp or make_timestamp(),
        "payload": payload,
    }


def incident_event(
    drone_id: str,
    incident_type: str,
    severity: str = "info",
    lat: float = 0.0,
    lon: float = 0.0,
    description: str = "",
    reported_by: Optional[str] = None,
    area_m2: Optional[float] = None,
    status: Optional[str] = None,
    timestamp: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build an INCIDENT event dict."""
    payload: Dict[str, Any] = {
        "incident_type": incident_type,
        "severity": severity,
        "lat": lat,
        "lon": lon,
        "description": description,
    }
    if reported_by is not None:
        payload["reported_by"] = reported_by
    if area_m2 is not None:
        payload["area_m2"] = area_m2
    if status is not None:
        payload["status"] = status
    payload.update(extra)

    return {
        "event_type": "INCIDENT",
        "drone_id": drone_id,
        "timestamp": timestamp or make_timestamp(),
        "payload": payload,
    }


def status_event(
    drone_id: str,
    status: str,
    message: str = "",
    timestamp: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build a STATUS event dict."""
    payload: Dict[str, Any] = {"status": status, "message": message}
    payload.update(extra)

    return {
        "event_type": "STATUS",
        "drone_id": drone_id,
        "timestamp": timestamp or make_timestamp(),
        "payload": payload,
    }


def command_event(
    drone_id: str,
    command: str,
    parameters: Optional[Dict[str, Any]] = None,
    timestamp: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build a COMMAND event dict (for sending commands to the drone)."""
    payload: Dict[str, Any] = {"command": command}
    if parameters:
        payload["parameters"] = parameters
    payload.update(extra)

    return {
        "event_type": "COMMAND",
        "drone_id": drone_id,
        "timestamp": timestamp or make_timestamp(),
        "payload": payload,
    }
