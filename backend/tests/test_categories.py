"""HTTP-контракт категорий на настоящей MySQL и транзакциях запроса."""

from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.db.types import utc_now
from app.enum.user import Role
from app.main import app
from app.models import Book, Category, book_categories
from app.repositories.categories import CategoryRepository


@pytest.fixture
def category_client(api_client: AsyncClient, catalog_admin) -> AsyncClient:
    return api_client


def test_routes_and_query_pagination_are_documented() -> None:
    paths = app.openapi()['paths']
    assert {'get', 'post'} <= set(paths['/api/v1/categories'])
    assert {'get', 'patch', 'delete'} <= set(
        paths['/api/v1/categories/{category_id}']
    )
    operation = paths['/api/v1/categories']['get']
    assert 'requestBody' not in operation
    assert {
        item['name']
        for item in operation['parameters']
        if item['in'] == 'query'
    } == {'page', 'page_size'}


@pytest.mark.mysql
async def test_category_crud(category_client: AsyncClient) -> None:
    response = await category_client.post(
        '/api/v1/categories', json={'name': ' Роман '}
    )
    assert response.status_code == 201
    category = response.json()
    assert category['name'] == 'Роман' and category['id'] > 0
    url = f"/api/v1/categories/{category['id']}"
    assert (await category_client.get(url)).json() == category
    changed = await category_client.patch(url, json={'name': 'Повесть'})
    assert changed.status_code == 200 and changed.json()['name'] == 'Повесть'
    assert (await category_client.patch(url, json={})).json() == changed.json()
    removed = await category_client.delete(url)
    assert removed.status_code == 204 and removed.content == b''
    for response in [
        await category_client.get(url),
        await category_client.patch(url, json={'name': 'Другая'}),
        await category_client.delete(url),
    ]:
        assert response.status_code == 404
        assert response.json()['detail']['code'] == 'category_not_found'


@pytest.mark.mysql
async def test_pagination_counts_records_and_uses_page_offset(
    category_client: AsyncClient, db_connection: AsyncConnection
) -> None:
    names = [f'Категория {number:02}' for number in range(25)]
    await db_connection.execute(
        insert(Category), [{'name': name} for name in names]
    )
    response = await category_client.get(
        '/api/v1/categories?page=2&page_size=20'
    )
    assert response.status_code == 200
    result = response.json()
    assert (
        result['total'] == 25
        and result['page'] == 2
        and result['page_size'] == 20
    )
    assert [item['name'] for item in result['items']] == names[20:]
    first_page = (await category_client.get('/api/v1/categories')).json()
    assert len(first_page['items']) == 20 and first_page['page'] == 1
    empty_page = (
        await category_client.get('/api/v1/categories?page=99')
    ).json()
    assert empty_page['items'] == [] and empty_page['total'] == 25


@pytest.mark.mysql
async def test_empty_catalog(category_client: AsyncClient) -> None:
    assert (await category_client.get('/api/v1/categories')).json() == {
        'items': [],
        'total': 0,
        'page': 1,
        'page_size': 20,
    }


@pytest.mark.mysql
@pytest.mark.parametrize(
    'query',
    [
        'page=0',
        'page=-1',
        'page=2147483648',
        'page_size=0',
        'page_size=101',
        'page_size=abc',
        'unknown=1',
    ],
)
async def test_invalid_pagination_is_rejected(
    category_client: AsyncClient, query: str
) -> None:
    assert (
        await category_client.get('/api/v1/categories?' + query)
    ).status_code == 422


@pytest.mark.mysql
@pytest.mark.parametrize('value', [None, '', '   ', 'А' * 101])
async def test_invalid_names_are_rejected(
    category_client: AsyncClient, value: object
) -> None:
    assert (
        await category_client.post('/api/v1/categories', json={'name': value})
    ).status_code == 422
    category = (
        await category_client.post(
            '/api/v1/categories', json={'name': 'Наука'}
        )
    ).json()
    assert (
        await category_client.patch(
            f"/api/v1/categories/{category['id']}", json={'name': value}
        )
    ).status_code == 422


@pytest.mark.mysql
async def test_missing_or_unknown_fields_are_rejected(
    category_client: AsyncClient,
) -> None:
    assert (
        await category_client.post('/api/v1/categories', json={})
    ).status_code == 422
    assert (
        await category_client.post(
            '/api/v1/categories', json={'name': 'Наука', 'id': 1}
        )
    ).status_code == 422
    assert (
        await category_client.get('/api/v1/categories/0')
    ).status_code == 422
    assert (
        await category_client.get('/api/v1/categories/abc')
    ).status_code == 422


@pytest.mark.mysql
async def test_duplicate_name_and_update_conflict(
    category_client: AsyncClient,
) -> None:
    first = (
        await category_client.post(
            '/api/v1/categories', json={'name': 'Роман'}
        )
    ).json()
    duplicate = await category_client.post(
        '/api/v1/categories', json={'name': 'роман'}
    )
    assert (
        duplicate.status_code == 409
        and duplicate.json()['detail']['code'] == 'category_name_conflict'
    )
    second = (
        await category_client.post(
            '/api/v1/categories', json={'name': 'Наука'}
        )
    ).json()
    url = f"/api/v1/categories/{second['id']}"
    assert (
        await category_client.patch(url, json={'name': first['name']})
    ).status_code == 409
    assert (
        await category_client.patch(url, json={'name': 'Наука'})
    ).status_code == 200
    assert (await category_client.get('/api/v1/categories')).json()[
        'total'
    ] == 2


@pytest.mark.mysql
async def test_database_duplicate_is_mapped_to_conflict(
    category_client: AsyncClient, monkeypatch
) -> None:
    await category_client.post('/api/v1/categories', json={'name': 'Роман'})
    # Имитируем гонку, при которой проверка пропустила готовую запись.
    monkeypatch.setattr(
        CategoryRepository, 'get_by_name', AsyncMock(return_value=None)
    )
    response = await category_client.post(
        '/api/v1/categories', json={'name': 'Роман'}
    )
    assert response.status_code == 409
    assert 'Duplicate entry' not in response.text
    assert (await category_client.get('/api/v1/categories')).json()[
        'total'
    ] == 1


async def add_used_category(
    connection: AsyncConnection, *, archived: bool
) -> int:
    category_id = (
        await connection.execute(insert(Category).values(name='Используемая'))
    ).inserted_primary_key[0]
    book_id = (
        await connection.execute(
            insert(Book).values(
                title='Книга',
                description='Описание',
                deleted_at=utc_now() if archived else None,
            )
        )
    ).inserted_primary_key[0]
    await connection.execute(
        book_categories.insert().values(
            book_id=book_id, category_id=category_id
        )
    )
    return category_id


@pytest.mark.mysql
@pytest.mark.parametrize('archived', [False, True])
async def test_used_category_cannot_be_deleted(
    category_client: AsyncClient,
    db_connection: AsyncConnection,
    archived: bool,
) -> None:
    category_id = await add_used_category(db_connection, archived=archived)
    response = await category_client.delete(
        f'/api/v1/categories/{category_id}'
    )
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'category_in_use'
    )
    assert (
        await category_client.get(f'/api/v1/categories/{category_id}')
    ).status_code == 200
    assert (
        await db_connection.scalar(
            select(func.count()).select_from(book_categories)
        )
        == 1
    )


@pytest.mark.mysql
async def test_foreign_key_race_does_not_remove_book_links(
    category_client: AsyncClient, db_connection: AsyncConnection, monkeypatch
) -> None:
    category_id = await add_used_category(db_connection, archived=True)
    monkeypatch.setattr(
        CategoryRepository, 'is_used', AsyncMock(return_value=False)
    )
    response = await category_client.delete(
        f'/api/v1/categories/{category_id}'
    )
    assert response.status_code == 409
    assert (
        await db_connection.scalar(
            select(func.count()).select_from(book_categories)
        )
        == 1
    )


@pytest.mark.mysql
async def test_regular_user_cannot_write_categories(
    category_client: AsyncClient, catalog_admin
) -> None:
    catalog_admin.user.role = Role.user
    assert (await category_client.get('/api/v1/categories')).status_code == 200
    responses = [
        await category_client.post(
            '/api/v1/categories', json={'name': 'Наука'}
        ),
        await category_client.patch(
            '/api/v1/categories/1', json={'name': 'Наука'}
        ),
        await category_client.delete('/api/v1/categories/1'),
    ]
    assert all(response.status_code == 403 for response in responses)
