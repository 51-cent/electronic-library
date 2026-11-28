from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import logging
import os
from typing import BinaryIO

from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import ApplicationError, NotFoundError
from app.db.types import utc_now
from app.repositories.books import BookRepository
from app.schemas.book import BookSummary
from app.storage.pdf import PdfStorage

logger = logging.getLogger(__name__)


class BookContentService:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.books = BookRepository(db)
        self.storage = PdfStorage(settings.media_root)
        self.max_bytes = settings.pdf_max_bytes

    def replace(self, book_id: int, source: BinaryIO) -> BookSummary:
        new_key = self.storage.save(source, self.max_bytes)
        ready_to_commit = False

        try:
            with self.db.begin():
                book = self.books.get_by_id(book_id, for_update=True)

                if book is None:
                    raise NotFoundError('book_not_found', 'Книга не найдена.')

                old_key = book.content_path
                book.content_path = new_key
                book.updated_at = utc_now()

                self.db.flush()

                result = BookSummary.model_validate(book)
                ready_to_commit = True
        except Exception as error:
            if ready_to_commit and isinstance(error, DBAPIError) and error.connection_invalidated:
                logger.warning('Результат фиксации PDF неизвестен. Новый файл сохранён для проверки.')
            else:
                self.storage.remove(new_key)

            raise

        if old_key is not None:
            self.storage.remove(old_key)

        return result

    @contextmanager
    def open_content(self, book_id: int) -> Iterator[tuple[BinaryIO, int]]:
        with ExitStack() as files:
            with self.db.begin():
                key = self.books.get_readable_content_key(book_id)

                if key is None:
                    raise self._not_found()

                try:
                    file = files.enter_context(self.storage.open(key))
                    size = os.fstat(file.fileno()).st_size
                except FileNotFoundError:
                    raise self._not_found() from None
                except OSError:
                    logger.exception('Ошибка чтения PDF из хранилища.')
                    raise ApplicationError('pdf_storage_error', 'Не удалось открыть PDF.') from None
                
            yield file, size

    @staticmethod
    def _not_found() -> NotFoundError:
        return NotFoundError('book_content_not_found', 'Текст книги недоступен.')
