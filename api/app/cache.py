import logging
import redis
import redis.asyncio as aioredis
from app.config import settings

logger = logging.getLogger(__name__)

r = redis.Redis.from_url(settings.redis_url, decode_responses=True)
async_r = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)


async def son_konumlar() -> list[str]:
    try:
        ids = await async_r.smembers("uav:ids")
        if not ids:
            return []

        keys = [f"uav:{uav_id}:last" for uav_id in ids]
        values = await async_r.mget(keys)

        return [v for v in values if v is not None]
    except Exception as e:
        logger.warning("Redis'ten ilk konumlar alinamadi: %s", e)
        return []