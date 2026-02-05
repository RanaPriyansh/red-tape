import asyncio

from sqlalchemy.ext.asyncio import AsyncEngine

from app.db.base import Base
from app.db.session import engine


async def init_db(db_engine: AsyncEngine) -> None:
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


if __name__ == "__main__":
    asyncio.run(init_db(engine))
