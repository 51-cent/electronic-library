from collections.abc import AsyncIterator, Iterator
from io import BytesIO
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import event, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.exceptions import PayloadTooLargeError
from app.core.security import hash_password
from app.enum.book import Status
from app.enum.user import Role
from app.main import app
from app.models import Book, User, UserBook
from app.services.book_content import BookContentService
from app.storage.pdf import PDF_KEY, PdfStorage

PASSWORD = 'pdf-test-password'


def make_pdf(label: bytes) -> bytes:
    stream = b'BT /F1 12 Tf 20 100 Td (' + label + b') Tj ET'
    objects = [
        b'<< /Type /Catalog /Pages 2 0 R >>',
        b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] '
        b'/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
        b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
        f'<< /Length {len(stream)} >>\nstream\n'.encode()
        + stream
        + b'\nendstream',
    ]
    pdf = bytearray(b'%PDF-1.7\n')
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f'{number} 0 obj\n'.encode() + body + b'\nendobj\n')
    xref_position = len(pdf)
    pdf.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets:
        pdf.extend(f'{offset:010d} 00000 n \n'.encode())
    pdf.extend(
        (
            'trailer\n<< /Size 6 /Root 1 0 R >>\n'
            f'startxref\n{xref_position}\n%%EOF\n'
        ).encode()
    )
    return bytes(pdf)


PDF = make_pdf(b'Test PDF')
NEW_PDF = make_pdf(b'Updated PDF')


def test_openapi_has_multipart_upload_and_binary_response() -> None:
    routes = app.openapi()['paths']['/api/v1/books/{book_id}/content']
    upload = routes['put']['requestBody']['content']['multipart/form-data'][
        'schema'
    ]
    assert (
        upload['required'] == ['file']
        and upload['properties']['file']['format'] == 'binary'
    )
    download = routes['get']['responses']['200']['content']['application/pdf'][
        'schema'
    ]
    assert download == {'type': 'string', 'format': 'binary'}
    assert {'413', '415'} <= routes['put']['responses'].keys()
    for method in ('put', 'get'):
        assert routes[method]['security'] == [{'OAuth2PasswordBearer': []}]


def test_storage_cleans_partial_file_when_chunk_limit_is_exceeded(
    tmp_path: Path,
) -> None:
    storage = PdfStorage(tmp_path)
    with pytest.raises(PayloadTooLargeError):
        storage.save(BytesIO(PDF), max_bytes=len(PDF) - 1)
    assert list(tmp_path.iterdir()) == []


def test_storage_confines_both_reads_and_deletions(tmp_path: Path) -> None:
    example = tmp_path / 'outside.pdf'
    example.write_bytes(PDF)
    storage = PdfStorage(tmp_path / 'media')
    storage.root.mkdir()

    for key in ('../outside.pdf', str(example), 'C:\\outside.pdf'):
        with pytest.raises(FileNotFoundError):
            storage.open(key)
        storage.remove(key)
    assert example.read_bytes() == PDF


@pytest.fixture(scope='session')
def pdf_password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
async def content_book_id(
    db_connection: AsyncConnection, pdf_password_hash: str
) -> int:
    await db_connection.execute(
        insert(User),
        [
            {
                'username': username,
                'first_name': 'Имя',
                'last_name': 'Фамилия',
                'email': f'{username}@example.com',
                'password': pdf_password_hash,
                'role': role,
            }
            for username, role in [
                ('pdf_admin', Role.admin),
                ('pdf_reader', Role.user),
            ]
        ],
    )
    return (
        await db_connection.execute(
            insert(Book).values(
                title='Книга для проверки PDF',
                description='Описание',
            )
        )
    ).inserted_primary_key[0]


@pytest.fixture
def media_settings(
    api_client: AsyncClient, auth_settings: Settings, tmp_path: Path
) -> Iterator[Settings]:
    settings = auth_settings.model_copy(
        update={
            'media_root': tmp_path / 'media',
            'pdf_max_bytes': len(NEW_PDF),
        }
    )
    app.dependency_overrides[get_settings] = lambda: settings
    yield settings


async def authenticate(client: AsyncClient, username: str) -> dict[str, str]:
    response = await client.post(
        '/api/v1/auth/login',
        headers={'Origin': 'http://testserver'},
        data={
            'username': username,
            'password': PASSWORD,
        },
    )
    assert response.status_code == 200
    return {'Authorization': f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def admin_headers(
    api_client: AsyncClient, content_book_id: int
) -> dict[str, str]:
    return await authenticate(api_client, 'pdf_admin')


def content_url(book_id: int) -> str:
    return f'/api/v1/books/{book_id}/content'


async def upload(
    client: AsyncClient,
    book_id: int,
    headers: dict[str, str],
    data: bytes = PDF,
):
    return await client.put(
        content_url(book_id),
        headers=headers,
        files={'file': ('manual.pdf', data, 'application/pdf')},
    )


async def stored_key(
    db_connection: AsyncConnection, book_id: int
) -> str | None:
    return await db_connection.scalar(
        select(Book.content_path).where(Book.id == book_id)
    )


@pytest.mark.mysql
async def test_upload_read_and_replace(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    media_settings: Settings,
    content_book_id: int,
    admin_headers: dict,
) -> None:
    book_id = content_book_id
    reader = await authenticate(api_client, 'pdf_reader')
    initial = await api_client.get(content_url(book_id), headers=reader)
    assert (
        initial.status_code == 404
        and initial.json()['detail']['code'] == 'book_content_not_found'
    )

    creation = await api_client.put(
        content_url(book_id),
        headers=admin_headers,
        files={
            'file': ('../outside.pdf', PDF, 'application/pdf'),
        },
    )
    assert creation.status_code == 200 and creation.json()['has_content']
    old_key = await stored_key(db_connection, book_id)
    assert old_key is not None and PDF_KEY.fullmatch(old_key)
    assert (media_settings.media_root / old_key).read_bytes() == PDF
    assert not (media_settings.media_root.parent / 'outside.pdf').exists()
    assert (
        'content_path' not in creation.json() and old_key not in creation.text
    )
    card = await api_client.get(f'/api/v1/books/{book_id}')
    assert card.json()['has_content'] and old_key not in card.text

    read = await api_client.get(content_url(book_id), headers=reader)
    assert read.status_code == 200 and read.content == PDF
    assert read.headers['content-type'] == 'application/pdf'
    assert (
        read.headers['content-disposition']
        == f'inline; filename="book-{book_id}.pdf"'
    )
    assert read.headers['content-length'] == str(len(PDF))
    assert read.headers['cache-control'] == 'private, no-store'
    assert (
        await db_connection.scalar(select(func.count()).select_from(UserBook))
        == 0
    )

    replacement = await upload(api_client, book_id, admin_headers, NEW_PDF)
    assert replacement.status_code == 200 and replacement.json()['has_content']
    new_key = await stored_key(db_connection, book_id)
    assert new_key != old_key
    assert {path.name for path in media_settings.media_root.iterdir()} == {
        new_key
    }
    assert (
        await api_client.get(content_url(book_id), headers=reader)
    ).content == NEW_PDF


@pytest.mark.mysql
async def test_access_controls_are_checked_before_processing_upload(
    api_client: AsyncClient,
    media_settings: Settings,
    content_book_id: int,
) -> None:
    path = content_url(content_book_id)
    assert (await api_client.get(path)).status_code == 401
    assert (await api_client.put(path, json={})).status_code == 401
    reader = await authenticate(api_client, 'pdf_reader')
    assert (
        await api_client.put(path, headers=reader, json={})
    ).status_code == 403
    assert not media_settings.media_root.exists()


@pytest.mark.mysql
@pytest.mark.parametrize(
    'variant',
    [
        'mime',
        'signature',
        'empty',
        'oversized',
        'form',
        'missing_part',
        'extra_file',
    ],
)
async def test_invalid_upload_preserves_existing_pdf(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    media_settings: Settings,
    content_book_id: int,
    admin_headers: dict,
    variant: str,
) -> None:
    book_id = content_book_id
    assert (
        await upload(api_client, book_id, admin_headers)
    ).status_code == 200
    old_key = await stored_key(db_connection, book_id)
    if variant == 'form':
        response = await api_client.put(
            content_url(book_id), headers=admin_headers, json={}
        )
        expected = 415
    elif variant == 'extra_file':
        response = await api_client.put(
            content_url(book_id),
            headers=admin_headers,
            files=[
                ('file', ('first.pdf', PDF, 'application/pdf')),
                ('file', ('second.pdf', PDF, 'application/pdf')),
            ],
        )
        expected = 400
    else:
        data, mime = {
            'mime': (PDF, 'text/plain'),
            'signature': (b'not a PDF', 'application/pdf'),
            'empty': (b'', 'application/pdf'),
            'oversized': (NEW_PDF + b'x', 'application/pdf'),
            'missing_part': (PDF, 'application/pdf'),
        }[variant]
        field = 'wrong_name' if variant == 'missing_part' else 'file'
        response = await api_client.put(
            content_url(book_id),
            headers=admin_headers,
            files={field: ('file.pdf', data, mime)},
        )
        expected = {'oversized': 413, 'missing_part': 422}.get(variant, 415)
    assert response.status_code == expected
    assert await stored_key(db_connection, book_id) == old_key
    assert {path.name for path in media_settings.media_root.iterdir()} == {
        old_key
    }
    assert (media_settings.media_root / old_key).read_bytes() == PDF


@pytest.mark.mysql
@pytest.mark.parametrize('chunked', [False, True])
async def test_multipart_body_limit_runs_before_storage(
    api_client: AsyncClient,
    media_settings: Settings,
    content_book_id: int,
    admin_headers: dict,
    chunked: bool,
) -> None:
    head = (
        b'--book-pdf\r\n'
        b'Content-Disposition: form-data; name="file"; '
        b'filename="sample.pdf"\r\n'
        b'Content-Type: application/pdf\r\n\r\n'
    )
    body = head + PDF + b' ' * (128 * 1024) + b'\r\n--book-pdf--\r\n'

    async def stream_body() -> AsyncIterator[bytes]:
        yield body[:4096]
        yield body[4096:]

    request = api_client.build_request(
        'PUT',
        content_url(content_book_id),
        headers=admin_headers
        | {'Content-Type': 'multipart/form-data; boundary=book-pdf'},
        content=stream_body() if chunked else body,
    )
    if chunked:
        assert 'Content-Length' not in request.headers
    response = await api_client.send(request)
    assert (
        response.status_code == 413
        and response.json()['detail']['code'] == 'upload_body_too_large'
    )
    assert not media_settings.media_root.exists()


@pytest.mark.mysql
async def test_inaccessible_books_and_missing_files_return_404(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    media_settings: Settings,
    content_book_id: int,
    admin_headers: dict,
) -> None:
    book_id = content_book_id
    missing = 2147483647
    assert (
        await api_client.get(content_url(missing), headers=admin_headers)
    ).status_code == 404
    assert (
        await upload(api_client, missing, admin_headers)
    ).status_code == 404
    assert list(media_settings.media_root.iterdir()) == []
    await db_connection.execute(
        update(Book)
        .where(Book.id == book_id)
        .values(status=Status.unavailable)
    )

    uploaded = await upload(api_client, book_id, admin_headers)
    assert uploaded.status_code == 200 and not uploaded.json()['has_content']
    key = await stored_key(db_connection, book_id)
    assert (
        await api_client.get(content_url(book_id), headers=admin_headers)
    ).status_code == 404
    await db_connection.execute(
        update(Book).where(Book.id == book_id).values(status=Status.active)
    )
    assert (
        await api_client.get(content_url(book_id), headers=admin_headers)
    ).status_code == 200

    assert (
        await api_client.delete(
            f'/api/v1/books/{book_id}', headers=admin_headers
        )
    ).status_code == 204
    assert (
        await api_client.get(content_url(book_id), headers=admin_headers)
    ).status_code == 404
    assert (
        await upload(api_client, book_id, admin_headers, NEW_PDF)
    ).status_code == 404
    assert {path.name for path in media_settings.media_root.iterdir()} == {key}
    await db_connection.execute(
        update(Book).where(Book.id == book_id).values(deleted_at=None)
    )
    (media_settings.media_root / key).unlink()
    assert (
        await api_client.get(content_url(book_id), headers=admin_headers)
    ).status_code == 404


@pytest.mark.mysql
async def test_rollback_removes_new_file_and_keeps_old_file(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    media_settings: Settings,
    content_book_id: int,
    admin_headers: dict,
) -> None:
    assert (
        await upload(api_client, content_book_id, admin_headers)
    ).status_code == 200
    old_key = await stored_key(db_connection, content_book_id)

    def fail_commit(_session: Session) -> None:
        assert len(list(media_settings.media_root.iterdir())) == 2
        raise RuntimeError('Проверка отката транзакции.')

    async with AsyncSession(
        bind=db_connection,
        expire_on_commit=False,
        join_transaction_mode='create_savepoint',
    ) as db:
        event.listen(db.sync_session, 'before_commit', fail_commit)
        with pytest.raises(RuntimeError, match='Проверка отката'):
            await BookContentService(db, media_settings).replace(
                content_book_id, BytesIO(NEW_PDF)
            )

    assert await stored_key(db_connection, content_book_id) == old_key
    assert {path.name for path in media_settings.media_root.iterdir()} == {
        old_key
    }
    assert (
        await api_client.get(
            content_url(content_book_id), headers=admin_headers
        )
    ).content == PDF


@pytest.mark.mysql
@pytest.mark.usefixtures('command_database')
async def test_open_download_survives_replacement_on_another_connection(
    async_engine: AsyncEngine,
    auth_settings: Settings,
    tmp_path: Path,
) -> None:
    settings = auth_settings.model_copy(update={'media_root': tmp_path})
    async with async_engine.begin() as connection:
        book_id = (
            await connection.execute(
                insert(Book).values(
                    title='Проверка параллельного чтения',
                    description='Описание',
                )
            )
        ).inserted_primary_key[0]

    async with (
        AsyncSession(async_engine) as reader,
        AsyncSession(async_engine) as writer,
    ):
        reading = BookContentService(reader, settings)
        writing = BookContentService(writer, settings)
        await writing.replace(book_id, BytesIO(PDF))
        (old_path,) = tmp_path.iterdir()

        async with reading.open_content(book_id) as (old_file, size):
            assert not reader.in_transaction()
            assert size == len(PDF) and old_file.read(8) == PDF[:8]
            await writing.replace(book_id, BytesIO(NEW_PDF))
            assert not old_path.exists()
            assert old_file.read() == PDF[8:]
        assert old_file.closed

        async with reading.open_content(book_id) as (new_file, size):
            assert size == len(NEW_PDF) and new_file.read() == NEW_PDF
