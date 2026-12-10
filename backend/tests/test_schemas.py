"""Проверки значимых границ API: валидация, PATCH и закрытые поля."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.enum.book import ReadingStatus, Status
from app.enum.user import Role
from app.models import (
    Author,
    AuthSession,
    Book,
    Category,
    Review,
    User,
    UserBook,
)
from app.schemas.auth_session import AuthSessionRead
from app.schemas.author import AuthorUpdate
from app.schemas.book import BookCreate, BookRead, BookUpdate
from app.schemas.category import CategoryUpdate
from app.schemas.review import ReviewCreate, ReviewRead, ReviewUpdate
from app.schemas.user import UserCreate, UserRead, UserUpdate
from app.schemas.user_book import UserBookRead, UserBookUpdate


def book_data(**changes: object) -> dict:
    return (
        dict(
            title=' Книга ',
            description='Описание',
            author_ids=[1],
            category_ids=[2],
        )
        | changes
    )


def test_book_validation_normalizes_values_and_relations() -> None:
    data = BookCreate(**book_data(isbn='978-5-17-118366-0'))
    assert data.title == 'Книга' and data.isbn == '9785171183660'
    assert data.status is Status.active


@pytest.mark.parametrize('schema', [BookCreate, BookUpdate])
def test_title_length_matches_updated_database_model(schema) -> None:
    limit = Book.__table__.c.title.type.length
    data = (
        book_data(title='Я' * limit)
        if schema is BookCreate
        else {'title': 'Я' * limit}
    )
    assert len(schema(**data).title) == limit
    with pytest.raises(ValidationError):
        schema(**(data | {'title': 'Я' * (limit + 1)}))


@pytest.mark.parametrize(
    'changes',
    [
        {'title': ' '},
        {'author_ids': []},
        {'category_ids': []},
        {'author_ids': [1, 1]},
        {'category_ids': [0]},
        {'isbn': '9785171183661'},
        {'isbn': '123'},
        {'publication_year': 0},
        {'publication_year': 10000},
        {'cover_url': 'file:///private/file'},
        {'content_path': 'private/book.pdf'},
        {'deleted_at': None},
        {'status': 'deleted'},
    ],
)
def test_invalid_book_input_is_rejected(changes: dict) -> None:
    with pytest.raises(ValidationError):
        BookCreate(**book_data(**changes))


@pytest.mark.parametrize(
    'schema, field',
    [
        (BookUpdate, 'title'),
        (BookUpdate, 'author_ids'),
        (BookUpdate, 'status'),
        (AuthorUpdate, 'full_name'),
        (CategoryUpdate, 'name'),
        (UserUpdate, 'first_name'),
        (UserUpdate, 'email'),
        (ReviewUpdate, 'rating'),
    ],
)
def test_patch_distinguishes_omitted_fields_from_forbidden_null(
    schema, field: str
) -> None:
    assert schema().model_dump(exclude_unset=True) == {}
    with pytest.raises(ValidationError):
        schema(**{field: None})


def test_patch_can_clear_nullable_fields() -> None:
    assert BookUpdate(isbn=None, cover_url=None).model_dump(
        exclude_unset=True
    ) == {
        'isbn': None,
        'cover_url': None,
    }
    assert ReviewUpdate(text=None).model_dump(exclude_unset=True) == {
        'text': None
    }
    assert UserUpdate(email='reader@example.com').model_dump(
        exclude_unset=True
    ) == {
        'email': 'reader@example.com',
    }


def test_registration_does_not_assign_role_or_serialize_password() -> None:
    values = dict(
        username=' Reader_1 ',
        first_name=' Иван ',
        last_name='Иванов',
        email='reader@example.com',
        password='a_long_password',
    )
    data = UserCreate(**values)
    assert data.username == 'reader_1' and data.first_name == 'Иван'
    assert data.password.get_secret_value() == 'a_long_password'
    assert 'password' not in data.model_dump()
    assert 'a_long_password' not in data.model_dump_json()
    for forbidden in ('role', 'is_active', 'id'):
        with pytest.raises(ValidationError):
            UserCreate(**values, **{forbidden: 'admin'})
    with pytest.raises(ValidationError):
        UserCreate(**(values | {'password': 'short'}))
    with pytest.raises(ValidationError):
        UserCreate(
            **{key: value for key, value in values.items() if key != 'email'}
        )


@pytest.mark.parametrize('rating', [0, 6, 1.5, True, '5'])
def test_review_requires_integer_rating_between_one_and_five(
    rating: object,
) -> None:
    with pytest.raises(ValidationError):
        ReviewCreate(rating=rating)


def test_user_cannot_set_ownership_or_finished_timestamp() -> None:
    for field, value in [('user_id', 7), ('finished_at', datetime.now(UTC))]:
        with pytest.raises(ValidationError):
            UserBookUpdate(reading_status='finished', **{field: value})
    with pytest.raises(ValidationError):
        ReviewCreate(rating=5, user_id=7)
    assert (
        UserBookUpdate(reading_status='finished').reading_status
        is ReadingStatus.finished
    )


def test_read_schemas_omit_private_orm_fields() -> None:
    now = datetime.now(UTC)
    user = User(
        id=1,
        username='reader',
        first_name='Иван',
        last_name='Иванов',
        password='private_hash',
        email='reader@example.com',
        role=Role.user,
        is_active=True,
        created_at=now,
    )
    book = Book(
        id=2,
        title='Книга',
        description='Описание',
        status=Status.active,
        isbn=None,
        publication_year=None,
        cover_url=None,
        content_path='private/book.pdf',
        created_at=now,
        updated_at=now,
        deleted_at=None,
        authors=[
            Author(id=1, full_name='Автор', birth_year=None, biography=None)
        ],
        categories=[Category(id=1, name='Роман')],
    )
    review = Review(
        id=1,
        user=user,
        book=book,
        book_id=2,
        rating=5,
        text=None,
        created_at=now,
        updated_at=now,
    )
    entry = UserBook(
        user_id=1,
        book_id=2,
        user=user,
        book=book,
        is_favorite=True,
        reading_status=ReadingStatus.reading,
        finished_at=None,
        created_at=now,
        updated_at=now,
    )
    session = AuthSession(
        id=uuid4(),
        user_id=1,
        refresh_token_hash='a' * 64,
        created_at=now,
        expires_at=now + timedelta(days=7),
        revoked_at=None,
    )

    user_result = UserRead.model_validate(user).model_dump(mode='json')
    assert 'password' not in user_result
    book_result = BookRead.model_validate(book).model_dump(mode='json')
    assert 'content_path' not in book_result and book_result['has_content']
    assert book_result['authors'][0]['full_name'] == 'Автор'
    assert 'books' not in book_result['authors'][0]
    assert (
        'email' not in ReviewRead.model_validate(review).model_dump()['user']
    )
    assert UserBookRead.model_validate(entry).book.id == 2
    assert (
        'refresh_token_hash'
        not in AuthSessionRead.model_validate(session).model_dump()
    )
    assert user_result['created_at'].endswith('Z')
