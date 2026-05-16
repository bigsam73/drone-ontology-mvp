"""Ontology data models — Pydantic + Neo4j node definitions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class OntologyNode(BaseModel):
    """Base ontology object stored as a Neo4j node."""

    id: str
    type: str
    label: str
    tenant_id: str = "default"
    properties: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_cypher_params(self) -> dict[str, Any]:
        """Convert to a flat dict for Cypher MERGE/CREATE."""
        return {
            "id": self.id,
            "type": self.type,
            "label": self.label,
            "tenant_id": self.tenant_id,
            "properties": self.properties,
            "created_at": self.created_at,
        }


class DroneNode(OntologyNode):
    """Drone (UAV) node type."""

    type: str = "DRONE"

    @classmethod
    def create(
        cls,
        drone_id: str,
        model: str = "DJI M30T",
        status: str = "IDLE",
        tenant_id: str = "default",
        **props: Any,
    ) -> "DroneNode":
        return cls(
            id=drone_id,
            label=f"Drone {drone_id}",
            tenant_id=tenant_id,
            properties={
                "model": model,
                "status": status,
                "battery": 100,
                "latitude": 0.0,
                "longitude": 0.0,
                "altitude_m": 0,
                **props,
            },
        )


class ZoneNode(OntologyNode):
    """Monitoring zone node type."""

    type: str = "ZONE"

    @classmethod
    def create(
        cls,
        zone_id: str,
        name: str,
        lat: float,
        lng: float,
        radius_m: int = 500,
        tenant_id: str = "default",
    ) -> "ZoneNode":
        return cls(
            id=zone_id,
            label=name,
            tenant_id=tenant_id,
            properties={
                "latitude": lat,
                "longitude": lng,
                "radius_m": radius_m,
            },
        )


class IncidentNode(OntologyNode):
    """Incident/event node type."""

    type: str = "INCIDENT"

    @classmethod
    def create(
        cls,
        incident_id: str,
        incident_type: str,
        severity: str,
        lat: float,
        lng: float,
        tenant_id: str = "default",
        **props: Any,
    ) -> "IncidentNode":
        return cls(
            id=incident_id,
            label=f"{incident_type} @ ({lat:.3f},{lng:.3f})",
            tenant_id=tenant_id,
            properties={
                "incident_type": incident_type,
                "severity": severity,
                "latitude": lat,
                "longitude": lng,
                "status": "ACTIVE",
                **props,
            },
        )


class ResourceNode(OntologyNode):
    """Response resource (fire station, ambulance, etc.)."""

    type: str = "RESOURCE"

    @classmethod
    def create(
        cls,
        resource_id: str,
        name: str,
        res_type: str,
        lat: float,
        lng: float,
        tenant_id: str = "default",
        **props: Any,
    ) -> "ResourceNode":
        return cls(
            id=resource_id,
            label=name,
            tenant_id=tenant_id,
            properties={
                "resource_type": res_type,
                "latitude": lat,
                "longitude": lng,
                "available": True,
                **props,
            },
        )


class AssetNode(OntologyNode):
    """Physical asset (building, equipment, material)."""

    type: str = "ASSET"

    @classmethod
    def create(
        cls,
        asset_id: str,
        name: str,
        lat: float,
        lng: float,
        asset_type: str = "BUILDING",
        tenant_id: str = "default",
        **props: Any,
    ) -> "AssetNode":
        return cls(
            id=asset_id,
            label=name,
            tenant_id=tenant_id,
            properties={
                "asset_type": asset_type,
                "latitude": lat,
                "longitude": lng,
                **props,
            },
        )


class PersonNode(OntologyNode):
    """Person (operator, safety officer, etc.)."""

    type: str = "PERSON"

    @classmethod
    def create(
        cls,
        person_id: str,
        name: str,
        role: str,
        tenant_id: str = "default",
        **props: Any,
    ) -> "PersonNode":
        return cls(
            id=person_id,
            label=name,
            tenant_id=tenant_id,
            properties={"role": role, **props},
        )


class RelationshipData(BaseModel):
    """A relationship between two ontology nodes."""

    source_id: str
    target_id: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class TelemetryEvent(BaseModel):
    """Incoming telemetry event from a drone."""

    event_type: str
    drone_id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    payload: dict[str, Any] = Field(default_factory=dict)
    tenant_id: str = "default"


class OntologyChange(BaseModel):
    """Change event broadcast to WebSocket subscribers."""

    type: str
    drone_id: str
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    changes: list[dict[str, Any]] = Field(default_factory=list)
