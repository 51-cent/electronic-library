"""Общие настройки только для изолированной тестовой MySQL."""

from io import StringIO
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Connection, Engine

from app.models import Base

ALEMBIC_CONFIG = Path(__file__).resolve().parents[1] / 'alembic.ini'
APPLICATION_TABLES = set(Base.metadata.tables)


def migration_config(connection: Connection | None = None) -> Config:
    config = Config(str(ALEMBIC_CONFIG), stdout=StringIO())
    if connection is not None:
        config.attributes['connection'] = connection
    return config


def validate_test_url(test_url: URL, application_url: URL) -> None:
    if (
        test_url.drivername != 'mysql+pymysql'
        or test_url.database != 'electronic_library_test'
    ):
        raise ValueError(
            'Нужна отдельная MySQL с базой electronic_library_test.'
        )

    def endpoint(url: URL) -> tuple[str, int]:
        host = url.host or ''
        if host in ('localhost', '127.0.0.1', '::1'):
            host = 'loopback'
        return host, url.port or 3306

    if endpoint(test_url) == endpoint(application_url):
        raise ValueError('Тесты должны обращаться к отдельному серверу MySQL.')


def migrate(engine: Engine, direction: str, revision: str) -> None:
    with engine.begin() as connection:
        config = migration_config(connection)
        if direction == 'upgrade':
            command.upgrade(config, revision)
        else:
            command.downgrade(config, revision)


def command_environment(engine: Engine) -> dict[str, str]:
    """Передача CLI реквизиты проверенного тестового подключения."""
    import os

    url = engine.url
    result = os.environ.copy()
    result.pop('ADMIN_PASSWORD', None)
    result.update(
        {
            'APP_ENV': 'test',
            'MYSQL_HOST': url.host,
            'MYSQL_PORT': str(url.port or 3306),
            'MYSQL_DATABASE': url.database,
            'MYSQL_USER': url.username,
            'MYSQL_PASSWORD': url.password,
            'PYTHONPATH': str(ALEMBIC_CONFIG.parent),
            'PYTHONIOENCODING': 'utf-8',
        }
    )
    return result
