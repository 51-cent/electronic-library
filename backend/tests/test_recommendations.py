import pytest
from httpx import AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.security import hash_password
from app.db.types import utc_now
from app.enum.book import ReadingStatus, Status
from app.main import app
from app.models import (
    Author,
    Book,
    Category,
    Review,
    User,
    UserBook,
    book_authors,
    book_categories,
)

URL = '/api/v1/me/recommendations'
PASSWORD = 'recommendations-test-password'


def test_openapi_defines_private_top_list() -> None:
    operation = app.openapi()['paths'][URL]['get']
    assert operation['security'] == [{'OAuth2PasswordBearer': []}]
    assert 'requestBody' not in operation
    (parameter,) = operation['parameters']
    assert parameter['in'] == 'query' and parameter['name'] == 'limit'
    assert (
        parameter['schema']['default'] == 10
        and parameter['schema']['maximum'] == 50
    )


@pytest.fixture(scope='session')
def reader_password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
async def readers(
    db_connection: AsyncConnection, reader_password_hash: str
) -> dict[str, int]:
    return {
        name: (
            await db_connection.execute(
                insert(User).values(
                    username=name,
                    first_name='Читатель',
                    last_name='Тестовый',
                    email=f'{name}@example.com',
                    password=reader_password_hash,
                )
            )
        ).inserted_primary_key[0]
        for name in ('python_reader', 'poetry_reader')
    }


async def login(client: AsyncClient, username: str) -> dict[str, str]:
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
async def books(db_connection: AsyncConnection) -> dict[str, int]:
    ids = {}
    for key, title, description in [
        ('python', 'Python API', 'Асинхронный сервер'),
        ('author_match', 'Базы данных', 'Таблицы связи'),
        ('category_match', 'Контейнеры', 'Образы проверка'),
        ('poetry', 'Стихи', 'Поэзия лирика'),
        ('poetry_match', 'Стихи серебряного века', 'Лирика поэзия'),
        ('reading', 'Python API', 'Асинхронный сервер'),
        ('archived', 'Python API', 'Асинхронный сервер'),
        ('unavailable', 'Python API', 'Асинхронный сервер'),
    ]:
        ids[key] = (
            await db_connection.execute(
                insert(Book).values(
                    title=title,
                    description=description,
                    status=Status.unavailable
                    if key == 'unavailable'
                    else Status.active,
                    deleted_at=utc_now() if key == 'archived' else None,
                )
            )
        ).inserted_primary_key[0]
    author_id = (
        await db_connection.execute(
            insert(Author).values(full_name='Светлана Белова')
        )
    ).inserted_primary_key[0]
    category_id = (
        await db_connection.execute(insert(Category).values(name='Разработка'))
    ).inserted_primary_key[0]
    await db_connection.execute(
        book_authors.insert(),
        [
            {'book_id': ids[key], 'author_id': author_id}
            for key in ('python', 'author_match')
        ],
    )
    await db_connection.execute(
        book_categories.insert(),
        [
            {'book_id': ids[key], 'category_id': category_id}
            for key in ('python', 'category_match')
        ],
    )
    return ids


@pytest.mark.mysql
async def test_reading_history_changes_ranking_and_stays_private(
    api_client: AsyncClient,
    readers: dict[str, int],
    books: dict[str, int],
) -> None:
    python = await login(api_client, 'python_reader')
    poetry = await login(api_client, 'poetry_reader')

    initial = (
        await api_client.get(URL, headers=python, params={'limit': 1})
    ).json()
    assert initial[0]['reason_type'] == 'new'
    for headers, key, status in [
        (python, 'python', 'finished'),
        (poetry, 'poetry', 'finished'),
        (python, 'reading', 'reading'),
        (python, 'author_match', 'planned'),
    ]:
        response = await api_client.put(
            f'/api/v1/me/library/{books[key]}',
            headers=headers,
            json={'reading_status': status},
        )
        assert response.status_code == 201

    response = await api_client.get(URL, headers=python, params={'limit': 50})
    assert (
        response.status_code == 200
        and response.headers['cache-control'] == 'private, no-store'
    )
    recommendations = response.json()
    assert {item['book']['id'] for item in recommendations} == {
        books[key]
        for key in ('author_match', 'category_match', 'poetry', 'poetry_match')
    }
    personalized = [
        item
        for item in recommendations
        if item['reason_type'] == 'similar_to_read'
    ]
    assert {item['book']['id'] for item in personalized} == {
        books['author_match'],
        books['category_match'],
    }
    assert all(0 < item['similarity'] <= 1 for item in personalized)
    assert all(not item['book']['has_content'] for item in personalized)

    result = (
        await api_client.get(URL, headers=poetry, params={'limit': 1})
    ).json()
    (row,) = result
    assert (
        row['book']['id'] == books['poetry_match']
        and row['reason_type'] == 'similar_to_read'
    )
    assert (
        await api_client.get(
            URL, headers=python, params={'user_id': readers['poetry_reader']}
        )
    ).status_code == 422


@pytest.mark.mysql
async def test_fallback_uses_ratings_and_excludes_unavailable_books(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    readers: dict[str, int],
    books: dict[str, int],
) -> None:
    user_id = readers['python_reader']
    await db_connection.execute(
        insert(UserBook),
        [
            {
                'user_id': user_id,
                'book_id': books[key],
                'reading_status': ReadingStatus.finished,
                'finished_at': utc_now(),
            }
            for key in ('archived', 'unavailable')
        ],
    )
    for key in ('python', 'archived', 'unavailable'):
        await db_connection.execute(
            insert(Review).values(
                user_id=user_id, book_id=books[key], rating=5
            )
        )

    headers = await login(api_client, 'python_reader')
    response = await api_client.get(URL, headers=headers, params={'limit': 2})
    assert response.status_code == 200
    popular, latest = response.json()
    assert (popular['book']['id'], popular['reason_type']) == (
        books['python'],
        'popular',
    )
    assert (
        popular['ratings_count'] == 1
        and popular['average_rating'] == 5
        and popular['similarity'] is None
    )
    assert (
        latest['book']['id'] == books['reading']
        and latest['reason_type'] == 'new'
    )


@pytest.mark.mysql
async def test_empty_catalog_requires_login_and_checks_limit(
    api_client: AsyncClient, readers: dict[str, int]
) -> None:
    assert (await api_client.get(URL)).status_code == 401
    headers = await login(api_client, 'python_reader')
    assert (await api_client.get(URL, headers=headers)).json() == []
    for limit in (0, 51, 'many'):
        assert (
            await api_client.get(URL, headers=headers, params={'limit': limit})
        ).status_code == 422
