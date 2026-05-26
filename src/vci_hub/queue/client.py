"""Redis + RQ client factories."""

from __future__ import annotations

from functools import lru_cache

import redis
from rq import Queue

from vci_hub.config import get_settings


@lru_cache(maxsize=1)
def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url)


@lru_cache(maxsize=1)
def get_queue() -> Queue:
    s = get_settings()
    return Queue(s.rq_queue_default, connection=get_redis())


@lru_cache(maxsize=1)
def get_dlq_queue() -> Queue:
    s = get_settings()
    return Queue(s.rq_queue_dlq, connection=get_redis())
