from redis import Redis
from rq import Queue

from app.config import get_settings

settings = get_settings()

_redis_conn: Redis | None = None


def get_redis() -> Redis:
    global _redis_conn
    if _redis_conn is None:
        _redis_conn = Redis.from_url(settings.redis_url)
    return _redis_conn


def get_queue(name: str = "default") -> Queue:
    return Queue(name, connection=get_redis())


QUEUE_NAMES = ("default", "gpu", "cpu-inference")
