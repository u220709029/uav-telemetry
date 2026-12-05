import redis
from app.config import settings
import redis
import redis.asyncio as aioredis
from app.config import settings


r = redis.Redis.from_url(settings.redis_url, decode_responses=True)
async_r = aioredis.Redis.from_url(settings.redis_url, decode_responses=True)