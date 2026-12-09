from dataclasses import dataclass

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.enum.book import Status
from app.models import Author, Book, Category, Review
from app.schemas.book import BookCreate, BookQuery


@dataclass(frozen=True)
class BookWithRating:
    book: Book
    average_rating: float | None
    ratings_count: int


class BookRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.rating_stats = (
            select(
                Review.book_id,
                func.avg(Review.rating).label('average_rating'),
                func.count(Review.id).label('ratings_count'),
            )
            .group_by(Review.book_id)
            .subquery('rating_stats')
        )

    async def list(self, filters: BookQuery) -> list[BookWithRating]:
        query = self._select_with_ratings().where(*self._conditions(filters))
        sort_columns = {
            'title': Book.title,
            'publication_year': Book.publication_year,
            'created_at': Book.created_at,
            'rating': self.rating_stats.c.average_rating,
        }
        column = sort_columns[filters.sort_by]

        if filters.sort_by in ('publication_year', 'rating'):
            query = query.order_by(column.is_(None))
        if filters.sort_order == 'asc':
            query = query.order_by(column.asc(), Book.id.asc())
        else:
            query = query.order_by(column.desc(), Book.id.desc())

        query = query.limit(filters.page_size).offset(
            (filters.page - 1) * filters.page_size
        )

        return await self._read_with_ratings(query)

    async def list_active_with_ratings(self) -> list[BookWithRating]:
        query = self._select_with_ratings().where(
            Book.deleted_at.is_(None), Book.status == Status.active
        )

        return await self._read_with_ratings(query)

    async def _read_with_ratings(self, query: Select) -> list[BookWithRating]:
        return [
            BookWithRating(
                book,
                float(average) if average is not None else None,
                int(count),
            )
            for book, average, count in (await self.db.execute(query)).all()
        ]

    async def count(self, filters: BookQuery) -> int:
        query = (
            select(func.count())
            .select_from(Book)
            .where(*self._conditions(filters))
        )

        return (await self.db.execute(query)).scalar_one()

    async def get_detail(self, book_id: int) -> BookWithRating | None:
        query = self._select_with_ratings().where(
            Book.id == book_id, Book.deleted_at.is_(None)
        )
        row = (await self.db.execute(query)).one_or_none()

        if row is None:
            return None

        book, average, count = row

        return BookWithRating(
            book, float(average) if average is not None else None, int(count)
        )

    async def get_by_id(
        self, book_id: int, *, for_update: bool = False
    ) -> Book | None:
        query = (
            select(Book)
            .where(Book.id == book_id, Book.deleted_at.is_(None))
            .options(
                selectinload(Book.authors),
                selectinload(Book.categories),
            )
        )
        if for_update:
            query = query.with_for_update()
        return await self.db.scalar(query)

    async def get_by_isbn(self, isbn: str) -> Book | None:
        return await self.db.scalar(select(Book).where(Book.isbn == isbn))

    async def exists_in_catalog(
        self, book_id: int, *, for_share: bool = False
    ) -> bool:
        query = select(Book.id).where(
            Book.id == book_id, Book.deleted_at.is_(None)
        )

        if for_share:
            query = query.with_for_update(read=True)

        return await self.db.scalar(query) is not None

    async def get_readable_content_key(self, book_id: int) -> str | None:
        query = (
            select(Book.content_path)
            .where(
                Book.id == book_id,
                Book.deleted_at.is_(None),
                Book.status == Status.active,
            )
            .with_for_update(read=True)
        )

        return await self.db.scalar(query)

    async def add(
        self,
        data: BookCreate,
        authors: list[Author],
        categories: list[Category],
    ) -> Book:
        values = data.model_dump(exclude={'author_ids', 'category_ids'})
        book = Book(**values, authors=authors, categories=categories)

        self.db.add(book)
        await self.db.flush()

        return book

    def _select_with_ratings(self) -> Select:
        """
        Схема ответа получит связи из заранее загруженных коллекций
        """
        return (
            select(
                Book,
                self.rating_stats.c.average_rating,
                func.coalesce(self.rating_stats.c.ratings_count, 0).label(
                    'ratings_count'
                ),
            )
            .outerjoin(
                self.rating_stats,
                self.rating_stats.c.book_id == Book.id,
            )
            .options(selectinload(Book.authors), selectinload(Book.categories))
        )

    @staticmethod
    def _conditions(filters: BookQuery) -> list[ColumnElement[bool]]:
        conditions = [Book.deleted_at.is_(None)]

        if filters.q is not None:
            conditions.append(
                or_(
                    Book.title.contains(filters.q, autoescape=True),
                    Book.authors.any(
                        Author.full_name.contains(filters.q, autoescape=True)
                    ),
                    Book.categories.any(
                        Category.name.contains(filters.q, autoescape=True)
                    ),
                )
            )
        if filters.author_id is not None:
            conditions.append(Book.authors.any(Author.id == filters.author_id))
        if filters.category_id is not None:
            conditions.append(
                Book.categories.any(Category.id == filters.category_id)
            )
        if filters.year_from is not None:
            conditions.append(Book.publication_year >= filters.year_from)
        if filters.year_to is not None:
            conditions.append(Book.publication_year <= filters.year_to)
        if filters.created_from is not None:
            conditions.append(Book.created_at >= filters.created_from)
        if filters.created_to is not None:
            conditions.append(Book.created_at < filters.created_to)

        return conditions
