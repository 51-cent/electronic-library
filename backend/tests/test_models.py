"""Проверки ORM и SQL для MySQL без изменения рабочей базы."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlalchemy.dialects.mysql import dialect
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db.base import Base
from app.db.types import UTCDateTime
from app.enum.book import ReadingStatus, Status
from app.models import Author, Book, Category, Review, User, UserBook


def test_relationships_connect_entities_in_both_directions() -> None:
    configure_mappers()
    user = User(
        username='reader',
        first_name='Иван',
        last_name='Иванов',
        password='hash',
    )
    author = Author(full_name='Автор')
    category = Category(name='Роман')
    book = Book(
        title='Книга',
        description='Описание',
        authors=[author],
        categories=[category],
    )
    entry = UserBook(
        user=user, book=book, reading_status=ReadingStatus.reading
    )
    review = Review(user=user, book=book, rating=5)

    assert book in author.books and book in category.books
    assert entry in user.library and entry in book.library_entries
    assert review in user.reviews and review in book.reviews


def test_all_tables_and_indexes_compile_for_mysql() -> None:
    assert set(Base.metadata.tables) == {
        'users',
        'auth_sessions',
        'authors',
        'categories',
        'books',
        'book_authors',
        'book_categories',
        'user_books',
        'reviews',
    }
    for table in Base.metadata.sorted_tables:
        sql = str(CreateTable(table).compile(dialect=dialect()))
        assert 'CREATE TABLE' in sql
        for index in table.indexes:
            assert 'CREATE' in str(
                CreateIndex(index).compile(dialect=dialect())
            )

    assert "ENUM('planned','reading','finished')" in str(
        CreateTable(UserBook.__table__).compile(dialect=dialect())
    )
    assert 'DATETIME(6)' in str(
        CreateTable(Book.__table__).compile(dialect=dialect())
    )


def test_history_and_unique_reviews_are_protected_in_database_definition() -> (
    None
):
    review_constraints = Review.__table__.constraints
    assert any(
        isinstance(item, UniqueConstraint)
        and set(item.columns.keys()) == {'user_id', 'book_id'}
        for item in review_constraints
    )
    assert any(
        isinstance(item, CheckConstraint)
        and 'rating BETWEEN 1 AND 5' in str(item.sqltext)
        for item in review_constraints
    )
    assert any(
        isinstance(item, CheckConstraint)
        and 'finished_at IS NOT NULL' in str(item.sqltext)
        for item in UserBook.__table__.constraints
    )
    assert set(UserBook.__table__.primary_key.columns.keys()) == {
        'user_id',
        'book_id',
    }


def test_timestamps_use_callable_defaults_and_update_handler() -> None:
    for model in (User, Book, Review, UserBook):
        column = model.__table__.c.created_at
        assert not column.nullable and column.default.is_callable
    for model in (Book, Review, UserBook):
        column = model.__table__.c.updated_at
        assert not column.nullable and column.onupdate.is_callable


def test_datetime_roundtrip_converts_timezone_without_losing_instant() -> None:
    value = datetime(2026, 11, 16, 15, 30, tzinfo=timezone(timedelta(hours=3)))
    column_type = UTCDateTime()
    stored = column_type.process_bind_param(value, dialect())
    assert stored == datetime(2026, 11, 16, 12, 30)
    restored = column_type.process_result_value(stored, dialect())
    assert restored == value and restored.tzinfo is UTC
    with pytest.raises(ValueError, match='часовой пояс'):
        column_type.process_bind_param(datetime(2026, 11, 16), dialect())
    assert column_type.process_bind_param(None, dialect()) is None
    assert column_type.process_result_value(None, dialect()) is None


def test_archiving_disables_content_and_preserves_library_links() -> None:
    book = Book(
        title='Книга',
        description='Описание',
        status=Status.active,
        content_path='private/book.pdf',
    )
    entry = UserBook(
        book=book,
        reading_status=ReadingStatus.finished,
        finished_at=datetime.now(UTC),
    )
    assert book.has_content and not book.is_archived
    book.deleted_at = datetime.now(UTC)
    assert not book.has_content and book.is_archived
    assert entry in book.library_entries
    book.deleted_at = None
    book.status = Status.unavailable
    assert not book.has_content
