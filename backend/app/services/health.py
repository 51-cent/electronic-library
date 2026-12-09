"""Сервис проверки готовности приложения"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.health import ping_database
from app.schemas.health import HealthResponse


async def check_health(db: AsyncSession) -> HealthResponse:
    await ping_database(db)
    return HealthResponse()
