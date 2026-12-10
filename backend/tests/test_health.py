"""HTTP-контракт эндпоинта готовности."""

from collections.abc import AsyncIterator
from importlib import import_module
from inspect import iscoroutinefunction
from pkgutil import iter_modules
from unittest.mock import MagicMock

import pytest
from fastapi.routing import APIRoute
from httpx import ASGITransport, AsyncClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import routes
from app.api.deps import get_db
from app.main import app


@pytest.fixture
def database() -> MagicMock:
    """Подменяем сессию для проверки веток ответа без Docker."""
    session = MagicMock(spec=AsyncSession)
    session.execute.return_value = MagicMock()
    return session


@pytest.fixture
async def client(database: MagicMock) -> AsyncIterator[AsyncClient]:
    """Подмена зависимости действует в рамках одного теста."""
    app.dependency_overrides[get_db] = lambda: database
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url='http://testserver',
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


async def test_health_when_database_is_available(
    client: AsyncClient,
    database: MagicMock,
) -> None:
    """Успешное соединение даёт документированный ответ 200."""
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    database.execute.assert_awaited_once()


async def test_health_when_database_is_unavailable(
    client: AsyncClient, database: MagicMock
) -> None:
    """Сбой БД даёт 503 и не раскрывает внутреннюю ошибку драйвера."""
    database.execute.side_effect = OperationalError(
        "SELECT 1", {}, Exception("Секретные параметры соединения")
    )

    response = await client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "database_unavailable"
    assert "Секретные параметры" not in response.text


async def test_openapi_is_available_without_database(
    client: AsyncClient, database: MagicMock
) -> None:
    """Документация API доступна даже при остановленной базе."""
    database.execute.side_effect = OperationalError(
        "", {}, Exception("БД недоступна")
    )

    response = await client.get("/openapi.json")

    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]
    database.execute.assert_not_called()


async def test_health_returns_503_on_timeout(
    client: AsyncClient,
    database: MagicMock,
) -> None:
    database.execute.side_effect = TimeoutError

    response = await client.get('/api/v1/health')

    assert response.status_code == 503
    assert response.json()['detail']['code'] == 'database_unavailable'


def test_api_routes_are_asynchronous() -> None:
    endpoints = [
        route
        for module in iter_modules(
            routes.__path__, prefix=f'{routes.__name__}.'
        )
        for route in import_module(module.name).router.routes
        if isinstance(route, APIRoute)
    ]
    assert endpoints
    assert [
        route.path
        for route in endpoints
        if not iscoroutinefunction(route.endpoint)
    ] == []
