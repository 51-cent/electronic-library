from sqlalchemy.orm import Session

from app.repositories.books import BookRepository, BookWithRating
from app.repositories.library import LibraryRepository
from app.schemas.book import BookSummary
from app.schemas.recommendations import RecommendationRead
from app.services.recommendation_ranking import CatalogBook, rank_books


class RecommendationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.books = BookRepository(db)
        self.library = LibraryRepository(db)

    def recommend(self, user_id: int, limit: int) -> list[RecommendationRead]:
        with self.db.begin():
            statuses = self.library.get_reading_statuses(user_id)
            catalog = [self._catalog_book(record) for record in self.books.list_active_with_ratings()]

        return rank_books(catalog, statuses, limit)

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
