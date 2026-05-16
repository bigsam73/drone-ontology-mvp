from __future__ import annotations

from pydantic_settings import BaseSettings
from typing import ClassVar


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    # Neo4j
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "droneontology123"

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"

    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_TELEMETRY_TOPIC: str = "drone-telemetry"
    KAFKA_DETECTION_TOPIC: str = "drone-detections"
    KAFKA_INCIDENT_TOPIC: str = "drone-incidents"

    # JWT
    JWT_SECRET: str = "dev-secret-do-not-use-in-production-change-me"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRATION_HOURS: int = 24

    # App
    APP_NAME: str = "Drone Ontology API"
    DEBUG: bool = True
    CORS_ORIGINS: str = "*"
    LOG_LEVEL: str = "DEBUG"

    # Neo4j connection pool
    NEO4J_MAX_CONNECTION_POOL_SIZE: int = 50
    NEO4J_CONNECTION_TIMEOUT: float = 30.0

    TENANT_ID: str = "tenant-default"

    # Relationship types — canonical names
    REL_LOCATED_IN: ClassVar[str] = "LOCATED_IN"
    REL_CONTAINS: ClassVar[str] = "CONTAINS"
    REL_MONITORS: ClassVar[str] = "MONITORS"
    REL_MONITORED_BY: ClassVar[str] = "MONITORED_BY"
    REL_ASSIGNED_TO: ClassVar[str] = "ASSIGNED_TO"
    REL_HAS_ASSIGNMENT: ClassVar[str] = "HAS_ASSIGNMENT"
    REL_NEAREST_TO: ClassVar[str] = "NEAREST_TO"
    REL_HAS_NEARBY: ClassVar[str] = "HAS_NEARBY"
    REL_REPORTED_BY: ClassVar[str] = "REPORTED_BY"
    REL_REPORTED: ClassVar[str] = "REPORTED"
    REL_RESPONDS_TO: ClassVar[str] = "RESPONDS_TO"
    REL_HAS_RESPONDER: ClassVar[str] = "HAS_RESPONDER"
    REL_DETECTED: ClassVar[str] = "DETECTED"
    REL_NEAR: ClassVar[str] = "NEAR"
    REL_ADJACENT: ClassVar[str] = "ADJACENT"
    REL_DEPLOYED_FROM: ClassVar[str] = "DEPLOYED_FROM"
    REL_HAS_DEPLOYMENT: ClassVar[str] = "HAS_DEPLOYMENT"


settings = Settings()
