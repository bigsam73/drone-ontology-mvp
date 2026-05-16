"""Neo4j database connection management."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from neo4j import AsyncGraphDatabase, AsyncDriver, AsyncSession, Auth
from app.core.config import settings

logger = logging.getLogger(__name__)


class Neo4jConnection:
    """Manages Neo4j driver lifecycle with connection pooling."""

    def __init__(self) -> None:
        self._driver: AsyncDriver | None = None

    async def connect(self) -> None:
        """Initialize the Neo4j driver with connection pool."""
        if self._driver is not None:
            return
        self._driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=Auth(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
            max_connection_pool_size=settings.NEO4J_MAX_CONNECTION_POOL_SIZE,
            connection_timeout=settings.NEO4J_CONNECTION_TIMEOUT,
        )
        # Verify connection
        await self._driver.verify_connectivity()
        logger.info("Neo4j connected: %s", settings.NEO4J_URI)

    async def disconnect(self) -> None:
        """Close the driver and all connections."""
        if self._driver is not None:
            await self._driver.close()
            self._driver = None
            logger.info("Neo4j disconnected")

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Get a session from the connection pool."""
        if self._driver is None:
            raise RuntimeError("Neo4j driver not initialized. Call connect() first.")
        async with self._driver.session(database="neo4j") as session:
            yield session

    @property
    def driver(self) -> AsyncDriver:
        if self._driver is None:
            raise RuntimeError("Neo4j driver not initialized.")
        return self._driver


# Global singleton
neo4j_conn = Neo4jConnection()
