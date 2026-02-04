import logging

from redis import Redis
from rq import Worker, Queue, Connection

from redtape_agents.config import settings

logging.basicConfig(level=logging.INFO)


def main() -> None:
    redis_conn = Redis.from_url(settings.redis_url)
    with Connection(redis_conn):
        worker = Worker([Queue("default")])
        worker.work()


if __name__ == "__main__":
    main()
