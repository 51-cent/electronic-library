"""Параллельное добавление, изменение статуса и архивирование."""

import asyncio

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.exceptions import NotFoundError
from app.enum.book import ReadingStatus
from app.models import Author, Book, Category, User, UserBook
from app.repositories.books import BookRepository
from app.repositories.library import LibraryRepository
from app.schemas.user_book import LibraryQuery, UserBookUpdate
from app.services.books import BookService
from app.services.library import LibraryService

pytestmark = [pytest.mark.mysql, pytest.mark.usefixtures('command_database')]


async def prepare(engine: AsyncEngine) -> tuple[list[int], int]:
    async with AsyncSession(engine, expire_on_commit=False) as db:
        async with db.begin():
            users = [
                User(
                    username=f'library_race_{number}',
                    first_name='Имя',
                    last_name='Фамилия',
                    email=f'race{number}@example.com',
                    password='test_hash',
                )
                for number in range(2)
            ]
            book = Book(
                title='Книга',
                description='Описание',
                authors=[Author(full_name='Автор')],
                categories=[Category(name='Категория')],
            )
            db.add_all([*users, book])
            await db.flush()
            identifiers, book_id = [user.id for user in users], book.id
    return identifiers, book_id


async def test_two_favorite_puts_create_one_row(
    async_engine: AsyncEngine,
) -> None:
    users, book_id = await prepare(async_engine)
    barrier = asyncio.Barrier(2)

    async def add():
        async with AsyncSession(async_engine, expire_on_commit=False) as db:
            await barrier.wait()
            return await LibraryService(db).add_favorite(users[0], book_id)

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        first = tasks.create_task(add())
        second = tasks.create_task(add())
    results = [first.result(), second.result()]
    assert sum(result.created for result in results) == 1
    assert results[0].entry == results[1].entry
    async with AsyncSession(async_engine) as db:
        assert await db.scalar(select(func.count()).select_from(UserBook)) == 1


async def test_favorite_and_finished_updates_do_not_lose_each_other(
    async_engine: AsyncEngine,
) -> None:
    users, book_id = await prepare(async_engine)
    barrier = asyncio.Barrier(2)

    async def change(favorite: bool):
        async with AsyncSession(async_engine, expire_on_commit=False) as db:
            await barrier.wait()
            service = LibraryService(db)
            if favorite:
                return await service.add_favorite(users[0], book_id)
            return await service.set_status(
                users[0],
                book_id,
                UserBookUpdate(reading_status=ReadingStatus.finished),
            )

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        favorite = tasks.create_task(change(True))
        finished = tasks.create_task(change(False))
    results = [favorite.result(), finished.result()]
    assert sum(result.created for result in results) == 1
    async with AsyncSession(async_engine) as db:
        entry = (await db.scalars(select(UserBook))).one()
        assert (
            entry.is_favorite
            and entry.reading_status == ReadingStatus.finished
            and entry.finished_at is not None
        )


async def test_two_users_can_add_same_book_without_gap_lock_deadlock(
    async_engine: AsyncEngine,
    monkeypatch,
) -> None:
    users, book_id = await prepare(async_engine)
    barrier = asyncio.Barrier(2)
    original = LibraryRepository.get_entry

    async def both_read_missing(self, user_id, identifier):
        entry = await original(self, user_id, identifier)
        assert entry is None
        await barrier.wait()
        return entry

    monkeypatch.setattr(LibraryRepository, 'get_entry', both_read_missing)

    async def add(user_id: int):
        async with AsyncSession(async_engine) as db:
            return await LibraryService(db).add_favorite(user_id, book_id)

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        changes = [tasks.create_task(add(user_id)) for user_id in users]
    results = [task.result() for task in changes]
    assert all(result.created for result in results)
    assert {result.entry.user_id for result in results} == set(users)
    async with AsyncSession(async_engine) as db:
        assert await db.scalar(select(func.count()).select_from(UserBook)) == 2


async def test_archive_waits_for_existing_library_write(
    async_engine: AsyncEngine,
    monkeypatch,
) -> None:
    users, book_id = await prepare(async_engine)
    shared, archive_attempted, release = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    original_library = LibraryRepository.get_book
    original_catalog = BookRepository.get_by_id

    async def hold_shared_book(
        self, identifier, *, include_archived=False, for_share=False
    ):
        book = await original_library(
            self,
            identifier,
            include_archived=include_archived,
            for_share=for_share,
        )
        if for_share and book is not None:
            shared.set()
            await release.wait()
        return book

    async def archive_query(self, identifier, *, for_update=False):
        if for_update:
            archive_attempted.set()
        return await original_catalog(self, identifier, for_update=for_update)

    monkeypatch.setattr(LibraryRepository, 'get_book', hold_shared_book)
    monkeypatch.setattr(BookRepository, 'get_by_id', archive_query)

    async def add():
        async with AsyncSession(async_engine) as db:
            return await LibraryService(db).add_favorite(users[0], book_id)

    async def archive():
        async with AsyncSession(async_engine) as db:
            await BookService(db).delete(book_id)

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        adding = tasks.create_task(add())
        await shared.wait()
        tasks.create_task(archive())
        await archive_attempted.wait()
        release.set()
    assert adding.result().created
    async with AsyncSession(async_engine) as db:
        page = await LibraryService(db).list(users[0], LibraryQuery())
        assert (
            page.total == 1
            and page.items[0].book.is_archived
            and page.items[0].is_favorite
        )


async def test_library_write_waits_for_archive_and_returns_not_found(
    async_engine: AsyncEngine,
    monkeypatch,
) -> None:
    users, book_id = await prepare(async_engine)
    locked, library_attempted, release = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    original_catalog = BookRepository.get_by_id
    original_library = LibraryRepository.get_book

    async def hold_exclusive_book(self, identifier, *, for_update=False):
        book = await original_catalog(self, identifier, for_update=for_update)
        if for_update:
            locked.set()
            await release.wait()
        return book

    async def library_query(
        self, identifier, *, include_archived=False, for_share=False
    ):
        if for_share:
            library_attempted.set()
        return await original_library(
            self,
            identifier,
            include_archived=include_archived,
            for_share=for_share,
        )

    monkeypatch.setattr(BookRepository, 'get_by_id', hold_exclusive_book)
    monkeypatch.setattr(LibraryRepository, 'get_book', library_query)

    async def archive():
        async with AsyncSession(async_engine) as db:
            await BookService(db).delete(book_id)

    async def add():
        async with AsyncSession(async_engine) as db:
            with pytest.raises(NotFoundError):
                await LibraryService(db).add_favorite(users[0], book_id)

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        tasks.create_task(archive())
        await locked.wait()
        tasks.create_task(add())
        await library_attempted.wait()
        release.set()
    async with AsyncSession(async_engine) as db:
        assert await db.scalar(select(func.count()).select_from(UserBook)) == 0
        assert (
            await db.scalar(select(Book.deleted_at).where(Book.id == book_id))
            is not None
        )
