from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.repositories.books import BookRepository, BookWithRating
from app.repositories.library import LibraryRepository
from app.schemas.book import BookSummary
from app.schemas.recommendations import RecommendationRead
from app.services.recommendation_ranking import CatalogBook, rank_books


class RecommendationService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.books = BookRepository(db)
        self.library = LibraryRepository(db)

    async def recommend(
        self, user_id: int, limit: int
    ) -> list[RecommendationRead]:
        async with self.db.begin():
            statuses = await self.library.get_reading_statuses(user_id)
            records = await self.books.list_active_with_ratings()
            catalog = [self._catalog_book(record) for record in records]

        return await run_in_threadpool(rank_books, catalog, statuses, limit)

    @staticmethod
    def _catalog_book(record: BookWithRating) -> CatalogBook:
        book = record.book
        fragments = [book.title, book.description]
        fragments.extend(author.full_name for author in book.authors)
        fragments.extend(category.name for category in book.categories)

        return CatalogBook(
            book=BookSummary.model_validate(book),
            document=' '.join(fragments),
            created_at=book.created_at,
            average_rating=record.average_rating,
            ratings_count=record.ratings_count,
        )
