"""Redis task-store adapter (TaskStorePort) — BACKEND-B2.

Storage layout (db 0, namespaced):
    rp:task:<task_id>               JSON of ResearchTask.to_dict()
    rp:task:by-hash:<topic_hash>    <task_id>   (unique-topic index)

The redis client is constructed by composition (SPE) and injected here;
tests pass a fakeredis client.
"""

import json
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.core.logging import get_logger
from backend.domain.entities import ResearchTask

logger = get_logger("redis_task_store")

TASK_KEY_PREFIX = "rp:task:"
TOPIC_HASH_KEY_PREFIX = "rp:task:by-hash:"


class RedisTaskStore:
    """TaskStorePort over redis.asyncio (JSON payloads + hash index)."""

    def __init__(self, client: Redis) -> None:
        self._client = client

    async def ping(self) -> bool:
        try:
            return bool(await self._client.ping())
        except RedisError:
            logger.warning("redis_task_store_ping_failed")
            return False

    async def save(self, task: ResearchTask) -> None:
        payload = json.dumps(task.to_dict())
        async with self._client.pipeline(transaction=True) as pipe:
            pipe.set(f"{TASK_KEY_PREFIX}{task.id}", payload)
            pipe.set(f"{TOPIC_HASH_KEY_PREFIX}{task.topic_hash.value}", task.id)
            await pipe.execute()

    async def get(self, task_id: str) -> ResearchTask | None:
        raw = await self._client.get(f"{TASK_KEY_PREFIX}{task_id}")
        if raw is None:
            return None
        data = json.loads(cast(str, raw))
        return ResearchTask.from_dict(cast(dict[str, object], data))

    async def get_by_topic_hash(self, topic_hash: str) -> ResearchTask | None:
        task_id = await self._client.get(f"{TOPIC_HASH_KEY_PREFIX}{topic_hash}")
        if task_id is None:
            return None
        return await self.get(cast(str, task_id))

    async def aclose(self) -> None:
        await self._client.aclose()
