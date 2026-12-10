"""Ротация и смена пароля на независимых соединениях MySQL."""

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.core.exceptions import AuthenticationError
from app.core.security import hash_refresh_token
from app.models import AuthSession
from app.repositories.auth_sessions import AuthSessionRepository
from app.repositories.users import UserRepository
from app.schemas.auth import PasswordChange
from app.schemas.user import UserCreate
from app.services.auth import AuthService, RefreshCredentials

pytestmark = [pytest.mark.mysql, pytest.mark.usefixtures('command_database')]
PASSWORD = 'concurrency-password-123'


async def prepare(engine: AsyncEngine, settings):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        service = AuthService(db, settings)
        await service.register(
            UserCreate(
                username='concurrent_reader',
                first_name='Имя',
                last_name='Фамилия',
                email='concurrent@example.com',
                password=PASSWORD,
            )
        )
        tokens = await service.login('concurrent_reader', PASSWORD)
        principal = await service.authenticate_access(
            tokens.token.access_token
        )
    return tokens, principal


async def test_only_one_parallel_refresh_succeeds(
    async_engine: AsyncEngine,
    auth_settings,
    monkeypatch,
) -> None:
    tokens, _principal = await prepare(async_engine, auth_settings)
    credentials = RefreshCredentials(
        tokens.refresh_token, tokens.csrf_token, tokens.csrf_token
    )
    barrier = asyncio.Barrier(2)
    original = AuthSessionRepository.get_by_refresh_hash

    async def read_before_lock(self, token_hash):
        candidate = await original(self, token_hash)
        await barrier.wait()
        return candidate

    monkeypatch.setattr(
        AuthSessionRepository, 'get_by_refresh_hash', read_before_lock
    )

    async def refresh():
        async with AsyncSession(async_engine, expire_on_commit=False) as db:
            try:
                return await AuthService(db, auth_settings).refresh(
                    credentials
                )
            except AuthenticationError:
                return None

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        first = tasks.create_task(refresh())
        second = tasks.create_task(refresh())
    monkeypatch.setattr(AuthSessionRepository, 'get_by_refresh_hash', original)
    results = [first.result(), second.result()]
    winners = [result for result in results if result is not None]
    assert len(winners) == 1
    winner = winners[0]
    async with AsyncSession(async_engine) as db:
        session = (await db.scalars(select(AuthSession))).one()
        assert session.refresh_token_hash == hash_refresh_token(
            winner.refresh_token
        )
        assert (
            session.expires_at == tokens.refresh_expires_at
            and session.revoked_at is None
        )
    async with AsyncSession(async_engine) as db:
        renewed = await AuthService(db, auth_settings).refresh(
            RefreshCredentials(
                winner.refresh_token,
                winner.csrf_token,
                winner.csrf_token,
            )
        )
        assert renewed.refresh_token != winner.refresh_token


async def test_password_change_rechecks_session_after_authentication(
    async_engine: AsyncEngine,
    auth_settings,
) -> None:
    _tokens, principal = await prepare(async_engine, auth_settings)
    async with AsyncSession(async_engine) as db:
        service = AuthService(db, auth_settings)
        await service.change_password(
            principal,
            PasswordChange(
                old_password=PASSWORD, new_password='changed-password-123'
            ),
        )
    async with AsyncSession(async_engine) as db:
        with pytest.raises(AuthenticationError):
            await AuthService(db, auth_settings).change_password(
                principal,
                PasswordChange(
                    old_password='changed-password-123',
                    new_password='another-password-123',
                ),
            )


async def test_login_with_old_password_waits_for_password_change(
    async_engine: AsyncEngine,
    auth_settings,
    monkeypatch,
) -> None:
    _tokens, principal = await prepare(async_engine, auth_settings)
    locked, release, login_attempted = (
        asyncio.Event(),
        asyncio.Event(),
        asyncio.Event(),
    )
    original_by_id = UserRepository.get_by_id
    original_by_name = UserRepository.get_by_username

    async def hold_user(self, user_id, *, for_update=False):
        user = await original_by_id(self, user_id, for_update=for_update)
        if for_update:
            locked.set()
            await release.wait()
        return user

    async def login_query(self, username, *, for_update=False):
        if for_update:
            login_attempted.set()
        return await original_by_name(self, username, for_update=for_update)

    monkeypatch.setattr(UserRepository, 'get_by_id', hold_user)
    monkeypatch.setattr(UserRepository, 'get_by_username', login_query)

    async def change_password():
        async with AsyncSession(async_engine) as db:
            await AuthService(db, auth_settings).change_password(
                principal,
                PasswordChange(
                    old_password=PASSWORD, new_password='changed-password-123'
                ),
            )

    async def login():
        async with AsyncSession(async_engine) as db:
            try:
                await AuthService(db, auth_settings).login(
                    'concurrent_reader', PASSWORD
                )
                return True
            except AuthenticationError:
                return False

    async with asyncio.timeout(15), asyncio.TaskGroup() as tasks:
        tasks.create_task(change_password())
        await locked.wait()
        login_task = tasks.create_task(login())
        await login_attempted.wait()
        release.set()
    assert login_task.result() is False
    async with AsyncSession(async_engine) as db:
        sessions = await db.scalars(select(AuthSession))
        assert all(session.revoked_at is not None for session in sessions)
