from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from sqlalchemy.sql.elements import ColumnElement

from app.enum.book import ReadingStatus
from app.models import Book, UserBook
from app.schemas.user_book import LibraryQuery


class LibraryRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list(
        self, user_id: int, filters: LibraryQuery
    ) -> list[UserBook]:
        query = (
            select(UserBook)
            .where(*self._conditions(user_id, filters))
            .options(joinedload(UserBook.book, innerjoin=True))
            .order_by(UserBook.created_at.desc(), UserBook.book_id.desc())
            .limit(filters.page_size)
            .offset((filters.page - 1) * filters.page_size)
        )

        return list((await self.db.scalars(query)).all())

    async def count(self, user_id: int, filters: LibraryQuery) -> int:
        query = (
            select(func.count())
            .select_from(UserBook)
            .where(*self._conditions(user_id, filters))
        )

        return (await self.db.execute(query)).scalar_one()

    async def get_reading_statuses(
        self, user_id: int
    ) -> dict[int, ReadingStatus]:
        query = select(UserBook.book_id, UserBook.reading_status).where(
            UserBook.user_id == user_id
        )

        return {
            book_id: status for book_id, status in await self.db.execute(query)
        }

    async def get_entry(self, user_id: int, book_id: int) -> UserBook | None:
        query = (
            select(UserBook)
            .where(UserBook.user_id == user_id, UserBook.book_id == book_id)
            .options(joinedload(UserBook.book, innerjoin=True))
            .execution_options(populate_existing=True)
        )

        return await self.db.scalar(query)

    async def get_book(
        self,
        book_id: int,
        *,
        include_archived: bool = False,
        for_share: bool = False,
    ) -> Book | None:
        query = select(Book).where(Book.id == book_id)

        if not include_archived:
            query = query.where(Book.deleted_at.is_(None))
        if for_share:
            query = query.with_for_update(read=True).execution_options(
                populate_existing=True
            )

        return await self.db.scalar(query)

    def add(self, entry: UserBook) -> UserBook:
        self.db.add(entry)

        return entry

    @staticmethod
    def _conditions(
        user_id: int, filters: LibraryQuery
    ) -> list[ColumnElement[bool]]:
        conditions = [UserBook.user_id == user_id]

        if filters.reading_status is not None:
            conditions.append(
                UserBook.reading_status == filters.reading_status
            )
        if filters.is_favorite is not None:
            conditions.append(UserBook.is_favorite == filters.is_favorite)

        return conditions
