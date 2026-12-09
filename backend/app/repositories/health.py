from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def ping_database(db: AsyncSession) -> None:
    (await db.execute(text("SELECT 1"))).scalar_one()
