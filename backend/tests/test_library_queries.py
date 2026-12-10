"""Входные схемы личной библиотеки и описание её HTTP-контракта."""

import pytest
from pydantic import ValidationError

from app.enum.book import ReadingStatus
from app.main import app
from app.schemas.user_book import LibraryQuery


def test_library_query_defaults_and_false_filter() -> None:
    defaults = LibraryQuery()
    assert defaults.page == 1 and defaults.page_size == 20
    assert defaults.reading_status is None and defaults.is_favorite is None
    query = LibraryQuery(reading_status='finished', is_favorite='false')
    assert (
        query.reading_status is ReadingStatus.finished
        and query.is_favorite is False
    )


@pytest.mark.parametrize(
    'data',
    [
        {'reading_status': 'active'},
        {'reading_status': ''},
        {'is_favorite': 'perhaps'},
        {'page': 0},
        {'page_size': 101},
        {'user_id': 1},
        {'book_id': 1},
        {'sort_by': 'password'},
    ],
)
def test_invalid_library_query(data: dict) -> None:
    with pytest.raises(ValidationError):
        LibraryQuery(**data)


def test_library_openapi_contract() -> None:
    paths = app.openapi()['paths']
    for resource in ('library', 'favorites'):
        operation = paths[f'/api/v1/me/{resource}']['get']
        assert 'requestBody' not in operation
        assert operation['security'] == [{'OAuth2PasswordBearer': []}]
        parameters = {item['name'] for item in operation['parameters']}
        assert parameters == (
            {'page', 'page_size', 'reading_status', 'is_favorite'}
            if resource == 'library'
            else {'page', 'page_size'}
        )
        operation = paths[f'/api/v1/me/{resource}/{{book_id}}']['put']
        assert {'200', '201', '401', '404', '422'} <= set(
            operation['responses']
        )
    assert 'requestBody' not in paths['/api/v1/me/favorites/{book_id}']['put']
    assert (
        '204' in paths['/api/v1/me/favorites/{book_id}']['delete']['responses']
    )
