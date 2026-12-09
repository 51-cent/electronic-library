import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Alert, Button, Empty, Modal, Pagination, Skeleton, Typography } from 'antd';
import { useState } from 'react';
import { Link, Navigate, useLocation, useSearchParams } from 'react-router-dom';
import { ApiError } from '../../api/client';
import { RequestError } from '../../components/RequestError';
import { useAuth } from '../auth/AuthProvider';
import type { UserProfile } from '../auth/api';
import { authErrorMessage } from '../auth/session';
import type { AuthSession } from '../auth/session';
import { bookDetailsKey, bookListsKey } from '../catalog/api';
import { positiveInteger } from '../catalog/searchParams';
import { recommendationsQueryKey } from '../recommendations/api';
import { ReviewEditor } from './ReviewEditor';
import { ReviewItem } from './ReviewItem';
import { findOwnReview, getReviews, ownReviewKey, reviewsKey, saveReview } from './api';
import type { Review, ReviewChange, ReviewDraft } from './api';

const pageSize = 5;

type ReviewDialog = { kind: 'editor'; review: Review | null } | { kind: 'delete'; review: Review };

interface ReviewsSectionProps {
    bookId: number;
    session: AuthSession;
    user?: UserProfile;
    showSignIn: boolean;
}

function reviewPageParams(params: URLSearchParams, page: number) {
    const next = new URLSearchParams(params);
    if (page > 1) next.set('reviews_page', String(page));
    else next.delete('reviews_page');
    return next;
}

function ReviewsSection({ bookId, session, user, showSignIn }: ReviewsSectionProps) {
    const queryClient = useQueryClient();
    const location = useLocation();
    const [params, setParams] = useSearchParams();
    const page = positiveInteger(params.get('reviews_page')) ?? 1;
    const [dialog, setDialog] = useState<ReviewDialog | null>(null);

    const listKey = reviewsKey(bookId);
    const personalKey = user ? ownReviewKey(user.id, bookId) : undefined;
    const reviews = useQuery({
        queryKey: [...listKey, page],
        queryFn: ({ signal }) => getReviews(bookId, page, pageSize, signal),
    });
    const lastPage = Math.max(1, Math.ceil((reviews.data?.total ?? 0) / pageSize));
    const listedOwnReview = reviews.data?.items.find((review) => review.user.id === user?.id);
    const lookupOwnReview = reviews.isSuccess && page <= lastPage
        && !listedOwnReview && reviews.data.total > reviews.data.items.length;
    const ownReview = useQuery({
        queryKey: personalKey ?? [...listKey, 'guest'],
        queryFn: user && lookupOwnReview ? ({ signal }) => findOwnReview(bookId, user.id, signal) : skipToken,
    });
    const offPageReview = lookupOwnReview ? ownReview.data : null;

    const change = useMutation({
        mutationKey: personalKey && [...personalKey, 'write'],
        scope: { id: `reviews-${bookId}` },
        mutationFn: (command: ReviewChange) => {
            if (!user) throw new ApiError(401, 'authentication_required', 'Войдите в аккаунт.');
            return saveReview(session, user.id, bookId, command);
        },
        onSettled: async () => {
            const keys = [listKey, bookDetailsKey(bookId), bookListsKey];
            const state = session.getSnapshot();
            await Promise.all([
                ...keys.map((queryKey) => queryClient.invalidateQueries({ queryKey })),
                personalKey && queryClient.invalidateQueries({ queryKey: personalKey }),
                state.status === 'authenticated' && queryClient.invalidateQueries({
                    queryKey: recommendationsQueryKey(state.user.id),
                }),
            ]);
        },
    });

    if (reviews.isSuccess && page > lastPage) {
        return (
            <Navigate
                to={{ pathname: location.pathname, search: reviewPageParams(params, lastPage).toString(), hash: location.hash }}
                state={location.state}
                replace
            />
        );
    }

    function setPage(next: number) {
        setParams(reviewPageParams(params, next), { preventScrollReset: true, state: location.state });
    }

    function openDialog(next: ReviewDialog) {
        change.reset();
        setDialog(next);
    }

    function closeDialog() {
        if (!change.isPending) setDialog(null);
    }

    function submit(command: ReviewChange) {
        if (change.isPending) return;
        change.mutate(command, {
            onSuccess: () => {
                setDialog(null);
                if (command.type === 'create' && page > 1) setPage(1);
            },
        });
    }

    function submitDraft(review: Review | null, draft: ReviewDraft) {
        if (!review) {
            submit({ type: 'create', draft });
            return;
        }

        const changes: Partial<ReviewDraft> = {};
        if (draft.rating !== review.rating) changes.rating = draft.rating;
        if (draft.text !== (review.text || null)) changes.text = draft.text;

        if (Object.keys(changes).length === 0) {
            closeDialog();
            return;
        }
        submit({ type: 'update', reviewId: review.id, draft: changes });
    }

    return (
        <section className="book-reviews" aria-labelledby="book-reviews-title">
            <div className="book-reviews__header">
                <Typography.Title level={2} id="book-reviews-title" className="book-reviews__title">
                    Отзывы
                </Typography.Title>
                {showSignIn && (
                    <Link
                        className="book-reviews__login"
                        to="/login"
                        state={{ returnTo: `${location.pathname}${location.search}${location.hash}` }}
                    >
                        Войдите, чтобы оставить отзыв
                    </Link>
                )}
                {user && reviews.isSuccess && !listedOwnReview && (
                    <>
                        {offPageReview && (
                            <div className="book-reviews__actions">
                                <Button disabled={change.isPending} onClick={() => openDialog({ kind: 'editor', review: offPageReview })}>
                                    Изменить мой отзыв
                                </Button>
                                <Button danger disabled={change.isPending} onClick={() => openDialog({ kind: 'delete', review: offPageReview })}>
                                    Удалить мой отзыв
                                </Button>
                            </div>
                        )}
                        {offPageReview === null && (
                            <Button
                                type="primary"
                                disabled={change.isPending}
                                onClick={() => openDialog({ kind: 'editor', review: null })}
                            >
                                Оставить отзыв
                            </Button>
                        )}
                    </>
                )}
            </div>
            {user && lookupOwnReview && ownReview.isError && (
                <RequestError
                    title="Не удалось проверить ваш отзыв"
                    error={ownReview.error}
                    onRetry={() => { void ownReview.refetch(); }}
                />
            )}
            {reviews.isPending && (
                <div role="status" aria-label="Загружаем отзывы" aria-busy="true"><Skeleton active /></div>
            )}
            {reviews.isError && (
                <RequestError title="Не удалось загрузить отзывы" error={reviews.error} onRetry={() => { void reviews.refetch(); }} />
            )}
            {reviews.isSuccess && reviews.data.total === 0 && <Empty description="У книги пока нет отзывов" />}
            {reviews.isSuccess && reviews.data.items.length > 0 && (
                <>
                    <div className="book-reviews__list">
                        {reviews.data.items.map((review) => {
                            const canEdit = review.user.id === user?.id;
                            const canDelete = canEdit || user?.role === 'admin';
                            return (
                                <ReviewItem
                                    key={review.id}
                                    review={review}
                                    pending={change.isPending}
                                    onEdit={canEdit ? () => openDialog({ kind: 'editor', review }) : undefined}
                                    onDelete={canDelete ? () => openDialog({ kind: 'delete', review }) : undefined}
                                />
                            );
                        })}
                    </div>
                    <Pagination
                        align="center"
                        current={reviews.data.page}
                        pageSize={reviews.data.page_size}
                        total={reviews.data.total}
                        hideOnSinglePage
                        showSizeChanger={false}
                        responsive
                        onChange={setPage}
                    />
                </>
            )}
            {dialog?.kind === 'editor' && (
                <ReviewEditor
                    review={dialog.review}
                    pending={change.isPending}
                    error={change.error}
                    onClose={closeDialog}
                    onSubmit={(draft) => submitDraft(dialog.review, draft)}
                />
            )}
            {dialog?.kind === 'delete' && (
                <Modal
                    open
                    title="Удалить отзыв?"
                    okText="Удалить"
                    cancelText="Отмена"
                    okButtonProps={{ danger: true }}
                    cancelButtonProps={{ disabled: change.isPending }}
                    confirmLoading={change.isPending}
                    closable={!change.isPending}
                    keyboard={!change.isPending}
                    onCancel={closeDialog}
                    onOk={() => submit({ type: 'delete', reviewId: dialog.review.id })}
                >
                    <Typography.Paragraph>Оценка будет исключена из рейтинга книги.</Typography.Paragraph>
                    {change.error && <Alert type="error" showIcon title={authErrorMessage(change.error)} />}
                </Modal>
            )}
        </section>
    );
}

export function BookReviews({ bookId }: { bookId: number }) {
    const { state, session } = useAuth();
    const user = state.status === 'authenticated' ? state.user : undefined;
    return (
        <ReviewsSection
            key={`${bookId}-${user?.id ?? state.status}`}
            bookId={bookId}
            session={session}
            user={user}
            showSignIn={state.status === 'anonymous'}
        />
    );
}
