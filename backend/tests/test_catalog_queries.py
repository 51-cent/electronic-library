"""Валидация фильтров и документация HTTP-контракта без БД."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.main import app
from app.schemas.book import BookQuery
from app.schemas.common import MAX_PAGE, PageInput


def test_catalog_query_defaults_and_utc_normalization() -> None:
    query = BookQuery(
        q=' Python ',
        created_from='2026-01-01T03:00:00+03:00',
        created_to='2026-01-02T00:00:00Z',
        year_from=2020,
        year_to=2020,
    )
    assert query.q == 'Python' and query.page == 1 and query.page_size == 20
    assert query.sort_by == 'created_at' and query.sort_order == 'desc'
    assert query.created_from == datetime(2026, 1, 1, tzinfo=UTC)
    assert PageInput(page=MAX_PAGE, page_size=100).page == MAX_PAGE


@pytest.mark.parametrize(
    'data',
    [
        {'q': ''},
        {'q': '   '},
        {'q': 'x' * 257},
        {'author_id': 0},
        {'category_id': -1},
        {'year_from': 0},
        {'year_to': 10000},
        {'year_from': 2022, 'year_to': 2020},
        {'created_from': '2026-01-01T00:00:00'},
        {'created_from': '1700000000'},
        {'created_from': '2026-01-01X00:00:00Z'},
        {'created_to': 1700000000},
        {'created_from': '0001-01-01T00:00:00+14:00'},
        {'created_to': '9999-12-31T23:59:59-14:00'},
        {
            'created_from': '2026-01-02T00:00:00Z',
            'created_to': '2026-01-01T00:00:00Z',
        },
        {
            'created_from': '2026-01-01T00:00:00Z',
            'created_to': '2026-01-01T00:00:00Z',
        },
        {'sort_by': 'password'},
        {'sort_order': 'sideways'},
        {'include_archived': True},
    ],
)
def test_invalid_catalog_query(data: dict) -> None:
    with pytest.raises(ValidationError):
        BookQuery(**data)


def test_author_and_book_openapi_contract() -> None:
    paths = app.openapi()['paths']
    for resource, parameter in [
        ('authors', 'author_id'),
        ('books', 'book_id'),
    ]:
        assert {'get', 'post'} <= set(paths[f'/api/v1/{resource}'])
        assert {'get', 'patch', 'delete'} <= set(
            paths[f'/api/v1/{resource}/{{{parameter}}}']
        )
        assert 'requestBody' not in paths[f'/api/v1/{resource}']['get']
    operation = paths['/api/v1/books']['get']
    parameters = {item['name']: item for item in operation['parameters']}
    assert set(parameters) == {
        'page',
        'page_size',
        'q',
        'author_id',
        'category_id',
        'year_from',
        'year_to',
        'created_from',
        'created_to',
        'sort_by',
        'sort_order',
    }
    assert all(item['in'] == 'query' for item in parameters.values())
    assert 'исключена' in parameters['created_to']['description']
    assert parameters['page']['schema']['maximum'] == MAX_PAGE
    for endpoints in paths.values():
        for endpoint in endpoints.values():
            for parameter in endpoint.get('parameters', []):
                if parameter['in'] == 'path':
                    assert parameter['schema']['maximum'] == 2_147_483_647
