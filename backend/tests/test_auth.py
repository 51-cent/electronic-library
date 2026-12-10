"""Вход на MySQL, cookies, CSRF, ротация и отзыв сессий."""

from datetime import timedelta
from http.cookies import SimpleCookie
from unittest.mock import AsyncMock
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from app.api.auth_cookies import CSRF_COOKIE, REFRESH_COOKIE, REFRESH_PATH
from app.core.config import get_settings
from app.core.security import (
    create_csrf_token,
    hash_refresh_token,
    verify_password,
)
from app.db.types import utc_now
from app.enum.user import Role
from app.main import app
from app.models import AuthSession, User
from app.repositories.users import UserRepository

pytestmark = pytest.mark.mysql
ORIGIN = 'http://testserver'
PASSWORD = 'correct-password-123'
NEW_PASSWORD = 'new-password-456'


def user_data(**changes) -> dict:
    return {
        'username': 'reader',
        'first_name': 'Иван',
        'last_name': 'Иванов',
        'email': 'reader@example.com',
        'password': PASSWORD,
    } | changes


@pytest.fixture
async def registered_user(api_client: AsyncClient) -> dict:
    response = await api_client.post(
        '/api/v1/auth/register', headers={'Origin': ORIGIN}, json=user_data()
    )
    assert response.status_code == 201
    return response.json()


async def login(
    client: AsyncClient, username='reader', password=PASSWORD, origin=ORIGIN
) -> dict:
    response = await client.post(
        '/api/v1/auth/login',
        data={'username': username, 'password': password},
        headers={'Origin': origin},
    )
    assert response.status_code == 200
    return {
        'access': response.json()['access_token'],
        'refresh': client.cookies.get(REFRESH_COOKIE),
        'csrf': client.cookies.get(CSRF_COOKIE),
    }


def bearer(tokens: dict) -> dict:
    return {'Authorization': 'Bearer ' + tokens['access']}


def refresh_headers(tokens: dict) -> dict:
    return {
        'Origin': ORIGIN,
        'X-CSRF-Token': tokens['csrf'],
        'Cookie': (
            f"{REFRESH_COOKIE}={tokens['refresh']}; "
            f"{CSRF_COOKIE}={tokens['csrf']}"
        ),
    }


async def sessions(connection: AsyncConnection) -> list:
    return (
        (await connection.execute(select(AuthSession.__table__)))
        .mappings()
        .all()
    )


async def test_registration_hashes_password_and_forces_user_role(
    api_client: AsyncClient, db_connection: AsyncConnection
) -> None:
    response = await api_client.post(
        '/api/v1/auth/register',
        headers={'Origin': ORIGIN},
        json=user_data(username=' Reader '),
    )
    assert response.status_code == 201
    profile = response.json()
    assert (
        profile['username'] == 'reader'
        and profile['role'] == 'user'
        and profile['is_active']
    )
    assert 'password' not in profile and PASSWORD not in response.text
    stored = await db_connection.scalar(
        select(User.password).where(User.id == profile['id'])
    )
    assert stored.startswith('$argon2id$') and verify_password(
        PASSWORD, stored
    )
    assert await sessions(db_connection) == []
    response = await api_client.post(
        '/api/v1/auth/register',
        headers={'Origin': ORIGIN},
        json=user_data(role='admin'),
    )
    assert response.status_code == 422
    assert (
        await db_connection.scalar(select(func.count()).select_from(User)) == 1
    )


async def test_duplicate_registration_is_409_and_safe(
    api_client: AsyncClient, registered_user: dict, monkeypatch
) -> None:
    response = await api_client.post(
        '/api/v1/auth/register',
        headers={'Origin': ORIGIN},
        json=user_data(username='READER'),
    )
    assert (
        response.status_code == 409
        and response.json()['detail']['code'] == 'username_conflict'
    )
    # Если запрос проиграл гонку, дубль блокирует ограничение UNIQUE.
    monkeypatch.setattr(
        UserRepository, 'get_by_username', AsyncMock(return_value=None)
    )
    response = await api_client.post(
        '/api/v1/auth/register', headers={'Origin': ORIGIN}, json=user_data()
    )
    assert (
        response.status_code == 409 and 'Duplicate entry' not in response.text
    )


@pytest.mark.parametrize(
    'username, password',
    [('unknown', PASSWORD), ('reader', 'wrong'), ('недопустимый', PASSWORD)],
)
async def test_bad_credentials_have_same_response(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    username: str,
    password: str,
) -> None:
    response = await api_client.post(
        '/api/v1/auth/login',
        data={'username': username, 'password': password},
        headers={'Origin': ORIGIN},
    )
    assert response.status_code == 401
    assert response.json()['detail']['code'] == 'invalid_credentials'
    assert response.headers['www-authenticate'] == 'Bearer'
    assert (
        PASSWORD not in response.text and await sessions(db_connection) == []
    )


async def test_login_issues_scoped_cookies_and_stores_only_hash(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    auth_settings,
) -> None:
    response = await api_client.post(
        '/api/v1/auth/login',
        data={'username': ' READER ', 'password': PASSWORD},
        headers={'Origin': ORIGIN},
    )
    assert (
        response.status_code == 200
        and response.headers['cache-control'] == 'no-store'
    )
    body = response.json()
    assert set(body) == {'access_token', 'token_type', 'expires_in'}
    assert body['token_type'] == 'bearer' and body['expires_in'] == 900
    cookies = SimpleCookie()
    for header in response.headers.get_list('set-cookie'):
        cookies.load(header)
    assert (
        cookies[REFRESH_COOKIE]['httponly']
        and cookies[REFRESH_COOKIE]['path'] == REFRESH_PATH
    )
    assert (
        not cookies[REFRESH_COOKIE]['secure']
        and cookies[REFRESH_COOKIE]['samesite'] == 'lax'
    )
    assert (
        not cookies[REFRESH_COOKIE]['domain']
        and 0 < int(cookies[REFRESH_COOKIE]['max-age']) <= 7 * 86400
    )
    assert (
        not cookies[CSRF_COOKIE]['httponly']
        and cookies[CSRF_COOKIE]['path'] == '/'
    )
    row = (await sessions(db_connection))[0]
    refresh = api_client.cookies.get(REFRESH_COOKIE)
    assert (
        row['refresh_token_hash'] == hash_refresh_token(refresh)
        and row['refresh_token_hash'] != refresh
    )
    assert row['expires_at'] - row['created_at'] == timedelta(days=7)
    claims = jwt.decode(
        body['access_token'],
        auth_settings.jwt_secret_key.get_secret_value(),
        algorithms=['HS256'],
    )
    assert claims['sub'] == str(registered_user['id']) and claims[
        'sid'
    ] == str(row['id'])
    profile = await api_client.get(
        '/api/v1/me',
        headers={'Authorization': 'Bearer ' + body['access_token']},
    )
    assert profile.status_code == 200 and profile.json() == registered_user
    assert profile.headers['cache-control'] == 'no-store'
    assert (await api_client.get('/api/v1/me')).status_code == 401


@pytest.mark.parametrize('header', [None, 'Basic invalid', 'Bearer invalid'])
async def test_me_requires_valid_bearer(
    api_client: AsyncClient, header: str | None
) -> None:
    response = await api_client.get(
        '/api/v1/me', headers={'Authorization': header} if header else {}
    )
    assert (
        response.status_code == 401
        and response.headers['www-authenticate'] == 'Bearer'
    )


async def test_expired_access_unknown_session_and_wrong_owner(
    api_client: AsyncClient,
    registered_user: dict,
    auth_settings,
) -> None:
    tokens = await login(api_client)
    key = auth_settings.jwt_secret_key.get_secret_value()
    claims = jwt.decode(tokens['access'], key, algorithms=['HS256'])
    variants = [
        claims
        | {
            'iat': int((utc_now() - timedelta(hours=1)).timestamp()),
            'exp': int((utc_now() - timedelta(minutes=1)).timestamp()),
        },
        claims | {'sid': str(uuid4())},
        claims | {'sub': str(registered_user['id'] + 1)},
    ]
    for data in variants:
        token = jwt.encode(data, key, algorithm='HS256')
        assert (
            await api_client.get(
                '/api/v1/me', headers={'Authorization': 'Bearer ' + token}
            )
        ).status_code == 401
    assert (
        await api_client.post(
            '/api/v1/auth/refresh', headers=refresh_headers(tokens)
        )
    ).status_code == 200


async def test_refresh_rotates_atomically_without_extending_session(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
) -> None:
    original = await login(api_client)
    before = (await sessions(db_connection))[0]
    response = await api_client.post(
        '/api/v1/auth/refresh', headers=refresh_headers(original)
    )
    assert response.status_code == 200
    new_refresh = api_client.cookies.get(REFRESH_COOKIE)
    assert (
        new_refresh != original['refresh']
        and response.json()['access_token'] != original['access']
    )
    assert api_client.cookies.get(CSRF_COOKIE) != original['csrf']
    after = (await sessions(db_connection))[0]
    assert (
        after['id'] == before['id']
        and after['expires_at'] == before['expires_at']
    )
    assert after['refresh_token_hash'] == hash_refresh_token(new_refresh)
    replay = await api_client.post(
        '/api/v1/auth/refresh', headers=refresh_headers(original)
    )
    assert replay.status_code == 401 and not replay.headers.get_list(
        'set-cookie'
    )
    assert api_client.cookies.get(REFRESH_COOKIE) == new_refresh
    # Ротация refresh не отзывает ещё действующий access той же сессии.
    assert (
        await api_client.get('/api/v1/me', headers=bearer(original))
    ).status_code == 200
    assert (
        await api_client.post(
            '/api/v1/auth/refresh',
            headers={
                'Origin': ORIGIN,
                'X-CSRF-Token': api_client.cookies.get(CSRF_COOKIE),
            },
        )
    ).status_code == 200


@pytest.mark.parametrize('operation', ['refresh', 'logout'])
@pytest.mark.parametrize(
    'case',
    [
        'missing_header',
        'missing_cookie',
        'different_header',
        'forged',
        'other_session',
    ],
)
async def test_csrf_cookie_header_signature_and_session_are_checked(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    auth_settings,
    operation: str,
    case: str,
) -> None:
    tokens = await login(api_client)
    headers = refresh_headers(tokens)
    if case == 'missing_header':
        headers.pop('X-CSRF-Token')
    elif case == 'missing_cookie':
        headers['Cookie'] = f"{REFRESH_COOKIE}={tokens['refresh']}"
    elif case == 'different_header':
        headers['X-CSRF-Token'] = 'different'
    else:
        forged = (
            create_csrf_token(
                uuid4(), auth_settings.jwt_secret_key.get_secret_value()
            )
            if case == 'other_session'
            else 'x' * 43 + '.' + '0' * 64
        )
        headers['Cookie'] = (
            f"{REFRESH_COOKIE}={tokens['refresh']}; {CSRF_COOKIE}={forged}"
        )
        headers['X-CSRF-Token'] = forged
    response = await api_client.post(
        '/api/v1/auth/' + operation, headers=headers
    )
    assert (
        response.status_code == 403
        and response.json()['detail']['code'] == 'csrf_invalid'
    )
    row = (await sessions(db_connection))[0]
    assert row['revoked_at'] is None and row[
        'refresh_token_hash'
    ] == hash_refresh_token(tokens['refresh'])


@pytest.mark.parametrize(
    'operation', ['register', 'login', 'refresh', 'logout', 'change-password']
)
@pytest.mark.parametrize(
    'origin',
    [None, 'null', 'https://evil.example', 'http://testserver.evil.example'],
)
async def test_auth_rejects_missing_or_foreign_origin(
    api_client: AsyncClient, operation: str, origin: str | None
) -> None:
    response = await api_client.post(
        '/api/v1/auth/' + operation,
        headers={'Origin': origin} if origin else {},
        json={},
    )
    assert (
        response.status_code == 403
        and response.json()['detail']['code'] == 'origin_not_allowed'
    )


async def test_logout_revokes_only_current_session_and_clears_cookies(
    api_client: AsyncClient, registered_user: dict
) -> None:
    current = await login(api_client)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url='http://testserver',
    ) as other:
        second = await login(other)
        response = await api_client.post(
            '/api/v1/auth/logout', headers=refresh_headers(current)
        )
        assert response.status_code == 204 and response.content == b''
        assert (
            api_client.cookies.get(REFRESH_COOKIE) is None
            and api_client.cookies.get(CSRF_COOKIE) is None
        )
        cleared = SimpleCookie()
        for header in response.headers.get_list('set-cookie'):
            cleared.load(header)
        assert (
            cleared[REFRESH_COOKIE]['path'] == REFRESH_PATH
            and cleared[REFRESH_COOKIE]['max-age'] == '0'
        )
        assert (
            cleared[CSRF_COOKIE]['path'] == '/'
            and cleared[CSRF_COOKIE]['max-age'] == '0'
        )
        assert (
            await api_client.get('/api/v1/me', headers=bearer(current))
        ).status_code == 401
        assert (
            await api_client.post(
                '/api/v1/auth/refresh', headers=refresh_headers(current)
            )
        ).status_code == 401
        assert (
            await other.get('/api/v1/me', headers=bearer(second))
        ).status_code == 200


@pytest.mark.parametrize('state', ['inactive', 'revoked', 'expired'])
async def test_user_and_session_state_is_checked_each_time(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    state: str,
) -> None:
    tokens = await login(api_client)
    if state == 'inactive':
        await db_connection.execute(
            update(User)
            .where(User.id == registered_user['id'])
            .values(is_active=False)
        )
    elif state == 'revoked':
        await db_connection.execute(
            update(AuthSession).values(revoked_at=utc_now())
        )
    else:
        await db_connection.execute(
            update(AuthSession).values(
                created_at=utc_now() - timedelta(days=8),
                expires_at=utc_now() - timedelta(days=1),
            )
        )
    assert (
        await api_client.get('/api/v1/me', headers=bearer(tokens))
    ).status_code == 401
    assert (
        await api_client.post(
            '/api/v1/auth/refresh', headers=refresh_headers(tokens)
        )
    ).status_code == 401
    if state == 'inactive':
        response = await api_client.post(
            '/api/v1/auth/login',
            data={'username': 'reader', 'password': PASSWORD},
            headers={'Origin': ORIGIN},
        )
        assert (
            response.status_code == 401
            and response.json()['detail']['code'] == 'invalid_credentials'
        )


async def test_password_change_revokes_every_session(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
) -> None:
    current = await login(api_client)
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url='http://testserver',
    ) as other:
        second = await login(other)
        response = await api_client.post(
            '/api/v1/auth/change-password',
            headers=bearer(current) | {'Origin': ORIGIN},
            json={
                'old_password': PASSWORD,
                'new_password': NEW_PASSWORD,
            },
        )
        assert response.status_code == 204 and response.content == b''
        assert api_client.cookies.get(REFRESH_COOKIE) is None
        assert all(
            row['revoked_at'] is not None
            for row in await sessions(db_connection)
        )
        assert (
            await api_client.get('/api/v1/me', headers=bearer(current))
        ).status_code == 401
        assert (
            await other.get('/api/v1/me', headers=bearer(second))
        ).status_code == 401
        assert (
            await other.post(
                '/api/v1/auth/refresh', headers=refresh_headers(second)
            )
        ).status_code == 401
    old_login = await api_client.post(
        '/api/v1/auth/login',
        data={'username': 'reader', 'password': PASSWORD},
        headers={'Origin': ORIGIN},
    )
    assert old_login.status_code == 401
    renewed = await login(api_client, password=NEW_PASSWORD)
    assert (
        await api_client.get('/api/v1/me', headers=bearer(renewed))
    ).status_code == 200
    stored = await db_connection.scalar(
        select(User.password).where(User.id == registered_user['id'])
    )
    assert verify_password(NEW_PASSWORD, stored) and not verify_password(
        PASSWORD, stored
    )


@pytest.mark.parametrize(
    'old, new, expected',
    [
        ('wrong-password', NEW_PASSWORD, 401),
        (PASSWORD, 'tiny', 422),
        (PASSWORD, PASSWORD, 422),
    ],
)
async def test_wrong_or_invalid_password_change_is_safe(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    old: str,
    new: str,
    expected: int,
) -> None:
    tokens = await login(api_client)
    response = await api_client.post(
        '/api/v1/auth/change-password',
        headers=bearer(tokens) | {'Origin': ORIGIN},
        json={
            'old_password': old,
            'new_password': new,
        },
    )
    assert (
        response.status_code == expected
        and old not in response.text
        and new not in response.text
    )
    assert (await sessions(db_connection))[0]['revoked_at'] is None
    assert (
        await api_client.get('/api/v1/me', headers=bearer(tokens))
    ).status_code == 200


async def test_secure_cookie_flags_on_https(
    api_client: AsyncClient, registered_user: dict, auth_settings
) -> None:
    secure_settings = auth_settings.model_copy(
        update={
            'app_env': 'production',
            'auth_cookie_secure': True,
            'auth_allowed_origins': ['https://testserver'],
        }
    )
    app.dependency_overrides[get_settings] = lambda: secure_settings
    api_client.base_url = 'https://testserver'
    tokens = await login(api_client, origin='https://testserver')
    response = await api_client.post(
        '/api/v1/auth/refresh',
        headers={
            'Origin': 'https://testserver',
            'X-CSRF-Token': tokens['csrf'],
        },
    )
    assert response.status_code == 200
    for header in response.headers.get_list('set-cookie'):
        assert 'Secure' in header and 'Domain=' not in header
    api_client.base_url = 'http://testserver'
    assert (
        await api_client.post(
            '/api/v1/auth/refresh',
            headers={
                'Origin': 'https://testserver',
                'X-CSRF-Token': api_client.cookies.get(CSRF_COOKIE),
            },
        )
    ).status_code == 401


@pytest.mark.parametrize(
    'authenticated, expected', [(False, 401), (True, 403)]
)
async def test_catalog_writes_require_admin(
    api_client: AsyncClient,
    registered_user: dict,
    authenticated: bool,
    expected: int,
) -> None:
    headers = bearer(await login(api_client)) if authenticated else {}
    bodies = {
        'categories': {'name': 'Категория'},
        'authors': {'full_name': 'Автор'},
        'books': {
            'title': 'Книга',
            'description': 'Описание',
            'author_ids': [1],
            'category_ids': [1],
        },
    }
    for resource, data in bodies.items():
        assert (await api_client.get('/api/v1/' + resource)).status_code == 200
        assert (
            await api_client.post(
                '/api/v1/' + resource, headers=headers, json=data
            )
        ).status_code == expected
        assert (
            await api_client.patch(
                f'/api/v1/{resource}/1', headers=headers, json={}
            )
        ).status_code == expected
        assert (
            await api_client.delete(f'/api/v1/{resource}/1', headers=headers)
        ).status_code == expected


@pytest.mark.parametrize('environment', ['test', 'production'])
async def test_roles_come_from_database_and_admin_can_commit_catalog_changes(
    api_client: AsyncClient,
    registered_user: dict,
    db_connection: AsyncConnection,
    auth_settings,
    environment: str,
) -> None:
    tokens = await login(api_client)
    if environment == 'production':
        app.dependency_overrides[get_settings] = lambda: (
            auth_settings.model_copy(
                update={
                    'app_env': 'production',
                    'auth_cookie_secure': True,
                    'auth_allowed_origins': ['https://testserver'],
                }
            )
        )
    key = auth_settings.jwt_secret_key.get_secret_value()
    claims = jwt.decode(tokens['access'], key, algorithms=['HS256'])
    forged_role = jwt.encode(
        claims | {'role': 'admin'}, key, algorithm='HS256'
    )
    assert (
        await api_client.post(
            '/api/v1/categories',
            headers={'Authorization': 'Bearer ' + forged_role},
            json={'name': 'Нет'},
        )
    ).status_code == 403
    await db_connection.execute(
        update(User)
        .where(User.id == registered_user['id'])
        .values(role=Role.admin)
    )
    headers = bearer(tokens)
    category = await api_client.post(
        '/api/v1/categories', headers=headers, json={'name': 'Категория'}
    )
    author = await api_client.post(
        '/api/v1/authors', headers=headers, json={'full_name': 'Автор'}
    )
    assert category.status_code == author.status_code == 201
    category_id, author_id = category.json()['id'], author.json()['id']
    assert (
        await api_client.patch(
            f'/api/v1/authors/{author_id}',
            headers=headers,
            json={'biography': 'Биография'},
        )
    ).status_code == 200
    assert (
        await api_client.patch(
            f'/api/v1/categories/{category_id}',
            headers=headers,
            json={'name': 'Другая'},
        )
    ).status_code == 200
    book = await api_client.post(
        '/api/v1/books',
        headers=headers,
        json={
            'title': 'Книга',
            'description': 'Описание',
            'author_ids': [author_id],
            'category_ids': [category_id],
        },
    )
    assert book.status_code == 201
    url = f"/api/v1/books/{book.json()['id']}"
    assert (
        await api_client.patch(
            url, headers=headers, json={'publication_year': 2026}
        )
    ).status_code == 200
    assert (await api_client.delete(url, headers=headers)).status_code == 204
    assert (
        await api_client.delete(
            f'/api/v1/authors/{author_id}', headers=headers
        )
    ).status_code == 409
    await db_connection.execute(
        update(User)
        .where(User.id == registered_user['id'])
        .values(role=Role.user)
    )
    assert (
        await api_client.post(
            '/api/v1/categories', headers=headers, json={'name': 'Запрещено'}
        )
    ).status_code == 403
