from dataclasses import dataclass
from datetime import datetime

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.enum.book import ReadingStatus
from app.schemas.book import BookSummary
from app.schemas.recommendations import (
    RecommendationRead,
    RecommendationReason,
)

STOP_WORDS = [
    'для',
    'его',
    'или',
    'как',
    'над',
    'она',
    'они',
    'при',
    'про',
    'что',
    'это',
    'эта',
    'эти',
    'демо',
    'демонстрационная',
    'демонстрационный',
    'книга',
    'книги',
]


@dataclass(frozen=True)
class CatalogBook:
    book: BookSummary
    document: str
    created_at: datetime
    average_rating: float | None
    ratings_count: int


def rank_books(
    catalog: list[CatalogBook], statuses: dict[int, ReadingStatus], limit: int
) -> list[RecommendationRead]:
    finished_rows = []
    candidate_rows = []

    for row, entry in enumerate(catalog):
        status = statuses.get(entry.book.id)

        if status == ReadingStatus.finished:
            finished_rows.append(row)
        elif status != ReadingStatus.reading:
            candidate_rows.append(row)

    scores = _similarities(catalog, finished_rows, candidate_rows)
    matching_rows = sorted(
        scores, key=lambda row: (-scores[row], catalog[row].book.id)
    )
    selected = matching_rows[:limit]

    result = [
        _item(catalog[row], 'similar_to_read', scores[row]) for row in selected
    ]

    remaining = limit - len(result)
    if remaining == 0:
        return result

    fallback = [catalog[row] for row in candidate_rows if row not in scores]
    popular = sorted(
        (entry for entry in fallback if entry.ratings_count > 0),
        key=lambda entry: (
            entry.ratings_count,
            entry.average_rating or 0,
            entry.book.id,
        ),
        reverse=True,
    )
    result.extend(_item(entry, 'popular') for entry in popular[:remaining])

    remaining = limit - len(result)
    if remaining > 0:
        new = sorted(
            (entry for entry in fallback if entry.ratings_count == 0),
            key=lambda entry: (entry.created_at, entry.book.id),
            reverse=True,
        )
        result.extend(_item(entry, 'new') for entry in new[:remaining])

    return result


def _similarities(
    catalog: list[CatalogBook],
    finished_rows: list[int],
    candidate_rows: list[int],
) -> dict[int, float]:
    if not finished_rows or not candidate_rows:
        return {}

    vectorizer = TfidfVectorizer(stop_words=STOP_WORDS)
    analyze = vectorizer.build_analyzer()
    if not any(analyze(catalog[row].document) for row in finished_rows):
        return {}

    vectors = vectorizer.fit_transform([entry.document for entry in catalog])
    profile = vectors[finished_rows].mean(axis=0).tolist()
    scores = cosine_similarity(profile, vectors[candidate_rows])[0]

    return {
        row: min(1.0, float(score))
        for row, score in zip(candidate_rows, scores, strict=True)
        if score > 0
    }


def _item(
    entry: CatalogBook,
    reason: RecommendationReason,
    similarity: float | None = None,
) -> RecommendationRead:
    return RecommendationRead(
        book=entry.book,
        reason_type=reason,
        similarity=similarity,
        average_rating=entry.average_rating,
        ratings_count=entry.ratings_count,
    )
