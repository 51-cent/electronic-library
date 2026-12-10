from datetime import UTC, datetime, timedelta
from math import log, sqrt

import pytest

from app.enum.book import ReadingStatus
from app.schemas.book import BookSummary
from app.services.recommendation_ranking import CatalogBook, rank_books


def book(
    book_id: int,
    document: str,
    *,
    day: int = 0,
    ratings_count: int = 0,
    average_rating: float | None = None,
) -> CatalogBook:
    return CatalogBook(
        book=BookSummary(
            id=book_id,
            title=document,
            cover_url=None,
            is_archived=False,
            has_content=False,
        ),
        document=document,
        created_at=datetime(2026, 11, 1, tzinfo=UTC) + timedelta(days=day),
        average_rating=average_rating,
        ratings_count=ratings_count,
    )


def test_tfidf_cosine_similarity_and_unrelated_fallback() -> None:
    catalog = [
        book(1, 'Python API'),
        book(2, 'Python API тесты'),
        book(3, 'Стихи поэзия'),
    ]
    items = rank_books(catalog, {1: ReadingStatus.finished}, limit=3)

    shared_idf = 1 + log(4 / 3)
    rare_idf = 1 + log(4 / 2)
    expected = sqrt(2) * shared_idf / sqrt(2 * shared_idf**2 + rare_idf**2)
    assert [(item.book.id, item.reason_type) for item in items] == [
        (2, 'similar_to_read'),
        (3, 'new'),
    ]
    assert items[0].similarity == pytest.approx(expected)
    assert items[1].similarity is None


def test_profile_averages_all_finished_vectors_and_ranks_stably() -> None:
    catalog = [
        book(1, 'python api'),
        book(2, 'стихи поэзия'),
        book(3, 'python api'),
        book(6, 'стихи поэзия'),
        book(5, 'python api стихи поэзия'),
    ]
    statuses = {1: ReadingStatus.finished, 2: ReadingStatus.finished}
    items = rank_books(catalog, statuses, limit=3)

    assert [item.book.id for item in items] == [5, 3, 6]
    assert [item.similarity for item in items] == pytest.approx(
        [1, 1 / sqrt(2), 1 / sqrt(2)]
    )
    assert [
        item.book.id
        for item in rank_books(catalog, {1: ReadingStatus.finished}, limit=1)
    ] == [3]
    assert [
        item.book.id
        for item in rank_books(catalog, {2: ReadingStatus.finished}, limit=1)
    ] == [6]


def test_fallback_sorts_by_votes_average_id_then_newness() -> None:
    catalog = [
        book(3, 'Альфа', ratings_count=4, average_rating=3),
        book(7, 'Бета', ratings_count=4, average_rating=4),
        book(4, 'Гамма', ratings_count=4, average_rating=4),
        book(8, 'Дельта', ratings_count=2, average_rating=5),
        book(6, 'Омега', day=1),
        book(2, 'Сигма', day=3),
        book(1, 'Тета', day=3),
    ]
    items = rank_books(catalog, {}, limit=7)
    assert [(item.book.id, item.reason_type) for item in items] == [
        (7, 'popular'),
        (4, 'popular'),
        (3, 'popular'),
        (8, 'popular'),
        (2, 'new'),
        (1, 'new'),
        (6, 'new'),
    ]
    assert all(item.similarity is None for item in items)


def test_blended_result_has_no_duplicates_or_started_books() -> None:
    catalog = [
        book(1, 'python rapid', ratings_count=6, average_rating=5),
        book(2, 'python rapid', ratings_count=9, average_rating=5),
        book(3, 'python async', ratings_count=3, average_rating=4),
        book(4, 'архитектура зданий', ratings_count=10, average_rating=5),
        book(5, 'путешествие', day=2),
    ]
    statuses = {
        1: ReadingStatus.finished,
        2: ReadingStatus.reading,
        3: ReadingStatus.planned,
    }
    items = rank_books(catalog, statuses, limit=3)
    assert [(item.book.id, item.reason_type) for item in items] == [
        (3, 'similar_to_read'),
        (4, 'popular'),
        (5, 'new'),
    ]
    assert [
        item.book.id for item in rank_books(catalog, statuses, limit=1)
    ] == [3]


def test_missing_token_vocabulary_and_exhausted_catalog() -> None:
    catalog = [book(1, 'Демо — книга'), book(2, '  !  ')]
    items = rank_books(catalog, {1: ReadingStatus.finished}, limit=5)
    assert [(item.book.id, item.reason_type) for item in items] == [(2, 'new')]
    assert (
        rank_books(
            catalog,
            {1: ReadingStatus.finished, 2: ReadingStatus.reading},
            limit=3,
        )
        == []
    )
    assert rank_books([], {}, limit=3) == []
