"""Neo4j schema initialization and migration."""

from __future__ import annotations

import logging

from neo4j import AsyncSession

logger = logging.getLogger(__name__)

# ── Schema version tracking ──
# Stored as a singleton node: (:SchemaMigration {version: N})

SCHEMA_VERSION = 1

MIGRATIONS: dict[int, list[str]] = {
    1: [
        # Node property indexes
        "CREATE INDEX object_id_idx IF NOT EXISTS FOR (n:Object) ON (n.id)",
        "CREATE INDEX object_type_idx IF NOT EXISTS FOR (n:Object) ON (n.type)",
        "CREATE INDEX object_tenant_idx IF NOT EXISTS FOR (n:Object) ON (n.tenant_id)",
        "CREATE INDEX incident_status_idx IF NOT EXISTS FOR (n:Incident) ON (n.status)",
        "CREATE INDEX drone_status_idx IF NOT EXISTS FOR (n:Drone) ON (n.status)",
        # Composite indexes for multi-tenant queries
        "CREATE INDEX object_tenant_type_idx IF NOT EXISTS FOR (n:Object) ON (n.tenant_id, n.type)",
        # Relationship indexes
        "CREATE INDEX relationship_type_idx IF NOT EXISTS FOR ()-[r:RELATED_TO]-() ON (r.type)",
    ],
}


async def run_migrations(session: AsyncSession) -> None:
    """Run pending schema migrations."""
    # Check current version
    result = await session.run(
        "MATCH (m:SchemaMigration) RETURN m.version ORDER BY m.version DESC LIMIT 1"
    )
    record = await result.single()
    current_version = record[0] if record else 0

    logger.info("Neo4j schema at version %d (target: %d)", current_version, SCHEMA_VERSION)

    for version in range(current_version + 1, SCHEMA_VERSION + 1):
        statements = MIGRATIONS.get(version, [])
        for stmt in statements:
            try:
                await session.run(stmt)
                logger.info("Migration v%d: %s", version, stmt[:60])
            except Exception as exc:
                logger.warning("Migration v%d statement failed (may already exist): %s", version, exc)

        # Update version
        await session.run(
            "MERGE (m:SchemaMigration) SET m.version = $version",
            version=version,
        )
        logger.info("Schema migrated to version %d", version)
