"""Владение, статусы и архив в личной библиотеке на MySQL."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import event, func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.security import hash_password
from app.enum.book import ReadingStatus, Status
from app.enum.user import Role
from app.models import (
    Author,
    Book,
    Category,
    User,
    UserBook,
    book_authors,
    book_categories,
)

pytestmark = pytest.mark.mysql
PASSWORD = 'library-password-123'
MISSING_ID = 2147483647


@pytest.fixture(scope='session')
def library_password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
async def library_data(
    db_connection: AsyncConnection, library_password_hash: str
) -> dict:
    users = {}
    for username, role in [
        ('library_reader1', Role.user),
        ('library_reader2', Role.user),
        ('library_admin', Role.admin),
    ]:
        users[username] = (
            await db_connection.execute(
                insert(User).values(
                    username=username,
                    first_name='Читатель',
                    last_name='Тестовый',
                    password=library_password_hash,
                    email=username + '@example.com',
                    role=role,
                )
            )
        ).inserted_primary_key[0]
    author_id = (
        await db_connection.execute(insert(Author).values(full_name='Автор'))
    ).inserted_primary_key[0]
    category_id = (
        await db_connection.execute(insert(Category).values(name='Категория'))
    ).inserted_primary_key[0]
    books = {}
    for name in ['active', 'second', 'unavailable', 'archived']:
        identifier = (
            await db_connection.execute(
                insert(Book).values(
                    title='Книга ' + name,
                    description='Описание книги',
                    content_path='private/' + name + '.pdf',
                    deleted_at=datetime(2026, 1, 1, tzinfo=UTC)
                    if name == 'archived'
                    else None,
                    status=Status.unavailable
                    if name == 'unavailable'
                    else Status.active,
                )
            )
        ).inserted_primary_key[0]
        books[name] = identifier
        await db_connection.execute(
            book_authors.insert().values(
                book_id=identifier, author_id=author_id
            )
        )
        await db_connection.execute(
            book_categories.insert().values(
                book_id=identifier, category_id=category_id
            )
        )
    return {'users': users, 'books': books}


async def authenticate(
    client: AsyncClient, username='library_reader1'
) -> dict:
    response = await client.post(
        '/api/v1/auth/login',
        headers={'Origin': 'http://testserver'},
        data={
            'username': username,
            'password': PASSWORD,
        },
    )
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['access_token']}


@pytest.fixture
async def reader_headers(api_client: AsyncClient, library_data: dict) -> dict:
    return await authenticate(api_client)


def url(data: dict, resource='library', book='active') -> str:
    return f"/api/v1/me/{resource}/{data['books'][book]}"


async def entries(client: AsyncClient, headers: dict) -> list:
    response = await client.get('/api/v1/me/library', headers=headers)
    assert response.status_code == 200
    return response.json()['items']


async def test_favorite_put_is_idempotent_and_history_is_preserved(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    db_connection: AsyncConnection,
) -> None:
    path = url(library_data, 'favorites')
    response = await api_client.put(path, headers=reader_headers)
    assert (
        response.status_code == 201
        and response.headers['cache-control'] == 'no-store'
    )
    first = response.json()
    assert first['user_id'] == library_data['users']['library_reader1']
    assert (
        first['is_favorite']
        and first['reading_status'] == 'planned'
        and first['finished_at'] is None
    )
    assert first['book']['has_content'] and not first['book']['is_archived']
    assert (
        'private/' not in response.text and 'content_path' not in response.text
    )
    repeated = await api_client.put(path, headers=reader_headers)
    assert repeated.status_code == 200 and repeated.json() == first
    finished = (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': 'finished'},
        )
    ).json()
    removed = await api_client.delete(path, headers=reader_headers)
    assert (
        removed.status_code == 204
        and removed.content == b''
        and removed.headers['cache-control'] == 'no-store'
    )
    history = (await entries(api_client, reader_headers))[0]
    assert (
        not history['is_favorite'] and history['reading_status'] == 'finished'
    )
    assert history['finished_at'] == finished['finished_at']
    assert (
        await api_client.get('/api/v1/me/favorites', headers=reader_headers)
    ).json()['total'] == 0
    assert (
        await api_client.delete(path, headers=reader_headers)
    ).status_code == 204
    assert (await entries(api_client, reader_headers))[0] == history
    restored = await api_client.put(path, headers=reader_headers)
    assert restored.status_code == 200 and restored.json()['is_favorite']
    assert restored.json()['finished_at'] == finished['finished_at']
    assert restored.json()['reading_status'] == 'finished'
    assert (
        await db_connection.scalar(select(func.count()).select_from(UserBook))
        == 1
    )


@pytest.mark.parametrize('status', ['planned', 'reading', 'finished'])
async def test_setting_first_status_creates_non_favorite_entry(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    status: str,
) -> None:
    response = await api_client.put(
        url(library_data),
        headers=reader_headers,
        json={'reading_status': status},
    )
    assert response.status_code == 201
    data = response.json()
    assert data['reading_status'] == status and not data['is_favorite']
    assert (data['finished_at'] is not None) == (status == 'finished')
    assert (
        await api_client.get('/api/v1/me/favorites', headers=reader_headers)
    ).json()['items'] == []
    repeated = await api_client.put(
        url(library_data),
        headers=reader_headers,
        json={'reading_status': status},
    )
    assert repeated.status_code == 200 and repeated.json() == data


@pytest.mark.parametrize('before_status', ['planned', 'reading', 'finished'])
@pytest.mark.parametrize('after_status', ['planned', 'reading', 'finished'])
async def test_status_transitions_and_finished_timestamp(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    monkeypatch,
    before_status: str,
    after_status: str,
) -> None:
    first_time = datetime(2026, 11, 25, 10, tzinfo=UTC)
    next_time = first_time + timedelta(days=1)
    monkeypatch.setattr('app.services.library.utc_now', lambda: first_time)
    await api_client.put(
        url(library_data, 'favorites'), headers=reader_headers
    )
    before = (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': before_status},
        )
    ).json()
    monkeypatch.setattr('app.services.library.utc_now', lambda: next_time)
    response = await api_client.put(
        url(library_data),
        headers=reader_headers,
        json={'reading_status': after_status},
    )
    assert response.status_code == 200
    after = response.json()
    assert after['is_favorite'] and after['reading_status'] == after_status
    assert after['created_at'] == before['created_at']
    if before_status == after_status:
        assert after == before
    else:
        assert datetime.fromisoformat(after['updated_at']) == next_time
    if after_status == 'finished':
        expected = first_time if before_status == 'finished' else next_time
        assert datetime.fromisoformat(after['finished_at']) == expected
    else:
        assert after['finished_at'] is None


async def test_returning_to_finished_records_new_date(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    monkeypatch,
) -> None:
    first_time = datetime(2026, 11, 25, 10, tzinfo=UTC)
    next_time = first_time + timedelta(days=1)
    monkeypatch.setattr('app.services.library.utc_now', lambda: first_time)
    first = (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': 'finished'},
        )
    ).json()
    await api_client.put(
        url(library_data),
        headers=reader_headers,
        json={'reading_status': 'reading'},
    )
    monkeypatch.setattr('app.services.library.utc_now', lambda: next_time)
    second = (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': 'finished'},
        )
    ).json()
    assert datetime.fromisoformat(first['finished_at']) == first_time
    assert datetime.fromisoformat(second['finished_at']) == next_time
    assert second['created_at'] == first['created_at']


@pytest.mark.parametrize('book', ['active', 'unavailable', 'archived'])
async def test_deleting_missing_favorite_does_not_create_history(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    db_connection: AsyncConnection,
    book: str,
) -> None:
    assert (
        await api_client.delete(
            url(library_data, 'favorites', book), headers=reader_headers
        )
    ).status_code == 204
    assert (
        await api_client.delete(
            url(library_data, 'favorites', book), headers=reader_headers
        )
    ).status_code == 204
    assert (
        await db_connection.scalar(select(func.count()).select_from(UserBook))
        == 0
    )


async def test_unavailable_book_can_be_tracked(
    api_client: AsyncClient, library_data: dict, reader_headers: dict
) -> None:
    response = await api_client.put(
        url(library_data, 'favorites', 'unavailable'), headers=reader_headers
    )
    assert (
        response.status_code == 201
        and not response.json()['book']['has_content']
    )
    response = await api_client.put(
        url(library_data, book='unavailable'),
        headers=reader_headers,
        json={'reading_status': 'reading'},
    )
    assert (
        response.status_code == 200
        and response.json()['reading_status'] == 'reading'
    )


async def test_archiving_keeps_history_and_allows_unfavoriting(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
) -> None:
    await api_client.put(
        url(library_data, 'favorites'), headers=reader_headers
    )
    before = (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': 'finished'},
        )
    ).json()
    admin = await authenticate(api_client, 'library_admin')
    assert (
        await api_client.delete(
            f"/api/v1/books/{library_data['books']['active']}", headers=admin
        )
    ).status_code == 204
    assert (
        await api_client.get(
            f"/api/v1/books/{library_data['books']['active']}"
        )
    ).status_code == 404
    archived = (await entries(api_client, reader_headers))[0]
    assert (
        archived['book']['is_archived'] and not archived['book']['has_content']
    )
    assert (
        archived['book']['title'] == before['book']['title']
        and archived['finished_at'] == before['finished_at']
    )
    assert (
        await api_client.get('/api/v1/me/favorites', headers=reader_headers)
    ).json()['total'] == 1
    assert (
        await api_client.put(
            url(library_data, 'favorites'), headers=reader_headers
        )
    ).status_code == 404
    assert (
        await api_client.put(
            url(library_data),
            headers=reader_headers,
            json={'reading_status': 'reading'},
        )
    ).status_code == 404
    assert (await entries(api_client, reader_headers))[0] == archived
    assert (
        await api_client.delete(
            url(library_data, 'favorites'), headers=reader_headers
        )
    ).status_code == 204
    history = (await entries(api_client, reader_headers))[0]
    assert (
        not history['is_favorite'] and history['reading_status'] == 'finished'
    )
    assert (
        history['finished_at'] == before['finished_at']
        and history['book']['is_archived']
    )
    other = await authenticate(api_client, 'library_reader2')
    assert (
        await api_client.put(url(library_data, 'favorites'), headers=other)
    ).status_code == 404
    assert (
        await api_client.put(
            url(library_data),
            headers=other,
            json={'reading_status': 'finished'},
        )
    ).status_code == 404
    assert await entries(api_client, other) == []


async def test_users_and_admin_see_only_their_own_rows(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
) -> None:
    own = (
        await api_client.put(
            url(library_data, 'favorites'), headers=reader_headers
        )
    ).json()
    other = await authenticate(api_client, 'library_reader2')
    assert await entries(api_client, other) == []
    assert (
        await api_client.get('/api/v1/me/favorites', headers=other)
    ).json()['total'] == 0
    assert (
        await api_client.delete(url(library_data, 'favorites'), headers=other)
    ).status_code == 204
    assert (await entries(api_client, reader_headers))[0] == own
    second = await api_client.put(
        url(library_data), headers=other, json={'reading_status': 'reading'}
    )
    assert (
        second.status_code == 201
        and second.json()['user_id']
        == library_data['users']['library_reader2']
    )
    assert (
        not second.json()['is_favorite']
        and (await entries(api_client, reader_headers))[0] == own
    )
    admin = await authenticate(api_client, 'library_admin')
    assert await entries(api_client, admin) == []
    for path in ['library', 'favorites']:
        response = await api_client.get(
            '/api/v1/me/' + path,
            headers=admin,
            params={'user_id': own['user_id']},
        )
        assert response.status_code == 422
    response = await api_client.put(
        url(library_data, 'favorites'), headers=admin
    )
    assert (
        response.status_code == 201
        and response.json()['user_id']
        == library_data['users']['library_admin']
    )
    assert (
        len(await entries(api_client, admin)) == 1
        and (await entries(api_client, reader_headers))[0] == own
    )


@pytest.mark.parametrize(
    'body',
    [
        {},
        {'reading_status': None},
        {'reading_status': 'active'},
        {'reading_status': 'FINISHED'},
        {'reading_status': 'finished', 'finished_at': '2026-01-01T00:00:00Z'},
        {'reading_status': 'reading', 'user_id': 1},
        {'reading_status': 'reading', 'book_id': 1},
        {'reading_status': 'planned', 'is_favorite': True},
        {'reading_status': 'planned', 'created_at': '2026-01-01T00:00:00Z'},
    ],
)
async def test_status_body_rejects_client_owned_fields(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    db_connection: AsyncConnection,
    body: dict,
) -> None:
    assert (
        await api_client.put(
            url(library_data), headers=reader_headers, json=body
        )
    ).status_code == 422
    assert (
        await db_connection.scalar(select(func.count()).select_from(UserBook))
        == 0
    )


@pytest.mark.parametrize(
    'method, path',
    [
        ('GET', '/api/v1/me/library'),
        ('GET', '/api/v1/me/favorites'),
        ('PUT', '/api/v1/me/library/1'),
        ('PUT', '/api/v1/me/favorites/1'),
        ('DELETE', '/api/v1/me/favorites/1'),
    ],
)
async def test_all_library_routes_require_bearer(
    api_client: AsyncClient, method: str, path: str
) -> None:
    response = await api_client.request(
        method,
        path,
        json={'reading_status': 'reading'} if 'library/' in path else None,
    )
    assert (
        response.status_code == 401
        and response.headers['www-authenticate'] == 'Bearer'
    )
    assert response.headers['cache-control'] == 'no-store'


@pytest.mark.parametrize('identifier', ['0', '-1', 'abc'])
async def test_invalid_and_unknown_books(
    api_client: AsyncClient,
    library_data: dict,
    reader_headers: dict,
    identifier: str,
) -> None:
    for resource in ('library', 'favorites'):
        response = await api_client.put(
            f'/api/v1/me/{resource}/{identifier}',
            headers=reader_headers,
            json={'reading_status': 'reading'},
        )
        assert response.status_code == 422
        response = await api_client.put(
            f'/api/v1/me/{resource}/{MISSING_ID}',
            headers=reader_headers,
            json={'reading_status': 'reading'},
        )
        assert (
            response.status_code == 404
            and response.json()['detail']['code'] == 'book_not_found'
        )
    assert (
        await api_client.delete(
            f'/api/v1/me/favorites/{identifier}', headers=reader_headers
        )
    ).status_code == 422
    assert (
        await api_client.delete(
            f'/api/v1/me/favorites/{MISSING_ID}', headers=reader_headers
        )
    ).status_code == 404


@pytest.fixture
async def populated_library(
    library_data: dict, db_connection: AsyncConnection
) -> list[dict]:
    result = []
    for number in range(25):
        book_id = (
            await db_connection.execute(
                insert(Book).values(
                    title=f'Личная книга {number:02}',
                    description='Описание',
                )
            )
        ).inserted_primary_key[0]
        status = [
            ReadingStatus.planned,
            ReadingStatus.reading,
            ReadingStatus.finished,
        ][number % 3]
        created = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=number)
        row = {
            'user_id': library_data['users']['library_reader1'],
            'book_id': book_id,
            'reading_status': status,
            'is_favorite': number % 2 == 0,
            'created_at': created,
            'updated_at': created,
            'finished_at': created
            if status == ReadingStatus.finished
            else None,
        }
        await db_connection.execute(insert(UserBook).values(**row))
        result.append(row)
    for row in result[:2]:
        await db_connection.execute(
            insert(UserBook).values(
                **(row | {'user_id': library_data['users']['library_reader2']})
            )
        )
    return list(reversed(result))


async def test_private_pagination_and_favorites(
    api_client: AsyncClient,
    reader_headers: dict,
    populated_library: list[dict],
) -> None:
    result = (
        await api_client.get(
            '/api/v1/me/library?page=2&page_size=20', headers=reader_headers
        )
    ).json()
    assert (
        result['total'] == 25
        and result['page'] == 2
        and result['page_size'] == 20
    )
    assert [item['book_id'] for item in result['items']] == [
        row['book_id'] for row in populated_library[20:]
    ]
    favorites = [row for row in populated_library if row['is_favorite']]
    result = (
        await api_client.get(
            '/api/v1/me/favorites?page=2&page_size=5', headers=reader_headers
        )
    ).json()
    assert result['total'] == 13 and [
        item['book_id'] for item in result['items']
    ] == [row['book_id'] for row in favorites[5:10]]
    result = (
        await api_client.get(
            '/api/v1/me/library?page=99', headers=reader_headers
        )
    ).json()
    assert result['items'] == [] and result['total'] == 25


@pytest.mark.parametrize('status', [None, 'planned', 'reading', 'finished'])
@pytest.mark.parametrize('favorite', [None, True, False])
async def test_library_filters_work_together(
    api_client: AsyncClient,
    reader_headers: dict,
    populated_library: list[dict],
    status: str | None,
    favorite: bool | None,
) -> None:
    params = {}
    if status is not None:
        params['reading_status'] = status
    if favorite is not None:
        params['is_favorite'] = str(favorite).lower()
    expected = [
        row
        for row in populated_library
        if (status is None or row['reading_status'] == status)
        and (favorite is None or row['is_favorite'] == favorite)
    ]
    result = (
        await api_client.get(
            '/api/v1/me/library', headers=reader_headers, params=params
        )
    ).json()
    assert result['total'] == len(expected)
    assert [item['book_id'] for item in result['items']] == [
        row['book_id'] for row in expected[:20]
    ]


@pytest.mark.parametrize(
    'path, query',
    [
        ('library', 'page=0'),
        ('library', 'page=2147483648'),
        ('library', 'page_size=101'),
        ('library', 'reading_status=active'),
        ('library', 'is_favorite=perhaps'),
        ('library', 'user_id=1'),
        ('favorites', 'user_id=1'),
        ('favorites', 'is_favorite=false'),
        ('favorites', 'page_size=0'),
        ('favorites', 'page=2147483648'),
    ],
)
async def test_invalid_private_queries(
    api_client: AsyncClient, reader_headers: dict, path: str, query: str
) -> None:
    assert (
        await api_client.get(
            '/api/v1/me/' + path + '?' + query, headers=reader_headers
        )
    ).status_code == 422


async def test_library_loads_books_without_n_plus_one(
    api_client: AsyncClient,
    reader_headers: dict,
    populated_library: list[dict],
    db_connection: AsyncConnection,
) -> None:
    statements = []

    def capture(
        _connection, _cursor, statement, _parameters, _context, _executemany
    ):
        if statement.lstrip().upper().startswith('SELECT'):
            statements.append(statement)

    event.listen(
        db_connection.sync_connection, 'before_cursor_execute', capture
    )
    try:
        response = await api_client.get(
            '/api/v1/me/library', headers=reader_headers
        )
    finally:
        event.remove(
            db_connection.sync_connection, 'before_cursor_execute', capture
        )
    assert response.status_code == 200 and len(response.json()['items']) == 20
    assert len(statements) <= 5, (
        'Книги и записи личной библиотеки должны загружаться вместе.'
    )
