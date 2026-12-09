import logging
import os
from asyncio import CancelledError
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from typing import BinaryIO

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings
from app.core.exceptions import ApplicationError, NotFoundError
from app.db.types import utc_now
from app.repositories.books import BookRepository
from app.schemas.book import BookSummary
from app.storage.pdf import PdfStorage

logger = logging.getLogger(__name__)


class BookContentService:
    def __init__(self, db: AsyncSession, settings: Settings) -> None:
        self.db = db
        self.books = BookRepository(db)
        self.storage = PdfStorage(settings.media_root)
        self.max_bytes = settings.pdf_max_bytes

    async def replace(self, book_id: int, source: BinaryIO) -> BookSummary:
        new_key = await run_in_threadpool(
            self.storage.save,
            source,
            self.max_bytes,
        )
        ready_to_commit = False

        try:
            async with self.db.begin():
                book = await self.books.get_by_id(book_id, for_update=True)

                if book is None:
                    raise NotFoundError(
                        'book_not_found',
                        'Книга не найдена.',
                    )

                old_key = book.content_path
                book.content_path = new_key
                book.updated_at = utc_now()

                await self.db.flush()

                result = BookSummary.model_validate(book)
                ready_to_commit = True
        except (Exception, CancelledError) as error:
            commit_uncertain = isinstance(error, CancelledError) or (
                isinstance(error, DBAPIError) and error.connection_invalidated
            )
            if ready_to_commit and commit_uncertain:
                logger.warning(
                    'Результат фиксации PDF неизвестен. Новый файл сохранён.',
                )
            else:
                await run_in_threadpool(self.storage.remove, new_key)

            raise

        if old_key is not None:
            await run_in_threadpool(self.storage.remove, old_key)

        return result

    @asynccontextmanager
    async def open_content(
        self,
        book_id: int,
    ) -> AsyncIterator[tuple[BinaryIO, int]]:
        async with AsyncExitStack() as files:
            async with self.db.begin():
                key = await self.books.get_readable_content_key(book_id)

                if key is None:
                    raise self._not_found()

                try:
                    file = await run_in_threadpool(self.storage.open, key)
                    files.push_async_callback(run_in_threadpool, file.close)
                    stat = await run_in_threadpool(os.fstat, file.fileno())
                except FileNotFoundError:
                    raise self._not_found() from None
                except OSError:
                    logger.exception('Ошибка чтения PDF из хранилища.')
                    raise ApplicationError(
                        'pdf_storage_error',
                        'Не удалось открыть PDF.',
                    ) from None

            yield file, stat.st_size

    @staticmethod
    def _not_found() -> NotFoundError:
        return NotFoundError(
            'book_content_not_found', 'Текст книги недоступен.'
        )
