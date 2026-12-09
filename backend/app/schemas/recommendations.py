from typing import Literal

from pydantic import Field

from app.schemas.book import BookSummary
from app.schemas.common import InputSchema, ReadSchema

RecommendationReason = Literal['similar_to_read', 'popular', 'new']


class RecommendationQuery(InputSchema):
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description='Максимальное количество книг в выдаче.',
    )


class RecommendationRead(ReadSchema):
    book: BookSummary
    reason_type: RecommendationReason
    similarity: float | None = Field(
        default=None, gt=0, le=1, description='Косинусное сходство с профилем.'
    )
    average_rating: float | None = Field(ge=1, le=5)
    ratings_count: int = Field(ge=0)
