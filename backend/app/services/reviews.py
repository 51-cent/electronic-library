from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.enum.user import Role
from app.models import Review
from app.repositories.books import BookRepository
from app.repositories.reviews import ReviewRepository
from app.schemas.common import Page, PageInput
from app.schemas.review import ReviewCreate, ReviewRead, ReviewUpdate


class ReviewService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repository = ReviewRepository(db)
        self.books = BookRepository(db)

    async def list(
        self, book_id: int, pagination: PageInput
    ) -> Page[ReviewRead]:
        await self._require_catalog_book(book_id)

        reviews = await self.repository.list(
            book_id,
            limit=pagination.page_size,
            offset=(pagination.page - 1) * pagination.page_size,
        )

        return Page[ReviewRead](
            items=[ReviewRead.model_validate(review) for review in reviews],
            total=await self.repository.count(book_id),
            page=pagination.page,
            page_size=pagination.page_size,
        )

    async def create(
        self, book_id: int, user_id: int, data: ReviewCreate
    ) -> ReviewRead:
        try:
            async with self.db.begin():
                await self._require_catalog_book(book_id, for_share=True)

                review = await self.repository.add(
                    Review(
                        book_id=book_id,
                        user_id=user_id,
                        rating=data.rating,
                        text=data.text,
                    )
                )

                result = ReviewRead.model_validate(review)

            return result
        except IntegrityError as error:
            if error.orig.args and error.orig.args[0] == 1062:
                raise ConflictError(
                    'review_already_exists',
                    'У вас уже есть отзыв на эту книгу.',
                ) from None

            raise

    async def update(
        self, review_id: int, user_id: int, data: ReviewUpdate
    ) -> ReviewRead:
        async with self.db.begin():
            review = await self._require_review_for_update(review_id)

            if review.user_id != user_id:
                raise ForbiddenError(
                    'review_edit_forbidden',
                    'Изменить отзыв может только его автор.',
                )

            for field, value in data.model_dump(exclude_unset=True).items():
                setattr(review, field, value)

            await self.db.flush()

            result = ReviewRead.model_validate(review)

        return result

    async def delete(self, review_id: int, user_id: int, role: Role) -> None:
        async with self.db.begin():
            review = await self._require_review_for_update(review_id)

            if review.user_id != user_id and role != Role.admin:
                raise ForbiddenError(
                    'review_delete_forbidden',
                    'Удалить отзыв может его автор или администратор.',
                )

            await self.repository.delete(review)

    async def _require_catalog_book(
        self, book_id: int, *, for_share: bool = False
    ) -> None:
        if not await self.books.exists_in_catalog(
            book_id, for_share=for_share
        ):
            raise NotFoundError('book_not_found', 'Книга не найдена.')

    async def _require_review_for_update(self, review_id: int) -> Review:
        review = await self.repository.get_for_update(review_id)

        if review is None:
            raise NotFoundError('review_not_found', 'Отзыв не найден.')

        return review
