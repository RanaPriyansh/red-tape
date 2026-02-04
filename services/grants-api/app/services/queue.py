from redis import Redis
from rq import Queue

from app.core.config import settings


class QueueClient:
    def __init__(self) -> None:
        self._redis = Redis.from_url(settings.redis_url)
        self._queue = Queue("default", connection=self._redis)

    def enqueue(self, fn_path: str, *args, **kwargs):
        """Enqueue a task by dotted path string.

        Example: "redtape_agents.tasks.match_business"
        """
        return self._queue.enqueue(fn_path, *args, **kwargs)
