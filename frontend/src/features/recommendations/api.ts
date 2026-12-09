import { privateQueryKey } from '../auth/session';
import type { AuthSession } from '../auth/session';
import type { BookSummary } from '../catalog/api';

type RecommendationReason = 'similar_to_read' | 'popular' | 'new';

export interface Recommendation {
    book: BookSummary;
    reason_type: RecommendationReason;
    similarity: number | null;
    average_rating: number | null;
    ratings_count: number;
}

export const recommendationsQueryKey = (userId: number) => [...privateQueryKey(userId), 'recommendations'] as const;

export function getRecommendations(session: AuthSession, userId: number, signal: AbortSignal) {
    return session.requestAuthenticated<Recommendation[]>(userId, '/me/recommendations', { signal });
}
