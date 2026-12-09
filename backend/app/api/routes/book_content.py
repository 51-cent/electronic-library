from collections.abc import AsyncIterator
from contextlib import aclosing
from functools import partial
from typing import Annotated, BinaryIO

from fastapi import APIRouter, Depends, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import StreamingResponse
from python_multipart.multipart import parse_options_header
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from app.api.deps import (
    CurrentUser,
    DatabaseSession,
    SettingsDep,
    require_catalog_write_access,
)
from app.core.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.schemas.book import BookSummary
from app.schemas.common import ErrorResponse, PositiveId
from app.services.book_content import BookContentService
from app.storage.pdf import PDF_CHUNK_SIZE

router = APIRouter(prefix='/books', tags=['Чтение'])
BookId = Annotated[PositiveId, Path(description='Идентификатор книги')]
AdminAccess = Annotated[None, Depends(require_catalog_write_access)]
MULTIPART_OVERHEAD = 64 * 1024


async def get_content_service(
    db: DatabaseSession,
    settings: SettingsDep,
) -> BookContentService:
    return BookContentService(db, settings)


ContentServiceDep = Annotated[BookContentService, Depends(get_content_service)]


async def _limited_body(request: Request, limit: int) -> AsyncIterator[bytes]:
    size = 0
    async with aclosing(request.stream()) as chunks:
        async for chunk in chunks:
            size += len(chunk)

            if size > limit:
                raise PayloadTooLargeError(
                    'upload_body_too_large',
                    'Размер запроса превышает лимит загрузки PDF.',
                )

            yield chunk


async def _pdf_upload(
    request: Request, settings: SettingsDep, _admin: AdminAccess
) -> AsyncIterator[UploadFile]:
    if (
        parse_options_header(request.headers.get('content-type'))[0].lower()
        != b'multipart/form-data'
    ):
        raise UnsupportedMediaTypeError(
            'multipart_required', 'Ожидается запрос multipart/form-data.'
        )

    body_limit = settings.pdf_max_bytes + MULTIPART_OVERHEAD
    declared_length = request.headers.get('content-length')

    if declared_length is not None:
        try:
            length = int(declared_length)
        except ValueError:
            raise BadRequestError(
                'invalid_content_length', 'Некорректный размер запроса.'
            ) from None

        if length < 0:
            raise BadRequestError(
                'invalid_content_length', 'Некорректный размер запроса.'
            )
        if length > body_limit:
            raise PayloadTooLargeError(
                'upload_body_too_large',
                'Размер запроса превышает лимит загрузки PDF.',
            )

    try:
        async with aclosing(_limited_body(request, body_limit)) as stream:
            form = await MultiPartParser(
                request.headers, stream, max_files=1, max_fields=0
            ).parse()
    except MultiPartException:
        raise BadRequestError(
            'invalid_multipart', 'Форма загрузки должна содержать один файл.'
        ) from None

    try:
        upload = form.get('file')

        if not isinstance(upload, UploadFile):
            raise RequestValidationError(
                [
                    {
                        'type': 'missing',
                        'loc': ('body', 'file'),
                        'msg': 'Требуется поле file.',
                    }
                ]
            )
        if upload.size is not None and upload.size > settings.pdf_max_bytes:
            raise PayloadTooLargeError(
                'pdf_too_large',
                f'Размер PDF ограничен {settings.pdf_max_bytes} байтами.',
            )
        if (
            parse_options_header(upload.content_type)[0].lower()
            != b'application/pdf'
        ):
            raise UnsupportedMediaTypeError(
                'invalid_pdf_type', 'Тип файла должен быть application/pdf.'
            )

        yield upload
    finally:
        await form.close()


async def _open_pdf(
    book_id: BookId,
    _principal: CurrentUser,
    service: ContentServiceDep,
) -> AsyncIterator[tuple[BinaryIO, int]]:
    async with service.open_content(book_id) as pdf:
        yield pdf


@router.put(
    path='/{book_id}/content',
    response_model=BookSummary,
    summary='Загрузить или заменить PDF книги',
    description=(
        'Один файл в поле file. Размер по умолчанию ограничен 20 МиБ. '
        'Требуется роль администратора.'
    ),
    openapi_extra={
        'requestBody': {
            'required': True,
            'content': {
                'multipart/form-data': {
                    'schema': {
                        'type': 'object',
                        'required': ['file'],
                        'properties': {
                            'file': {'type': 'string', 'format': 'binary'}
                        },
                    },
                    'encoding': {'file': {'contentType': 'application/pdf'}},
                },
            },
        },
    },
    responses={
        code: {'model': ErrorResponse}
        for code in (400, 401, 403, 404, 413, 415, 500)
    },
)
async def upload_book_content(
    book_id: BookId,
    upload: Annotated[UploadFile, Depends(_pdf_upload)],
    service: ContentServiceDep,
) -> BookSummary:
    return await service.replace(book_id, upload.file)


@router.get(
    path='/{book_id}/content',
    response_class=StreamingResponse,
    summary='Получить PDF для чтения',
    responses={
        200: {
            'content': {
                'application/pdf': {
                    'schema': {'type': 'string', 'format': 'binary'}
                }
            }
        },
        401: {'model': ErrorResponse},
        404: {'model': ErrorResponse},
        500: {'model': ErrorResponse},
    },
)
async def read_book_content(
    book_id: BookId,
    pdf: Annotated[tuple[BinaryIO, int], Depends(_open_pdf)],
) -> StreamingResponse:
    file, size = pdf
    chunks = iter(partial(file.read, PDF_CHUNK_SIZE), b'')

    return StreamingResponse(
        chunks,
        media_type='application/pdf',
        headers={
            'Content-Disposition': f'inline; filename="book-{book_id}.pdf"',
            'Content-Length': str(size),
            'Cache-Control': 'private, no-store',
            'X-Content-Type-Options': 'nosniff',
        },
    )
