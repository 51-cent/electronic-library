"""Проверки маршрутов отзывов, прав и рейтинга на MySQL."""

import asyncio
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession

from app.core.exceptions import ConflictError
from app.core.security import hash_password
from app.enum.user import Role
from app.main import app
from app.models import Book, Review, User
from app.repositories.reviews import ReviewRepository
from app.schemas.review import ReviewCreate
from app.services.reviews import ReviewService

PASSWORD = 'review-test-password'


def test_review_openapi() -> None:
    paths = app.openapi()['paths']
    collection = paths['/api/v1/books/{book_id}/reviews']
    item = paths['/api/v1/reviews/{review_id}']
    assert 'security' not in collection['get']
    assert 'requestBody' not in collection['get']
    assert {
        p['name']
        for p in collection['get']['parameters']
        if p['in'] == 'query'
    } == {'page', 'page_size'}
    assert {'201', '409'} <= set(collection['post']['responses'])
    assert '204' in item['delete']['responses']
    for operation in (collection['post'], item['patch'], item['delete']):
        assert operation['security'] == [{'OAuth2PasswordBearer': []}]


@pytest.fixture(scope='session')
def review_password_hash() -> str:
    return hash_password(PASSWORD)


@pytest.fixture
async def review_data(
    db_connection: AsyncConnection, review_password_hash: str
) -> tuple[list[int], list[int]]:
    users = [
        (
            await db_connection.execute(
                insert(User).values(
                    username=username,
                    first_name='Читатель',
                    last_name='Тестовый',
                    email=f'{username}@example.com',
                    password=review_password_hash,
                    role=role,
                )
            )
        ).inserted_primary_key[0]
        for username, role in [
            ('reviewer', Role.user),
            ('second_reader', Role.user),
            ('review_admin', Role.admin),
        ]
    ]
    books = [
        (
            await db_connection.execute(
                insert(Book).values(
                    title=title,
                    description='Описание книги',
                )
            )
        ).inserted_primary_key[0]
        for title in ['Первая книга', 'Вторая книга']
    ]
    return users, books


async def authenticate(
    client: AsyncClient, username: str = 'reviewer'
) -> dict[str, str]:
    login = await client.post(
        '/api/v1/auth/login',
        headers={'Origin': 'http://testserver'},
        data={
            'username': username,
            'password': PASSWORD,
        },
    )
    assert login.status_code == 200
    return {'Authorization': f"Bearer {login.json()['access_token']}"}


@pytest.mark.mysql
async def test_review_crud_updates_rating_in_catalog_and_detail(
    api_client: AsyncClient,
    review_data: tuple[list[int], list[int]],
) -> None:
    users, (book_id, other_id) = review_data
    book = f'/api/v1/books/{book_id}'
    collection = f'{book}/reviews'
    reviewer = await authenticate(api_client)

    async def assert_rating(average: float | None, count: int) -> None:
        detail = await api_client.get(book)
        assert detail.status_code == 200
        catalog = (
            await api_client.get('/api/v1/books', params={'sort_by': 'rating'})
        ).json()
        card = next(item for item in catalog['items'] if item['id'] == book_id)
        for data in (detail.json(), card):
            assert (data['average_rating'], data['ratings_count']) == (
                average,
                count,
            )

    await assert_rating(None, 0)
    response = await api_client.post(
        collection,
        headers=reviewer,
        json={'rating': 5, 'text': ' Хорошая книга '},
    )
    assert response.status_code == 201
    first = response.json()
    assert first['text'] == 'Хорошая книга' and first['user']['id'] == users[0]
    assert first['book_id'] == book_id
    await assert_rating(5.0, 1)

    response = await api_client.post(
        collection, headers=reviewer, json={'rating': 1}
    )
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'review_already_exists'
    )
    assert 'Duplicate entry' not in response.text
    assert (
        await api_client.post(
            f'/api/v1/books/{other_id}/reviews',
            headers=reviewer,
            json={'rating': 4},
        )
    ).status_code == 201
    catalog = '/api/v1/books?sort_by=rating&sort_order=desc'
    assert [
        item['id'] for item in (await api_client.get(catalog)).json()['items']
    ] == [book_id, other_id]

    second_reader = await authenticate(api_client, 'second_reader')
    response = await api_client.post(
        collection, headers=second_reader, json={'rating': 1}
    )
    assert response.status_code == 201
    second = response.json()
    assert second['text'] is None
    await assert_rating(3.0, 2)
    assert [
        item['id'] for item in (await api_client.get(catalog)).json()['items']
    ] == [other_id, book_id]

    path = f"/api/v1/reviews/{first['id']}"
    response = await api_client.patch(
        path, headers=reviewer, json={'rating': 3}
    )
    assert response.status_code == 200
    assert (
        response.json()['text'] == first['text']
        and response.json()['created_at'] == first['created_at']
    )
    await assert_rating(2.0, 2)
    response = await api_client.patch(
        path, headers=reviewer, json={'text': None}
    )
    assert response.status_code == 200
    assert response.json()['text'] is None and response.json()['rating'] == 3
    assert (
        await api_client.patch(path, headers=reviewer, json={})
    ).json() == response.json()

    response = await api_client.delete(path, headers=reviewer)
    assert response.status_code == 204 and response.content == b''
    await assert_rating(1.0, 1)
    assert (await api_client.delete(path, headers=reviewer)).status_code == 404
    response = await api_client.delete(
        f"/api/v1/reviews/{second['id']}", headers=second_reader
    )
    assert response.status_code == 204
    await assert_rating(None, 0)


@pytest.mark.mysql
async def test_owner_and_admin_permissions(
    api_client: AsyncClient, review_data: tuple[list[int], list[int]]
) -> None:
    _, (book_id, _) = review_data
    collection = f'/api/v1/books/{book_id}/reviews'
    owner = await authenticate(api_client)
    first = (
        await api_client.post(collection, headers=owner, json={'rating': 4})
    ).json()
    path = f"/api/v1/reviews/{first['id']}"
    other = await authenticate(api_client, 'second_reader')
    edited = await api_client.patch(path, headers=other, json={'rating': 1})
    assert (
        edited.status_code == 403
        and edited.json()['detail']['code'] == 'review_edit_forbidden'
    )
    deleted = await api_client.delete(path, headers=other)
    assert (
        deleted.status_code == 403
        and deleted.json()['detail']['code'] == 'review_delete_forbidden'
    )

    admin = await authenticate(api_client, 'review_admin')
    assert (
        await api_client.patch(path, headers=admin, json={'rating': 2})
    ).status_code == 403
    assert (await api_client.get(collection)).json()['items'] == [first]
    response = await api_client.delete(path, headers=admin)
    assert response.status_code == 204 and response.content == b''
    assert (await api_client.get(collection)).json()['total'] == 0
    assert (
        await api_client.patch(path, headers=owner, json={'rating': 5})
    ).status_code == 404
    assert (
        await api_client.post(collection, headers=owner, json={'rating': 5})
    ).status_code == 201


@pytest.mark.mysql
async def test_list_has_stable_pagination_and_public_author_fields(
    api_client: AsyncClient,
    db_connection: AsyncConnection,
    review_data: tuple[list[int], list[int]],
) -> None:
    users, (book_id, other_id) = review_data
    timestamp = datetime(2026, 11, 28, tzinfo=UTC)
    ids = [
        (
            await db_connection.execute(
                insert(Review).values(
                    user_id=user_id,
                    book_id=book_id,
                    rating=5,
                    created_at=timestamp,
                    updated_at=timestamp,
                )
            )
        ).inserted_primary_key[0]
        for user_id in users
    ]
    await db_connection.execute(
        insert(Review).values(user_id=users[0], book_id=other_id, rating=4)
    )

    collection = f'/api/v1/books/{book_id}/reviews'
    first = (await api_client.get(collection, params={'page_size': 2})).json()
    assert (
        first['total'] == 3 and first['page'] == 1 and first['page_size'] == 2
    )
    assert [row['id'] for row in first['items']] == [ids[2], ids[1]]
    assert set(first['items'][0]['user']) == {
        'id',
        'username',
        'first_name',
        'last_name',
    }
    second = (
        await api_client.get(collection, params={'page': 2, 'page_size': 2})
    ).json()
    assert second['total'] == 3 and [row['id'] for row in second['items']] == [
        ids[0]
    ]
    empty = (
        await api_client.get(collection, params={'page': 3, 'page_size': 2})
    ).json()
    assert empty['total'] == 3 and empty['items'] == []
    assert (
        await api_client.get(collection, params={'page_size': 101})
    ).status_code == 422
    assert (
        await api_client.get(collection, params={'page': 2_147_483_648})
    ).status_code == 422


@pytest.mark.mysql
async def test_archived_book_hides_public_reviews_but_preserves_authors_access(
    api_client: AsyncClient,
    review_data: tuple[list[int], list[int]],
) -> None:
    _, (book_id, _) = review_data
    book = f'/api/v1/books/{book_id}'
    collection = f'{book}/reviews'
    owner = await authenticate(api_client)
    created = (
        await api_client.post(collection, headers=owner, json={'rating': 5})
    ).json()
    admin = await authenticate(api_client, 'review_admin')
    assert (await api_client.delete(book, headers=admin)).status_code == 204
    assert (await api_client.get(collection)).status_code == 404
    assert (
        await api_client.post(collection, headers=admin, json={'rating': 4})
    ).status_code == 404

    path = f"/api/v1/reviews/{created['id']}"
    changed = await api_client.patch(
        path, headers=owner, json={'text': 'Обновлённый отзыв'}
    )
    assert changed.status_code == 200 and changed.json()['rating'] == 5
    assert (await api_client.delete(path, headers=admin)).status_code == 204


@pytest.mark.mysql
async def test_authentication_and_unknown_ids(
    api_client: AsyncClient, review_data: tuple[list[int], list[int]]
) -> None:
    _, (book_id, _) = review_data
    collection = f'/api/v1/books/{book_id}/reviews'
    assert (await api_client.get(collection)).json() == {
        'items': [],
        'total': 0,
        'page': 1,
        'page_size': 20,
    }
    assert (
        await api_client.post(collection, json={'rating': 5})
    ).status_code == 401
    assert (
        await api_client.patch('/api/v1/reviews/1', json={'rating': 4})
    ).status_code == 401
    assert (await api_client.delete('/api/v1/reviews/1')).status_code == 401
    owner = await authenticate(api_client)
    assert (await api_client.get('/api/v1/books/0/reviews')).status_code == 422
    unknown = '/api/v1/books/2147483647/reviews'
    result = await api_client.get(unknown)
    assert (
        result.status_code == 404
        and result.json()['detail']['code'] == 'book_not_found'
    )
    assert (
        await api_client.post(unknown, headers=owner, json={'rating': 5})
    ).status_code == 404
    assert (
        await api_client.patch('/api/v1/reviews/0', headers=owner, json={})
    ).status_code == 422
    assert (
        await api_client.delete('/api/v1/reviews/2147483647', headers=owner)
    ).json()['detail']['code'] == 'review_not_found'


@pytest.mark.mysql
@pytest.mark.parametrize(
    'data',
    [
        {'rating': '5'},
        {'rating': 6},
        {'rating': 0},
        {'rating': True},
        {'rating': None},
        {'rating': 4, 'user_id': 1},
        {'rating': 4, 'book_id': 1},
        {'rating': 4, 'text': 'я' * 5001},
    ],
)
async def test_write_rejects_invalid_rating_and_extra_fields(
    api_client: AsyncClient,
    review_data: tuple[list[int], list[int]],
    data: dict,
) -> None:
    _, (book_id, _) = review_data
    collection = f'/api/v1/books/{book_id}/reviews'
    owner = await authenticate(api_client)
    assert (
        await api_client.post(collection, headers=owner, json=data)
    ).status_code == 422
    created = (
        await api_client.post(collection, headers=owner, json={'rating': 5})
    ).json()
    path = f"/api/v1/reviews/{created['id']}"
    assert (
        await api_client.patch(path, headers=owner, json=data)
    ).status_code == 422
    assert (await api_client.get(collection)).json()['items'] == [created]


@pytest.mark.mysql
@pytest.mark.usefixtures('command_database')
async def test_concurrent_posts_leave_one_review(
    async_engine: AsyncEngine,
    monkeypatch,
) -> None:
    async with async_engine.begin() as connection:
        user_id = (
            await connection.execute(
                insert(User).values(
                    username='race_reviewer',
                    first_name='Читатель',
                    last_name='Тестовый',
                    email='race@example.com',
                    password='test_hash',
                )
            )
        ).inserted_primary_key[0]
        book_id = (
            await connection.execute(
                insert(Book).values(
                    title='Книга',
                    description='Описание',
                )
            )
        ).inserted_primary_key[0]

    barrier = asyncio.Barrier(2)
    original_add = ReviewRepository.add

    async def concurrent_add(self, review):
        # Оба запроса проверили книгу и готовы выполнить INSERT.
        await barrier.wait()
        return await original_add(self, review)

    monkeypatch.setattr(ReviewRepository, 'add', concurrent_add)

    async def post(rating: int) -> int:
        async with AsyncSession(async_engine) as db:
            try:
                await ReviewService(db).create(
                    book_id,
                    user_id,
                    ReviewCreate(rating=rating),
                )
            except ConflictError as error:
                assert error.code == 'review_already_exists'
                return 409
            return 201

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        first = tasks.create_task(post(5))
        second = tasks.create_task(post(3))
    assert sorted([first.result(), second.result()]) == [201, 409]
    async with AsyncSession(async_engine) as db:
        review = (await db.scalars(select(Review))).one()
        assert (review.book_id, review.user_id) == (book_id, user_id)
