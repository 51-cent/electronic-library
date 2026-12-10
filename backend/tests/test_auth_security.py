"""Криптография, конфигурация и ошибки без обращения к MySQL."""

from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    create_csrf_token,
    create_refresh_token,
    decode_access_token,
    hash_refresh_token,
    valid_refresh_token,
    verify_csrf_token,
)
from app.db.types import utc_now
from app.schemas.auth import PasswordChange, TokenRead

KEY = 'test-signing-key-' + '0123456789abcdef' * 4


def claims(**changes) -> dict:
    now = utc_now()
    return {
        'sub': '42',
        'sid': str(uuid4()),
        'iat': int(now.timestamp()),
        'exp': int((now + timedelta(minutes=15)).timestamp()),
    } | changes


def test_access_token_has_explicit_algorithm_session_and_unique_id() -> None:
    session_id = uuid4()
    now = utc_now()
    first = create_access_token(
        42, session_id, KEY, now, now + timedelta(minutes=15)
    )
    second = create_access_token(
        42, session_id, KEY, now, now + timedelta(minutes=15)
    )
    assert first != second
    result = decode_access_token(first, KEY)
    assert result.user_id == 42 and result.session_id == session_id
    data = jwt.decode(first, KEY, algorithms=['HS256'])
    assert {'sub', 'sid', 'iat', 'exp', 'jti'} <= set(data)
    assert 'role' not in data and 'password' not in data


@pytest.mark.parametrize(
    'changes',
    [
        {'sub': '0'},
        {'sub': '-1'},
        {'sub': '01'},
        {'sub': '2147483648'},
        {'sub': 'invalid'},
        {'sub': 42},
        {'sid': 'bad-uuid'},
        {'sid': 42},
        {'iat': True},
        {'exp': True},
        {'iat': []},
        {'exp': []},
        {'exp': float('inf')},
        {'exp': 1},
        {'iat': int((utc_now() + timedelta(days=1)).timestamp())},
    ],
)
def test_invalid_access_claims(changes: dict) -> None:
    token = jwt.encode(claims(**changes), KEY, algorithm='HS256')
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token, KEY)


@pytest.mark.parametrize('missing', ['sub', 'sid', 'iat', 'exp'])
def test_required_access_claims(missing: str) -> None:
    data = claims()
    data.pop(missing)
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(jwt.encode(data, KEY, algorithm='HS256'), KEY)


def test_wrong_signature_algorithm_and_oversized_token() -> None:
    for token in [
        jwt.encode(
            claims(),
            'different-key-0123456789-abcdef-abcdef',
            algorithm='HS256',
        ),
        jwt.encode(claims(), KEY, algorithm='HS512'),
        jwt.encode(claims(), None, algorithm='none'),
        'not-a-jwt',
        'x' * 4097,
    ]:
        with pytest.raises(jwt.InvalidTokenError):
            decode_access_token(token, KEY)


def test_refresh_randomness_hash_and_format() -> None:
    first, second = create_refresh_token(), create_refresh_token()
    assert first != second and valid_refresh_token(first) and len(first) == 43
    hashed = hash_refresh_token(first)
    assert (
        len(hashed) == 64
        and first not in hashed
        and hashed != hash_refresh_token(second)
    )
    assert all(
        not valid_refresh_token(value)
        for value in [None, '', 'x' * 42, 'я' * 43]
    )


def test_csrf_signature_is_bound_to_session_and_header() -> None:
    session_id = uuid4()
    csrf = create_csrf_token(session_id, KEY)
    assert verify_csrf_token(session_id, csrf, csrf, KEY)
    assert not verify_csrf_token(uuid4(), csrf, csrf, KEY)
    assert not verify_csrf_token(session_id, csrf, csrf, 'other-key')
    assert not verify_csrf_token(session_id, csrf, None, KEY)
    assert not verify_csrf_token(
        session_id, csrf, create_csrf_token(session_id, KEY), KEY
    )
    forged = 'x' * 43 + '.' + '0' * 64
    assert not verify_csrf_token(session_id, forged, forged, KEY)
    assert not verify_csrf_token(session_id, 'я' * 108, 'я' * 108, KEY)


def test_password_change_does_not_serialize_secrets() -> None:
    data = PasswordChange(
        old_password='old-secret-password', new_password='new-secret-password'
    )
    assert data.model_dump() == {} and 'secret-password' not in repr(data)
    with pytest.raises(ValidationError):
        PasswordChange(
            old_password='same-secret-password',
            new_password='same-secret-password',
        )
    assert 'access-token-value' not in repr(
        TokenRead(access_token='access-token-value', expires_in=900)
    )


def settings(**changes) -> Settings:
    return Settings(
        _env_file=None,
        **(
            {
                'mysql_host': '127.0.0.1',
                'mysql_database': 'example',
                'mysql_user': 'example',
                'mysql_password': 'test-db-password',
                'jwt_secret_key': KEY,
            }
            | changes
        ),
    )


@pytest.mark.parametrize(
    'changes',
    [
        {'jwt_secret_key': 'short'},
        {'access_token_minutes': 0},
        {'refresh_token_days': 31},
        {'auth_allowed_origins': []},
        {'auth_allowed_origins': ['null']},
        {'auth_allowed_origins': ['http://user:password@example.com']},
        {'auth_allowed_origins': ['http://example.com/path']},
        {'auth_allowed_origins': ['http://example.com:bad']},
        {'app_env': 'production'},
        {'app_env': 'production', 'auth_cookie_secure': True},
    ],
)
def test_invalid_auth_settings(changes: dict) -> None:
    with pytest.raises(ValidationError) as error:
        settings(**changes)
    assert 'test-db-password' not in str(error.value)


def test_production_requires_https_and_canonical_origins() -> None:
    result = settings(
        app_env='production',
        auth_cookie_secure=True,
        auth_allowed_origins=[
            'https://EXAMPLE.com:443',
            'https://example.com',
        ],
    )
    assert result.auth_allowed_origins == ['https://example.com']


def test_auth_routes_are_documented_as_oauth2() -> None:
    from app.main import app

    schema = app.openapi()
    for path in ['register', 'login', 'refresh', 'logout', 'change-password']:
        assert 'post' in schema['paths']['/api/v1/auth/' + path]
    scheme = schema['components']['securitySchemes']['OAuth2PasswordBearer']
    assert scheme['flows']['password']['tokenUrl'] == '/api/v1/auth/login'
    assert (
        'application/x-www-form-urlencoded'
        in schema['paths']['/api/v1/auth/login']['post']['requestBody'][
            'content'
        ]
    )
    assert schema['paths']['/api/v1/me']['get']['security'] == [
        {'OAuth2PasswordBearer': []}
    ]


async def test_validation_response_hides_password_input(auth_settings) -> None:
    from app.core.config import get_settings
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: auth_settings
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url='http://testserver',
        ) as client:
            response = await client.post(
                '/api/v1/auth/register',
                headers={'Origin': 'http://testserver'},
                json={
                    'username': 'reader',
                    'first_name': 'Имя',
                    'last_name': 'Фамилия',
                    'email': 'reader@example.com',
                    'password': 'tiny',
                },
            )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
    assert isinstance(response.json()['detail'], list)
    assert 'tiny' not in response.text
    assert all('input' not in item for item in response.json()['detail'])
