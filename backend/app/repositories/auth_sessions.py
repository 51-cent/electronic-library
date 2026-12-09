from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuthSession


class AuthSessionRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_by_id(
        self, session_id: UUID, *, for_update: bool = False
    ) -> AuthSession | None:
        query = select(AuthSession).where(AuthSession.id == session_id)

        if for_update:
            query = query.with_for_update().execution_options(
                populate_existing=True
            )

        return await self.db.scalar(query)

    async def get_by_refresh_hash(self, token_hash: str) -> AuthSession | None:
        return await self.db.scalar(
            select(AuthSession).where(
                AuthSession.refresh_token_hash == token_hash
            )
        )

    async def add(self, session: AuthSession) -> AuthSession:
        self.db.add(session)
        await self.db.flush()

        return session

    async def revoke_all(self, user_id: int, revoked_at: datetime) -> None:
        await self.db.execute(
            update(AuthSession)
            .where(
                AuthSession.user_id == user_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=revoked_at)
        )
