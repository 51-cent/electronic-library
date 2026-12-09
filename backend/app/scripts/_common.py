from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from hashlib import sha256
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_engine


class CommandError(Exception):
    pass


def validation_message(error: ValidationError) -> str:
    errors = error.errors(
        include_input=False, include_url=False, include_context=False
    )
    return '; '.join(
        f"{'.'.join(map(str, item['loc']))}: {item['msg']}" for item in errors
    )


@asynccontextmanager
async def database_session(
    *,
    seed_lock: bool = False,
) -> AsyncIterator[AsyncSession]:
    engine = get_engine()
    try:
        async with engine.connect() as connection:
            config_path = Path(__file__).resolve().parents[2] / 'alembic.ini'
            head = ScriptDirectory.from_config(
                Config(str(config_path))
            ).get_current_head()
            current = await connection.run_sync(
                lambda sync: MigrationContext.configure(
                    sync
                ).get_current_revision(),
            )

            if current != head:
                raise CommandError('Нет миграции')

            await connection.commit()

            lock_name = None
            if seed_lock:
                suffix = sha256(
                    (engine.url.database or '').encode()
                ).hexdigest()[:16]
                lock_name = 'library_seed_' + suffix
                acquired = await connection.scalar(
                    text('SELECT GET_LOCK(:name, 10)'),
                    {'name': lock_name},
                )
                await connection.commit()

                if acquired != 1:
                    raise CommandError('Другой seed ещё выполняется')
            try:
                async with AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                ) as db:
                    yield db
            finally:
                if lock_name is not None:
                    await connection.execute(
                        text('SELECT RELEASE_LOCK(:name)'),
                        {'name': lock_name},
                    )
                    await connection.commit()
    finally:
        await engine.dispose()
