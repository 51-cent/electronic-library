from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models import Review


class ReviewRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list(
        self, book_id: int, *, limit: int, offset: int
    ) -> list[Review]:
        query = (
            select(Review)
            .where(Review.book_id == book_id)
            .options(joinedload(Review.user, innerjoin=True))
            .order_by(Review.created_at.desc(), Review.id.desc())
            .limit(limit)
            .offset(offset)
        )

        return list((await self.db.scalars(query)).all())

    async def count(self, book_id: int) -> int:
        query = (
            select(func.count())
            .select_from(Review)
            .where(Review.book_id == book_id)
        )

        return (await self.db.execute(query)).scalar_one()

    async def get_for_update(self, review_id: int) -> Review | None:
        """
        Загрузка связи с автором отдельно от блокировки отзыва

        :param review_id:
        """
        query = (
            select(Review)
            .where(Review.id == review_id)
            .options(selectinload(Review.user))
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        return await self.db.scalar(query)

    async def add(self, review: Review) -> Review:
        self.db.add(review)
        await self.db.flush()
        await self.db.refresh(review, ['user'])

        return review

    async def delete(self, review: Review) -> None:
        await self.db.delete(review)
