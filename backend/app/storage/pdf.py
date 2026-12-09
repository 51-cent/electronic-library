import logging
import os
import re
from pathlib import Path
from shutil import copyfileobj
from tempfile import NamedTemporaryFile, TemporaryFile
from typing import BinaryIO
from uuid import uuid4

from app.core.exceptions import (
    ApplicationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)

PDF_CHUNK_SIZE = 64 * 1024
PDF_HEADER = re.compile(rb'%PDF-(?:1\.[0-7]|2\.0)')
PDF_KEY = re.compile(r'[0-9a-f]{32}\.pdf')
logger = logging.getLogger(__name__)


class PdfStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, source: BinaryIO, max_bytes: int) -> str:
        key = f'{uuid4().hex}.pdf'
        temporary_path = None

        try:
            if PDF_HEADER.fullmatch(source.read(8)) is None:
                raise UnsupportedMediaTypeError(
                    'invalid_pdf_signature', 'Ожидается файл с заголовком PDF.'
                )

            source.seek(0)

            self.root.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                dir=self.root, suffix='.part', delete=False
            ) as temporary:
                temporary_path = Path(temporary.name)
                size = 0

                while chunk := source.read(PDF_CHUNK_SIZE):
                    size += len(chunk)

                    if size > max_bytes:
                        raise PayloadTooLargeError(
                            'pdf_too_large',
                            f'Размер PDF ограничен {max_bytes} байтами.',
                        )

                    temporary.write(chunk)

            temporary_path.replace(self.root / key)

            return key
        except OSError:
            logger.exception('Ошибка записи PDF в хранилище.')
            raise ApplicationError(
                'pdf_storage_error', 'Не удалось сохранить PDF.'
            ) from None
        finally:
            if temporary_path is not None:
                self._unlink(temporary_path)

    def open(self, key: str) -> BinaryIO:
        path = self._path(key)

        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError('PDF не найден.')

        if os.name != 'nt':
            return path.open('rb')

        snapshot = TemporaryFile(mode='w+b')
        try:
            with path.open('rb') as source:
                copyfileobj(source, snapshot, PDF_CHUNK_SIZE)
            snapshot.seek(0)
        except BaseException:
            snapshot.close()
            raise
        return snapshot

    def remove(self, key: str) -> None:
        try:
            path = self._path(key)
        except FileNotFoundError:
            return
        self._unlink(path)

    def _path(self, key: str) -> Path:
        if PDF_KEY.fullmatch(key) is None:
            raise FileNotFoundError('Недопустимый ключ PDF.')
        return self.root / key

    @staticmethod
    def _unlink(path: Path) -> None:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            logger.warning(
                'Не удалось удалить файл PDF из хранилища.', exc_info=True
            )
