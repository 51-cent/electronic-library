"""Общие fixtures: миграции один раз, данные каждого теста отдельно."""

import os
from collections.abc import AsyncIterator, Iterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import (
    Engine,
    create_engine,
    func,
    inspect,
    make_url,
    select,
    text,
)
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncEngine,
    AsyncSession,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.api.deps import get_current_user, get_db
from app.core.config import get_settings
from app.db.types import utc_now
from app.enum.user import Role
from app.main import app
from app.models import Base
from app.schemas.user import UserRead
from app.services.auth import AuthenticatedUser
from tests.mysql_support import migrate, validate_test_url


@pytest.fixture(scope='session')
def mysql_engine() -> Iterator[Engine]:
    raw_url = os.environ.get('TEST_DATABASE_URL')
    if not raw_url:
        pytest.skip(
            'Для интеграционных тестов задайте TEST_DATABASE_URL '
            'и запустите db_test.'
        )
    url = make_url(raw_url)
    validate_test_url(url, get_settings().database_url)
    engine = create_engine(
        url, poolclass=NullPool, connect_args={'connect_timeout': 5}
    )
    try:
        with engine.connect() as connection:
            assert (
                connection.scalar(text('SELECT DATABASE()'))
                == 'electronic_library_test'
            )
            assert connection.scalar(text('SELECT VERSION()')).startswith(
                '8.4.'
            )
        existing = set(inspect(engine).get_table_names())
        if existing - {'alembic_version'}:
            pytest.fail(
                'Тестовая БД должна быть пустой. '
                'Пересоздайте только контейнер db_test.'
            )
        migrate(engine, 'upgrade', 'head')
        try:
            yield engine
        finally:
            migrate(engine, 'downgrade', 'base')
    finally:
        engine.dispose()


@pytest.fixture
def anyio_backend() -> str:
    return 'asyncio'


@pytest.fixture
async def async_engine(mysql_engine: Engine) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        mysql_engine.url.set(drivername='mysql+aiomysql'),
        poolclass=NullPool,
        connect_args={'connect_timeout': 5},
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_connection(
    async_engine: AsyncEngine,
) -> AsyncIterator[AsyncConnection]:
    async with async_engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            if transaction.is_active:
                await transaction.rollback()


@pytest.fixture
def auth_settings():
    return get_settings().model_copy(
        update={
            'app_env': 'test',
            'jwt_secret_key': SecretStr(
                'test-only-signing-key-0123456789-abcdef'
            ),
            'auth_allowed_origins': ['http://testserver'],
            'auth_cookie_secure': False,
            'access_token_minutes': 15,
            'refresh_token_days': 7,
        }
    )


@pytest.fixture
def catalog_admin() -> Iterator[AuthenticatedUser]:
    """Подменяет вход для тестов каталога.

    Отдельные тесты проверяют права доступа с настоящими JWT.
    """
    principal = AuthenticatedUser(
        user=UserRead(
            id=2147483000,
            username='catalog_admin',
            first_name='Администратор',
            last_name='Тестовый',
            email='catalog@example.com',
            role=Role.admin,
            is_active=True,
            created_at=utc_now(),
        ),
        session_id=uuid4(),
    )
    app.dependency_overrides[get_current_user] = lambda: principal
    try:
        yield principal
    finally:
        app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
async def api_client(
    db_connection: AsyncConnection,
    auth_settings,
) -> AsyncIterator[AsyncClient]:
    """
    Запросы фиксируют SAVEPOINT внутри транзакции теста
    """

    async def test_db() -> AsyncIterator[AsyncSession]:
        async with AsyncSession(
            bind=db_connection,
            expire_on_commit=False,
            join_transaction_mode='create_savepoint',
        ) as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_settings] = lambda: auth_settings
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url='http://testserver',
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def command_database(mysql_engine: Engine) -> Iterator[Engine]:
    with mysql_engine.connect() as connection:
        assert all(
            connection.scalar(select(func.count()).select_from(table)) == 0
            for table in Base.metadata.sorted_tables
        )
    try:
        yield mysql_engine
    finally:
        with mysql_engine.begin() as connection:
            for table in reversed(Base.metadata.sorted_tables):
                connection.execute(table.delete())
