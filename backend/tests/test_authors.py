"""CRUD авторов, повторы имён и связи с архивными книгами."""

from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.types import utc_now
from app.enum.user import Role
from app.models import Author, Book, book_authors
from app.repositories.authors import AuthorRepository

pytestmark = [pytest.mark.mysql, pytest.mark.usefixtures('catalog_admin')]


async def test_author_crud_and_nullable_patch(api_client: AsyncClient) -> None:
    response = await api_client.post(
        '/api/v1/authors',
        json={
            'full_name': ' Анна Петрова ',
            'birth_year': 1980,
            'biography': 'Биография',
        },
    )
    assert response.status_code == 201
    author = response.json()
    assert author['full_name'] == 'Анна Петрова'
    url = f"/api/v1/authors/{author['id']}"
    assert (await api_client.get(url)).json() == author
    response = await api_client.patch(
        url,
        json={
            'full_name': 'Анна Иванова',
            'birth_year': None,
            'biography': None,
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated == {
        'id': author['id'],
        'full_name': 'Анна Иванова',
        'birth_year': None,
        'biography': None,
    }
    assert (await api_client.patch(url, json={})).json() == updated
    response = await api_client.delete(url)
    assert response.status_code == 204 and response.content == b''
    assert (await api_client.get(url)).status_code == 404
    assert (
        await api_client.patch(url, json={'biography': 'Другая'})
    ).status_code == 404
    assert (await api_client.delete(url)).status_code == 404


async def test_authors_with_the_same_name_are_allowed(
    api_client: AsyncClient,
) -> None:
    first = await api_client.post(
        '/api/v1/authors', json={'full_name': 'Иван Иванов'}
    )
    second = await api_client.post(
        '/api/v1/authors', json={'full_name': 'Иван Иванов'}
    )
    assert first.status_code == second.status_code == 201
    assert first.json()['id'] != second.json()['id']
    assert (await api_client.get('/api/v1/authors')).json()['total'] == 2


async def test_author_pagination(
    api_client: AsyncClient, db_connection: AsyncConnection
) -> None:
    assert (await api_client.get('/api/v1/authors')).json() == {
        'items': [],
        'total': 0,
        'page': 1,
        'page_size': 20,
    }
    names = [f'Автор {number:02}' for number in range(25)]
    await db_connection.execute(
        insert(Author), [{'full_name': name} for name in names]
    )
    result = (
        await api_client.get(
            '/api/v1/authors', params={'page': 2, 'page_size': 20}
        )
    ).json()
    assert (
        result['total'] == 25
        and [item['full_name'] for item in result['items']] == names[20:]
    )
    assert (await api_client.get('/api/v1/authors?page=99')).json()[
        'items'
    ] == []


@pytest.mark.parametrize(
    'data',
    [
        {},
        {'full_name': ''},
        {'full_name': ' '},
        {'full_name': 'Я' * 257},
        {'full_name': 'Автор', 'birth_year': 0},
        {'full_name': 'Автор', 'birth_year': 10000},
        {'full_name': 'Автор', 'birth_year': True},
        {'full_name': 'Автор', 'id': 10},
    ],
)
async def test_invalid_author_create(
    api_client: AsyncClient, data: dict
) -> None:
    assert (
        await api_client.post('/api/v1/authors', json=data)
    ).status_code == 422


@pytest.mark.parametrize(
    'data',
    [
        {'full_name': None},
        {'full_name': ''},
        {'birth_year': 0},
        {'birth_year': '1900'},
        {'biography': 'Я' * 10001},
        {'id': 1},
    ],
)
async def test_invalid_author_patch(
    api_client: AsyncClient, data: dict
) -> None:
    author = (
        await api_client.post('/api/v1/authors', json={'full_name': 'Автор'})
    ).json()
    assert (
        await api_client.patch(f"/api/v1/authors/{author['id']}", json=data)
    ).status_code == 422


@pytest.mark.parametrize(
    'query',
    [
        'page=0',
        'page=18446744073709551618&page_size=1',
        'page_size=0',
        'page_size=101',
        'unknown=1',
    ],
)
async def test_invalid_author_query(
    api_client: AsyncClient, query: str
) -> None:
    assert (
        await api_client.get('/api/v1/authors?' + query)
    ).status_code == 422
    assert (await api_client.get('/api/v1/authors/0')).status_code == 422


@pytest.mark.parametrize('archived', [False, True])
@pytest.mark.parametrize('skip_precheck', [False, True])
async def test_used_author_cannot_be_deleted(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    monkeypatch,
    archived: bool,
    skip_precheck: bool,
) -> None:
    author_id = (
        await db_connection.execute(
            insert(Author).values(full_name='Автор книги')
        )
    ).inserted_primary_key[0]
    book_id = (
        await db_connection.execute(
            insert(Book).values(
                title='Книга',
                description='Описание',
                deleted_at=utc_now() if archived else None,
            )
        )
    ).inserted_primary_key[0]
    await db_connection.execute(
        book_authors.insert().values(book_id=book_id, author_id=author_id)
    )
    if skip_precheck:
        monkeypatch.setattr(
            AuthorRepository, 'is_used', AsyncMock(return_value=False)
        )
    response = await api_client.delete(f'/api/v1/authors/{author_id}')
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'author_in_use'
    )
    assert (
        await db_connection.scalar(
            select(func.count()).select_from(book_authors)
        )
        == 1
    )
    assert (
        await api_client.get(f'/api/v1/authors/{author_id}')
    ).status_code == 200


async def test_author_requires_admin_role(
    api_client: AsyncClient, catalog_admin
) -> None:
    catalog_admin.user.role = Role.user
    assert (await api_client.get('/api/v1/authors')).status_code == 200
    assert (
        await api_client.post('/api/v1/authors', json={'full_name': 'Автор'})
    ).status_code == 403
    assert (
        await api_client.patch('/api/v1/authors/1', json={})
    ).status_code == 403
    assert (await api_client.delete('/api/v1/authors/1')).status_code == 403
