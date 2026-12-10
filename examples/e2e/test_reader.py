"""Сквозная проверка читателя через HTTP на запущенном стенде."""

import os
from collections.abc import Iterator
from secrets import token_urlsafe
from uuid import uuid4

import httpx
import pytest

READ_BOOK = 'Демо: Первые шаги в Python'
SIMILAR_BOOK = 'Демо: Практика FastAPI'


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    origin = os.environ.get('E2E_BASE_URL', '').rstrip('/')
    if not origin:
        pytest.fail('Укажите E2E_BASE_URL с адресом тестового Compose.')

    with httpx.Client(
        base_url=origin,
        headers={'Origin': origin},
        timeout=15,
        trust_env=False,
    ) as session:
        yield session


def request_api(
    client: httpx.Client, method: str, path: str, status: int, **kwargs
) -> httpx.Response:
    response = client.request(method, '/api/v1' + path, **kwargs)
    assert response.status_code == status, (
        f'{method} {path}: ожидался HTTP {status}, '
        f'получен HTTP {response.status_code}'
    )
    return response


def test_reader_journey(client: httpx.Client) -> None:
    health = request_api(client, 'GET', '/health', 200).json()
    assert health == {'status': 'ok', 'database': 'ok'}

    # У каждого прогона своя история чтения.
    username = f'e2e_reader_{uuid4().hex}'
    password = token_urlsafe(24)
    profile = request_api(
        client,
        'POST',
        '/auth/register',
        201,
        json={
            'username': username,
            'password': password,
            'first_name': 'Тестовый',
            'last_name': 'Читатель',
            'email': f'{username}@example.com',
        },
    ).json()
    assert profile['username'] == username and profile['role'] == 'user'

    credentials = request_api(
        client,
        'POST',
        '/auth/login',
        200,
        data={'username': username, 'password': password},
    ).json()
    client.headers['Authorization'] = f"Bearer {credentials['access_token']}"
    assert request_api(client, 'GET', '/me', 200).json() == profile

    catalog = request_api(
        client, 'GET', '/books', 200, params={'q': READ_BOOK}
    ).json()
    book = next(
        (item for item in catalog['items'] if item['title'] == READ_BOOK), None
    )
    assert book is not None, 'Заполните тестовый каталог командой seed.'
    book_id = book['id']

    recommendations_path = '/me/recommendations'
    fallback = request_api(client, 'GET', recommendations_path, 200).json()
    assert fallback
    assert {item['reason_type'] for item in fallback} <= {'popular', 'new'}

    favorite = request_api(
        client, 'PUT', f'/me/favorites/{book_id}', 201
    ).json()
    assert favorite['book_id'] == book_id and favorite['is_favorite'] is True
    assert favorite['reading_status'] == 'planned'
    favorites = request_api(client, 'GET', '/me/favorites', 200).json()
    assert favorites['items'] == [favorite]

    finished = request_api(
        client,
        'PUT',
        f'/me/library/{book_id}',
        200,
        json={'reading_status': 'finished'},
    ).json()
    assert finished['is_favorite'] is True
    assert finished['reading_status'] == 'finished' and finished['finished_at']
    library = request_api(
        client,
        'GET',
        '/me/library',
        200,
        params={'reading_status': 'finished', 'is_favorite': True},
    ).json()
    assert library['items'] == [finished]

    review = request_api(
        client,
        'POST',
        f'/books/{book_id}/reviews',
        201,
        json={'rating': 5, 'text': 'Проверочный отзыв читателя.'},
    ).json()
    assert review['user']['id'] == profile['id'] and review['rating'] == 5
    detail = request_api(client, 'GET', f'/books/{book_id}', 200).json()
    assert detail['ratings_count'] == book['ratings_count'] + 1

    recommendations = request_api(
        client, 'GET', recommendations_path, 200
    ).json()
    assert all(item['book']['id'] != book_id for item in recommendations)
    assert any(
        item['book']['title'] == SIMILAR_BOOK
        and item['reason_type'] == 'similar_to_read'
        and item['similarity'] > 0
        for item in recommendations
    )
