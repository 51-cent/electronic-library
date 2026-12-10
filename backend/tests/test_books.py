"""Каталог на MySQL, связи, фильтры, рейтинг, архив и откат записи."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from httpx import AsyncClient
from sqlalchemy import event, func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from app.enum.book import Status
from app.enum.user import Role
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
from app.services.books import BookService

pytestmark = [pytest.mark.mysql, pytest.mark.usefixtures('catalog_admin')]
MISSING_ID = 2147483647


@pytest.fixture
async def catalog_data(db_connection: AsyncConnection) -> dict:
    authors = [
        (
            await db_connection.execute(insert(Author).values(full_name=name))
        ).inserted_primary_key[0]
        for name in ['Анна Петрова', 'Иван Сидоров', 'Мария Иванова']
    ]
    categories = [
        (
            await db_connection.execute(insert(Category).values(name=name))
        ).inserted_primary_key[0]
        for name in ['Программирование', 'Наука', 'Роман']
    ]
    values = [
        ('python', 'Python с нуля', 2020, [0, 1], [0, 1]),
        ('second', 'Алгоритмы Python', 2022, [0], [0]),
        ('science', 'История открытия', 2018, [1], [1]),
        ('unavailable', 'Роман о библиотеке', None, [2], [2]),
        ('archived', 'Архивный Python', 2021, [0], [0]),
        ('literal', '100% знаний_сразу', 2024, [2], [1]),
    ]
    books = {}
    for day, (key, title, year, author_indexes, category_indexes) in enumerate(
        values, start=1
    ):
        created = datetime(2026, 1, day, tzinfo=UTC)
        identifier = (
            await db_connection.execute(
                insert(Book).values(
                    title=title,
                    description='Описание',
                    publication_year=year,
                    created_at=created,
                    updated_at=created,
                    deleted_at=created if key == 'archived' else None,
                    status=Status.unavailable
                    if key == 'unavailable'
                    else Status.active,
                    content_path=f'private/{key}.pdf'
                    if key in ('python', 'unavailable', 'archived')
                    else None,
                    isbn='9785171183660'
                    if key == 'python'
                    else ('9780132350884' if key == 'archived' else None),
                )
            )
        ).inserted_primary_key[0]
        books[key] = identifier
        await db_connection.execute(
            book_authors.insert(),
            [
                {'book_id': identifier, 'author_id': authors[index]}
                for index in author_indexes
            ],
        )
        await db_connection.execute(
            book_categories.insert(),
            [
                {'book_id': identifier, 'category_id': categories[index]}
                for index in category_indexes
            ],
        )
    users = [
        (
            await db_connection.execute(
                insert(User).values(
                    first_name='Читатель',
                    last_name='Тестовый',
                    username=f'catalog_reader_{number}',
                    password='test_hash',
                    email=f'catalog{number}@example.com',
                )
            )
        ).inserted_primary_key[0]
        for number in range(2)
    ]
    await db_connection.execute(
        insert(Review),
        [
            {'user_id': users[0], 'book_id': books['python'], 'rating': 5},
            {'user_id': users[1], 'book_id': books['python'], 'rating': 3},
            {'user_id': users[0], 'book_id': books['second'], 'rating': 5},
            {
                'user_id': users[0],
                'book_id': books['unavailable'],
                'rating': 2,
            },
        ],
    )
    await db_connection.execute(
        insert(UserBook).values(
            user_id=users[0], book_id=books['python'], is_favorite=True
        )
    )
    return {'authors': authors, 'categories': categories, 'books': books}


def payload(catalog_data: dict, **changes) -> dict:
    return {
        'title': ' Новая книга ',
        'description': 'Описание новой книги',
        'publication_year': 2025,
        'cover_url': 'https://example.com/cover.jpg',
        'author_ids': catalog_data['authors'][:2],
        'category_ids': catalog_data['categories'][:2],
    } | changes


def book_url(catalog_data: dict, key: str = 'python') -> str:
    return f"/api/v1/books/{catalog_data['books'][key]}"


async def test_book_crud_and_nullable_patch(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    response = await api_client.post(
        '/api/v1/books', json=payload(catalog_data)
    )
    assert response.status_code == 201
    created = response.json()
    assert created['title'] == 'Новая книга' and created['status'] == 'active'
    assert not created['has_content'] and not created['is_archived']
    assert len(created['authors']) == len(created['categories']) == 2
    url = f"/api/v1/books/{created['id']}"
    detail = (await api_client.get(url)).json()
    assert detail['average_rating'] is None and detail['ratings_count'] == 0
    assert 'content_path' not in detail
    updated = await api_client.patch(
        url,
        json={
            'title': 'Изменённая книга',
            'isbn': None,
            'publication_year': None,
            'cover_url': None,
        },
    )
    assert updated.status_code == 200
    assert updated.json()['title'] == 'Изменённая книга'
    assert (
        updated.json()['publication_year'] is None
        and updated.json()['cover_url'] is None
    )
    assert (
        len(updated.json()['authors'])
        == len(updated.json()['categories'])
        == 2
    )
    removed = await api_client.delete(url)
    assert removed.status_code == 204 and removed.content == b''
    for result in [
        await api_client.get(url),
        await api_client.patch(url, json={}),
        await api_client.delete(url),
    ]:
        assert (
            result.status_code == 404
            and result.json()['detail']['code'] == 'book_not_found'
        )


async def test_rating_content_and_default_catalog(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    detail = (await api_client.get(book_url(catalog_data))).json()
    assert detail['average_rating'] == 4.0 and detail['ratings_count'] == 2
    assert (
        detail['has_content']
        and len(detail['authors']) == len(detail['categories']) == 2
    )
    assert 'content_path' not in detail and 'private/' not in str(detail)
    unavailable = (
        await api_client.get(book_url(catalog_data, 'unavailable'))
    ).json()
    assert (
        unavailable['status'] == 'unavailable'
        and not unavailable['has_content']
    )
    result = (await api_client.get('/api/v1/books')).json()
    assert result['total'] == 5
    assert [item['id'] for item in result['items']] == [
        catalog_data['books'][key]
        for key in ['literal', 'unavailable', 'science', 'second', 'python']
    ]


async def test_empty_catalog(api_client: AsyncClient) -> None:
    assert (await api_client.get('/api/v1/books')).json() == {
        'items': [],
        'total': 0,
        'page': 1,
        'page_size': 20,
    }
    assert (
        await api_client.get(f'/api/v1/books/{MISSING_ID}')
    ).status_code == 404


@pytest.mark.parametrize(
    'query, expected',
    [
        ('PYTHON', ['python', 'second']),
        ('анна', ['python', 'second']),
        ('НАУКА', ['python', 'science', 'literal']),
        ('несуществующая фраза', []),
        ('%', ['literal']),
        ('_', ['literal']),
    ],
)
async def test_search_in_title_author_and_category(
    api_client: AsyncClient,
    catalog_data: dict,
    query: str,
    expected: list[str],
) -> None:
    response = await api_client.get(
        '/api/v1/books',
        params={'q': query, 'sort_by': 'created_at', 'sort_order': 'asc'},
    )
    assert response.status_code == 200
    result = response.json()
    assert result['total'] == len(expected)
    assert [item['id'] for item in result['items']] == [
        catalog_data['books'][key] for key in expected
    ]


async def test_filters_work_together_without_duplicate_books(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    params = {
        'q': 'Python',
        'author_id': catalog_data['authors'][0],
        'category_id': catalog_data['categories'][1],
        'year_from': 2020,
        'year_to': 2022,
        'created_from': '2026-01-01T00:00:00Z',
        'created_to': '2026-01-04T00:00:00Z',
    }
    result = (await api_client.get('/api/v1/books', params=params)).json()
    assert (
        result['total'] == 1
        and result['items'][0]['id'] == catalog_data['books']['python']
    )
    # Смена нижней границы исключает единственное совпадение.
    result = (
        await api_client.get(
            '/api/v1/books',
            params=params | {'created_from': '2026-01-02T00:00:00Z'},
        )
    ).json()
    assert result['total'] == 0 and result['items'] == []
    for name in ('author_id', 'category_id'):
        result = (
            await api_client.get('/api/v1/books', params={name: MISSING_ID})
        ).json()
        assert result['items'] == [] and result['total'] == 0


async def test_year_and_creation_boundaries(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    result = (
        await api_client.get(
            '/api/v1/books', params={'year_from': 2022, 'year_to': 2022}
        )
    ).json()
    assert (
        result['total'] == 1
        and result['items'][0]['id'] == catalog_data['books']['second']
    )
    result = (
        await api_client.get(
            '/api/v1/books',
            params={
                'created_from': '2026-01-02T03:00:00+03:00',
                'created_to': '2026-01-04T03:00:00+03:00',
                'sort_order': 'asc',
            },
        )
    ).json()
    assert [item['id'] for item in result['items']] == [
        catalog_data['books']['second'],
        catalog_data['books']['science'],
    ]
    result = (
        await api_client.get('/api/v1/books', params={'year_to': 2019})
    ).json()
    assert (
        result['total'] == 1
        and result['items'][0]['id'] == catalog_data['books']['science']
    )


async def test_pagination_has_correct_total_and_no_duplicates(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    identifiers = []
    for page in range(1, 4):
        result = (
            await api_client.get(
                '/api/v1/books', params={'page': page, 'page_size': 2}
            )
        ).json()
        assert (
            result['total'] == 5
            and result['page'] == page
            and result['page_size'] == 2
        )
        identifiers.extend(item['id'] for item in result['items'])
    assert len(identifiers) == len(set(identifiers)) == 5
    result = (await api_client.get('/api/v1/books?page=99&page_size=2')).json()
    assert result['items'] == [] and result['total'] == 5


@pytest.mark.parametrize(
    'sort_by, sort_order, expected',
    [
        (
            'publication_year',
            'asc',
            ['science', 'python', 'second', 'literal', 'unavailable'],
        ),
        (
            'publication_year',
            'desc',
            ['literal', 'second', 'python', 'science', 'unavailable'],
        ),
        (
            'created_at',
            'asc',
            ['python', 'second', 'science', 'unavailable', 'literal'],
        ),
        (
            'created_at',
            'desc',
            ['literal', 'unavailable', 'science', 'second', 'python'],
        ),
        (
            'rating',
            'asc',
            ['unavailable', 'python', 'second', 'science', 'literal'],
        ),
        (
            'rating',
            'desc',
            ['second', 'python', 'unavailable', 'literal', 'science'],
        ),
    ],
)
async def test_sorting_and_null_values_last(
    api_client: AsyncClient,
    catalog_data: dict,
    sort_by: str,
    sort_order: str,
    expected: list[str],
) -> None:
    result = (
        await api_client.get(
            '/api/v1/books',
            params={'sort_by': sort_by, 'sort_order': sort_order},
        )
    ).json()
    assert [item['id'] for item in result['items']] == [
        catalog_data['books'][key] for key in expected
    ]


@pytest.mark.parametrize(
    'sort_order, expected',
    [('asc', ['Sort A', 'Sort B']), ('desc', ['Sort B', 'Sort A'])],
)
async def test_title_sorting(
    api_client: AsyncClient,
    catalog_data: dict,
    sort_order: str,
    expected: list[str],
) -> None:
    for title in ['Sort B', 'Sort A']:
        assert (
            await api_client.post(
                '/api/v1/books', json=payload(catalog_data, title=title)
            )
        ).status_code == 201
    result = (
        await api_client.get(
            '/api/v1/books',
            params={
                'q': 'Sort ',
                'sort_by': 'title',
                'sort_order': sort_order,
            },
        )
    ).json()
    assert [item['title'] for item in result['items']] == expected


@pytest.mark.parametrize(
    'query',
    [
        {'page': 0},
        {'page': 2_147_483_648},
        {'page': 18_446_744_073_709_551_618, 'page_size': 1},
        {'page_size': 101},
        {'author_id': 0},
        {'author_id': 2_147_483_648},
        {'category_id': 'abc'},
        {'q': ' '},
        {'year_from': 2025, 'year_to': 2020},
        {'created_from': '2026-01-01T00:00:00'},
        {'created_from': '1700000000'},
        {'created_from': '0001-01-01T00:00:00+14:00'},
        {'created_to': '9999-12-31T23:59:59-14:00'},
        {
            'created_from': '2026-01-02T00:00:00Z',
            'created_to': '2026-01-01T00:00:00Z',
        },
        {'sort_by': 'unknown'},
        {'sort_order': 'wrong'},
        {'include_archived': True},
    ],
)
async def test_invalid_book_queries_are_http_422(
    api_client: AsyncClient, query: dict
) -> None:
    response = await api_client.get('/api/v1/books', params=query)
    assert response.status_code == 422
    assert all('input' not in item for item in response.json()['detail'])


@pytest.mark.parametrize(
    'changes',
    [
        {'title': ''},
        {'author_ids': []},
        {'category_ids': []},
        {'author_ids': [1, 1]},
        {'author_ids': [True]},
        {'author_ids': ['1']},
        {'author_ids': [1.0]},
        {'category_ids': [2_147_483_648]},
        {'publication_year': 0},
        {'publication_year': True},
        {'publication_year': '2024'},
        {'isbn': '9785171183661'},
        {'status': 'archived'},
        {'content_path': '/private/file.pdf'},
        {'deleted_at': None},
    ],
)
async def test_invalid_book_body(
    api_client: AsyncClient, catalog_data: dict, changes: dict
) -> None:
    assert (
        await api_client.post(
            '/api/v1/books', json=payload(catalog_data, **changes)
        )
    ).status_code == 422
    assert (
        await api_client.patch(book_url(catalog_data), json=changes)
    ).status_code == 422


@pytest.mark.parametrize(
    'field, code',
    [
        ('author_ids', 'author_not_found'),
        ('category_ids', 'category_not_found'),
    ],
)
async def test_missing_relations_do_not_create_a_book(
    api_client: AsyncClient,
    catalog_data: dict,
    field: str,
    code: str,
) -> None:
    data = payload(catalog_data)
    data[field] = [data[field][0], MISSING_ID]
    response = await api_client.post('/api/v1/books', json=data)
    assert (
        response.status_code == 404
        and response.json()['detail']['code'] == code
    )
    assert (await api_client.get('/api/v1/books')).json()['total'] == 5


async def test_patch_replaces_relationships_and_updates_timestamp(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    url = book_url(catalog_data)
    before = (await api_client.get(url)).json()
    assert (await api_client.patch(url, json={})).json()[
        'updated_at'
    ] == before['updated_at']
    response = await api_client.patch(
        url,
        json={
            'author_ids': [catalog_data['authors'][2]],
            'category_ids': [catalog_data['categories'][2]],
        },
    )
    assert response.status_code == 200
    changed = response.json()
    assert [item['id'] for item in changed['authors']] == [
        catalog_data['authors'][2]
    ]
    assert [item['id'] for item in changed['categories']] == [
        catalog_data['categories'][2]
    ]
    assert changed['updated_at'] > before['updated_at']
    assert (await api_client.get(url)).json()['ratings_count'] == 2


async def test_failed_patch_rolls_back_fields_and_all_links(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    url = book_url(catalog_data)
    before = (await api_client.get(url)).json()
    response = await api_client.patch(
        url,
        json={
            'title': 'Не должно сохраниться',
            'author_ids': [catalog_data['authors'][2]],
            'category_ids': [MISSING_ID],
        },
    )
    assert response.status_code == 404
    assert (await api_client.get(url)).json() == before


async def test_isbn_conflicts_include_archived_books(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    response = await api_client.post(
        '/api/v1/books', json=payload(catalog_data, isbn='9780132350884')
    )
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'book_isbn_conflict'
    )
    url = book_url(catalog_data, 'second')
    response = await api_client.patch(
        url, json={'isbn': '9785171183660', 'title': 'Ошибка'}
    )
    assert (
        response.status_code == 409
        and (await api_client.get(url)).json()['title'] == 'Алгоритмы Python'
    )
    assert (
        await api_client.patch(book_url(catalog_data), json={'isbn': None})
    ).status_code == 200
    assert (
        await api_client.post(
            '/api/v1/books', json=payload(catalog_data, isbn='9785171183660')
        )
    ).status_code == 201


@pytest.mark.parametrize('operation', ['post', 'patch'])
async def test_database_isbn_conflict_rolls_back(
    api_client: AsyncClient,
    catalog_data: dict,
    monkeypatch,
    operation: str,
) -> None:
    monkeypatch.setattr(
        BookService, '_check_isbn', AsyncMock(return_value=None)
    )
    if operation == 'post':
        response = await api_client.post(
            '/api/v1/books', json=payload(catalog_data, isbn='9785171183660')
        )
    else:
        response = await api_client.patch(
            book_url(catalog_data, 'second'),
            json={
                'title': 'Не сохранять',
                'isbn': '9785171183660',
            },
        )
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'book_isbn_conflict'
    )
    assert (
        'Duplicate entry' not in response.text
        and 'INSERT' not in response.text
    )
    assert (await api_client.get('/api/v1/books')).json()['total'] == 5
    assert (await api_client.get(book_url(catalog_data, 'second'))).json()[
        'title'
    ] == 'Алгоритмы Python'


async def test_archiving_preserves_reviews_library_and_links(
    api_client: AsyncClient,
    catalog_data: dict,
    db_connection: AsyncConnection,
) -> None:
    identifier = catalog_data['books']['python']
    assert (await api_client.delete(book_url(catalog_data))).status_code == 204
    for table in (book_authors, book_categories):
        assert (
            await db_connection.scalar(
                select(func.count())
                .select_from(table)
                .where(table.c.book_id == identifier)
            )
            == 2
        )
    assert (
        await db_connection.scalar(
            select(func.count())
            .select_from(Review)
            .where(Review.book_id == identifier)
        )
        == 2
    )
    assert (
        await db_connection.scalar(
            select(func.count())
            .select_from(UserBook)
            .where(UserBook.book_id == identifier)
        )
        == 1
    )
    row = (
        await db_connection.execute(
            select(Book.deleted_at, Book.content_path).where(
                Book.id == identifier
            )
        )
    ).one()
    assert (
        row.deleted_at is not None and row.content_path == 'private/python.pdf'
    )
    assert (await api_client.get(book_url(catalog_data))).status_code == 404
    assert (await api_client.get('/api/v1/books')).json()['total'] == 4
    result = (
        await api_client.get('/api/v1/books', params={'q': 'Python'})
    ).json()
    assert (
        result['total'] == 1
        and result['items'][0]['id'] == catalog_data['books']['second']
    )


async def test_archived_and_invalid_ids(
    api_client: AsyncClient, catalog_data: dict
) -> None:
    url = book_url(catalog_data, 'archived')
    assert (await api_client.get(url)).status_code == 404
    assert (
        await api_client.patch(url, json={'title': 'Нельзя'})
    ).status_code == 404
    assert (await api_client.delete(url)).status_code == 404
    assert (await api_client.get('/api/v1/books/0')).status_code == 422
    assert (await api_client.get('/api/v1/books/abc')).status_code == 422
    assert (
        await api_client.get('/api/v1/books/2147483648')
    ).status_code == 422


async def test_catalog_loads_relations_in_batches(
    api_client: AsyncClient,
    catalog_data: dict,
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
        response = await api_client.get('/api/v1/books')
    finally:
        event.remove(
            db_connection.sync_connection, 'before_cursor_execute', capture
        )
    assert response.status_code == 200 and response.json()['total'] == 5
    assert len(statements) <= 5, (
        'Каталог не должен делать отдельные запросы связей для каждой книги.'
    )


async def test_book_requires_admin_role(
    api_client: AsyncClient, catalog_data: dict, catalog_admin
) -> None:
    catalog_admin.user.role = Role.user
    assert (await api_client.get('/api/v1/books')).status_code == 200
    assert (await api_client.get(book_url(catalog_data))).status_code == 200
    assert (
        await api_client.post('/api/v1/books', json=payload(catalog_data))
    ).status_code == 403
    assert (
        await api_client.patch(book_url(catalog_data), json={})
    ).status_code == 403
    assert (await api_client.delete(book_url(catalog_data))).status_code == 403
