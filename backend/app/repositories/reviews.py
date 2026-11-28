from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Review


class ReviewRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list(self, book_id: int, *, limit: int, offset: int) -> list[Review]:
        query = (
            select(Review)
            .where(Review.book_id == book_id)
            .options(joinedload(Review.user, innerjoin=True))
            .order_by(Review.created_at.desc(), Review.id.desc())
            .limit(limit)
            .offset(offset)
        )

        return list(self.db.scalars(query).all())

    def count(self, book_id: int) -> int:
        query = select(func.count()).select_from(Review).where(Review.book_id == book_id)

        return self.db.execute(query).scalar_one()

    def get_for_update(self, review_id: int) -> Review | None:
        query = (
            select(Review)
            .where(Review.id == review_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return self.db.scalar(query)

    def add(self, review: Review) -> Review:
        self.db.add(review)
        self.db.flush()

        return review

    def delete(self, review: Review) -> None:
        self.db.delete(review)
