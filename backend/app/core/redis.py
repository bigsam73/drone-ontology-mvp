"""Redis connection management for caching and WebSocket pub/sub."""

from __future__ import annotations

import logging
from typing import Any

from redis import asyncio as aioredis
from app.core.config import settings

logger = logging.getLogger(__name__)


class RedisConnection:
    """Manages Redis connection for caching and pub/sub."""

    def __init__(self) -> None:
        self._redis: aioredis.Redis | None = None
        self._pubsub: aioredis.Redis | None = None

    async def connect(self) -> None:
        if self._redis is not None:
            return
        self._redis = aioredis.from_url(
            settings.REDIS_URL, decode_responses=True
        )
        await self._redis.ping()
        logger.info("Redis connected")

    async def disconnect(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None
            logger.info("Redis disconnected")

    @property
    def client(self) -> aioredis.Redis:
        if self._redis is None:
            raise RuntimeError("Redis not initialized.")
        return self._redis

    async def publish(self, channel: str, message: str) -> None:
        await self.client.publish(channel, message)

    async def subscribe(self, channel: str) -> aioredis.PubSub:
        pubsub = self.client.pubsub()
        await pubsub.subscribe(channel)
        return pubsub


redis_conn = RedisConnection()
