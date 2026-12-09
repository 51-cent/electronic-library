from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import CurrentUser, DatabaseSession
from app.schemas.common import ErrorResponse
from app.schemas.recommendations import RecommendationQuery, RecommendationRead
from app.services.recommendations import RecommendationService

router = APIRouter(prefix='/me', tags=['Рекомендации'])


async def get_recommendation_service(
    db: DatabaseSession,
) -> RecommendationService:
    return RecommendationService(db)


RecommendationServiceDep = Annotated[
    RecommendationService, Depends(get_recommendation_service)
]


@router.get(
    '/recommendations',
    response_model=list[RecommendationRead],
    summary='Подобрать книги на основе прочитанного',
    responses={401: {'model': ErrorResponse}},
)
async def get_recommendations(
    principal: CurrentUser,
    service: RecommendationServiceDep,
    query: Annotated[RecommendationQuery, Query()],
    response: Response,
) -> list[RecommendationRead]:
    response.headers['Cache-Control'] = 'private, no-store'
    return await service.recommend(principal.user.id, query.limit)
