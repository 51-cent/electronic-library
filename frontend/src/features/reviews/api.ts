import { request } from '../../api/client';
import type { UserProfile } from '../auth/api';
import { privateQueryKey } from '../auth/session';
import type { AuthSession } from '../auth/session';
import type { Page } from '../catalog/api';

export interface ReviewDraft {
    rating: number;
    text: string | null;
}

export interface Review extends ReviewDraft {
    id: number;
    book_id: number;
    created_at: string;
    updated_at: string;
    user: Pick<UserProfile, 'id' | 'username' | 'first_name' | 'last_name'>;
}

export type ReviewChange =
    | { type: 'create'; draft: ReviewDraft }
    | { type: 'update'; reviewId: number; draft: Partial<ReviewDraft> }
    | { type: 'delete'; reviewId: number };

export const reviewsKey = (bookId: number) => ['reviews', bookId] as const;
export const ownReviewKey = (userId: number, bookId: number) => [...privateQueryKey(userId), 'reviews', bookId] as const;

export function getReviews(bookId: number, page: number, pageSize: number, signal: AbortSignal) {
    const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
    return request<Page<Review>>(`/books/${bookId}/reviews?${params}`, { signal });
}

export async function findOwnReview(bookId: number, userId: number, signal: AbortSignal) {
    // Собственный отзыв может находиться на другой странице публичной выдачи.
    for (let page = 1; ; page += 1) {
        const result = await getReviews(bookId, page, 100, signal);
        const review = result.items.find((item) => item.user.id === userId);
        if (review) return review;
        if (!result.items.length || page * result.page_size >= result.total) return null;
    }
}

export async function saveReview(session: AuthSession, userId: number, bookId: number, change: ReviewChange): Promise<void> {
    if (change.type === 'delete') {
        await session.requestAuthenticated<void>(userId, `/reviews/${change.reviewId}`, { method: 'DELETE' });
        return;
    }

    const path = change.type === 'create' ? `/books/${bookId}/reviews` : `/reviews/${change.reviewId}`;
    await session.requestAuthenticated<Review>(userId, path, {
        method: change.type === 'create' ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(change.draft),
    });
}
