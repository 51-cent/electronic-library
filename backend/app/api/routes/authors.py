from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.deps import DatabaseSession, require_catalog_write_access
from app.schemas.author import AuthorCreate, AuthorRead, AuthorUpdate
from app.schemas.common import ErrorResponse, Page, PageInput, PositiveId
from app.services.authors import AuthorService

router = APIRouter(prefix='/authors', tags=['Авторы'])
write_access = [Depends(require_catalog_write_access)]
AuthorId = Annotated[PositiveId, Path(description='Идентификатор автора')]


async def get_author_service(db: DatabaseSession) -> AuthorService:
    return AuthorService(db)


AuthorServiceDep = Annotated[AuthorService, Depends(get_author_service)]


@router.get(
    '',
    response_model=Page[AuthorRead],
    summary='Получить авторов с пагинацией',
)
async def list_authors(
    service: AuthorServiceDep, pagination: Annotated[PageInput, Query()]
) -> Page[AuthorRead]:
    return await service.list(pagination)


@router.get(
    path='/{author_id}',
    response_model=AuthorRead,
    summary='Получить автора',
    responses={404: {'model': ErrorResponse}},
)
async def get_author(
    author_id: AuthorId, service: AuthorServiceDep
) -> AuthorRead:
    return await service.get(author_id)


@router.post(
    path='',
    response_model=AuthorRead,
    status_code=201,
    dependencies=write_access,
    summary='Создать автора',
    responses={401: {'model': ErrorResponse}, 403: {'model': ErrorResponse}},
)
async def create_author(
    data: AuthorCreate, service: AuthorServiceDep
) -> AuthorRead:
    return await service.create(data)


@router.patch(
    path='/{author_id}',
    response_model=AuthorRead,
    dependencies=write_access,
    summary='Изменить автора',
    responses={
        401: {'model': ErrorResponse},
        403: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
    },
)
async def update_author(
    author_id: AuthorId, data: AuthorUpdate, service: AuthorServiceDep
) -> AuthorRead:
    return await service.update(author_id, data)


@router.delete(
    path='/{author_id}',
    status_code=204,
    response_class=Response,
    dependencies=write_access,
    summary='Удалить неиспользуемого автора',
    responses={
        401: {'model': ErrorResponse},
        403: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
        409: {'model': ErrorResponse},
    },
)
async def delete_author(
    author_id: AuthorId, service: AuthorServiceDep
) -> Response:
    await service.delete(author_id)

    return Response(status_code=204)
