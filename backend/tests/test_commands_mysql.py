"""Повторяемость seed и работа CLI администратора на MySQL."""

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.core.exceptions import ConflictError
from app.core.security import verify_password
from app.db.types import utc_now
from app.enum.user import Role
from app.models import (
    Author,
    Book,
    Category,
    User,
    book_authors,
    book_categories,
)
from app.scripts.seed_data import AUTHORS, BOOKS, CATEGORIES
from app.services.seed import SeedService
from tests.mysql_support import command_environment

pytestmark = pytest.mark.mysql


def run_command(
    engine: Engine,
    module: str,
    args: list[str] | None = None,
    *,
    password: str | None = None,
):
    environment = command_environment(engine)
    if password is not None:
        environment['ADMIN_PASSWORD'] = password
    return subprocess.run(
        [sys.executable, '-m', module, *(args or [])],
        cwd=Path(__file__).resolve().parents[2],
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding='utf-8',
        timeout=30,
    )


def test_seed_cli_is_repeatable_and_preserves_changes(
    command_database: Engine,
) -> None:
    first = run_command(command_database, 'app.scripts.seed')
    assert first.returncode == 0, first.stdout + first.stderr
    with command_database.begin() as connection:
        assert connection.scalar(
            select(func.count()).select_from(Category)
        ) == len(CATEGORIES)
        assert connection.scalar(
            select(func.count()).select_from(Author)
        ) == len(AUTHORS)
        assert connection.scalar(
            select(func.count()).select_from(Book)
        ) == len(BOOKS)
        assert connection.scalar(select(func.count()).select_from(User)) == 0
        assert connection.scalar(
            select(func.count()).select_from(book_authors)
        ) == sum(len(book.authors) for book in BOOKS)
        book_id = connection.scalar(
            select(Book.id).where(Book.title == BOOKS[1].title)
        )
        connection.execute(
            update(Book)
            .where(Book.id == book_id)
            .values(description='Моя правка', deleted_at=utc_now())
        )
        category_id = connection.scalar(
            select(book_categories.c.category_id)
            .where(book_categories.c.book_id == book_id)
            .limit(1)
        )
        connection.execute(
            book_categories.delete().where(
                book_categories.c.book_id == book_id,
                book_categories.c.category_id == category_id,
            )
        )

    second = run_command(command_database, 'app.scripts.seed')
    assert second.returncode == 0, second.stdout + second.stderr
    assert 'категорий: 0; авторов: 0; книг: 0' in second.stdout
    with command_database.connect() as connection:
        assert connection.scalar(
            select(func.count()).select_from(Book)
        ) == len(BOOKS)
        book = connection.execute(
            select(Book.description, Book.deleted_at).where(Book.id == book_id)
        ).one()
        assert book.description == 'Моя правка' and book.deleted_at is not None
        assert (
            connection.scalar(
                select(func.count())
                .select_from(book_categories)
                .where(book_categories.c.book_id == book_id)
            )
            == 1
        )


async def test_seed_rolls_back_if_existing_author_is_ambiguous(
    db_connection: AsyncConnection,
) -> None:
    await db_connection.execute(
        insert(Author), [{'full_name': AUTHORS[0]}, {'full_name': AUTHORS[0]}]
    )
    async with AsyncSession(
        bind=db_connection,
        expire_on_commit=False,
        join_transaction_mode='create_savepoint',
    ) as db:
        with pytest.raises(ConflictError, match='Несколько авторов'):
            await SeedService(db).run()
    assert (
        await db_connection.scalar(select(func.count()).select_from(Category))
        == 0
    )
    assert (
        await db_connection.scalar(select(func.count()).select_from(Book)) == 0
    )
    assert (
        await db_connection.scalar(select(func.count()).select_from(Author))
        == 2
    )


ADMIN_ARGS = [
    '--username',
    ' Admin_Demo ',
    '--first-name',
    'Имя',
    '--last-name',
    'Фамилия',
    '--email',
    'admin@example.com',
]


def test_admin_cli_hashes_password_and_preserves_existing_account(
    command_database: Engine,
) -> None:
    password = 'correct-admin-test-password'
    result = run_command(
        command_database,
        'app.scripts.create_admin',
        ADMIN_ARGS,
        password=password,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (
        password not in result.stdout + result.stderr
        and '$argon2' not in result.stdout + result.stderr
    )
    with command_database.connect() as connection:
        user = connection.execute(
            select(User.id, User.username, User.role, User.password)
        ).one()
        assert user.username == 'admin_demo' and user.role is Role.admin
        original_hash = user.password
        assert original_hash.startswith('$argon2id$') and verify_password(
            password, original_hash
        )
    repeated = run_command(
        command_database,
        'app.scripts.create_admin',
        ADMIN_ARGS,
        password='new-password-not-applied',
    )
    assert repeated.returncode == 0 and 'уже существует' in repeated.stdout
    with command_database.connect() as connection:
        assert connection.scalar(select(func.count()).select_from(User)) == 1
        assert connection.scalar(select(User.password)) == original_hash


def test_admin_cli_does_not_promote_an_existing_regular_user(
    command_database: Engine,
) -> None:
    with command_database.begin() as connection:
        connection.execute(
            insert(User).values(
                username='admin_demo',
                first_name='Обычный',
                last_name='Пользователь',
                email='reader@example.com',
                password='сохранённый_тестовый_хеш',
                role=Role.user,
            )
        )
    result = run_command(
        command_database,
        'app.scripts.create_admin',
        ADMIN_ARGS,
        password='new-password-not-applied',
    )
    assert result.returncode == 1 and 'Логин занят' in result.stderr
    with command_database.connect() as connection:
        row = connection.execute(
            select(User.role, User.password, User.email)
        ).one()
        assert (
            row.role is Role.user
            and row.password == 'сохранённый_тестовый_хеш'
        )
        assert row.email == 'reader@example.com'
