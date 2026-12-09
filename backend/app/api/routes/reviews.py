from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.common import ErrorResponse, Page, PageInput, PositiveId
from app.schemas.review import ReviewCreate, ReviewRead, ReviewUpdate
from app.services.reviews import ReviewService

router = APIRouter(tags=['Отзывы'])
BookId = Annotated[PositiveId, Path(description='Идентификатор книги')]
ReviewId = Annotated[PositiveId, Path(description='Идентификатор отзыва')]


async def get_review_service(db: DatabaseSession) -> ReviewService:
    return ReviewService(db)


ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]


@router.get(
    path='/books/{book_id}/reviews',
    response_model=Page[ReviewRead],
    summary='Получить отзывы о книге с пагинацией',
    description='Отзывы упорядочены от новых к старым.',
    responses={404: {'model': ErrorResponse}},
)
async def list_reviews(
    book_id: BookId,
    service: ReviewServiceDep,
    pagination: Annotated[PageInput, Query()],
) -> Page[ReviewRead]:
    return await service.list(book_id, pagination)


@router.post(
    path='/books/{book_id}/reviews',
    response_model=ReviewRead,
    status_code=201,
    summary='Оценить книгу и оставить отзыв',
    responses={
        401: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
        409: {'model': ErrorResponse},
    },
)
async def create_review(
    book_id: BookId,
    data: ReviewCreate,
    principal: CurrentUser,
    service: ReviewServiceDep,
) -> ReviewRead:
    return await service.create(book_id, principal.user.id, data)


@router.patch(
    path='/reviews/{review_id}',
    response_model=ReviewRead,
    summary='Изменить отзыв',
    responses={
        401: {'model': ErrorResponse},
        403: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
    },
)
async def update_review(
    review_id: ReviewId,
    data: ReviewUpdate,
    principal: CurrentUser,
    service: ReviewServiceDep,
) -> ReviewRead:
    return await service.update(review_id, principal.user.id, data)


@router.delete(
    path='/reviews/{review_id}',
    status_code=204,
    summary='Удалить отзыв как автор или администратор',
    responses={
        401: {'model': ErrorResponse},
        403: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
    },
)
async def delete_review(
    review_id: ReviewId, principal: CurrentUser, service: ReviewServiceDep
) -> None:
    await service.delete(review_id, principal.user.id, principal.user.role)
