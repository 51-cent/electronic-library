import { useQuery } from '@tanstack/react-query';
import { Card, Empty, Skeleton, Typography } from 'antd';
import { Link } from 'react-router-dom';
import { RequestError } from '../../components/RequestError';
import { useAuth } from '../../features/auth/AuthProvider';
import type { AuthSession } from '../../features/auth/session';
import { RecommendationCard } from '../../features/recommendations/RecommendationCard';
import { getRecommendations, recommendationsQueryKey } from '../../features/recommendations/api';

function Recommendations({ session, userId }: { session: AuthSession; userId: number }) {
    const recommendations = useQuery({
        queryKey: recommendationsQueryKey(userId),
        queryFn: ({ signal }) => getRecommendations(session, userId, signal),
    });

    return (
        <section className="recommendations-page" aria-labelledby="recommendations-title">
            <header className="recommendations-page__heading">
                <Typography.Title id="recommendations-title" level={1} className="recommendations-page__title">
                    Рекомендации
                </Typography.Title>
                <Typography.Text type="secondary">
                    Отмечайте книги как прочитанные, чтобы подборка учитывала вашу историю.
                </Typography.Text>
            </header>

            {recommendations.isPending && (
                <Card role="status" aria-label="Загружаем рекомендации" aria-busy="true">
                    <Skeleton active />
                </Card>
            )}
            {recommendations.isError && (
                <RequestError
                    title="Не удалось загрузить рекомендации"
                    error={recommendations.error}
                    onRetry={() => { void recommendations.refetch(); }}
                />
            )}
            {recommendations.isSuccess && recommendations.data.length === 0 && (
                <Card>
                    <Empty description="Пока нет подходящих книг">
                        <Link className="recommendations-page__catalog-link" to="/books">Перейти в каталог</Link>
                    </Empty>
                </Card>
            )}
            {recommendations.isSuccess && recommendations.data.length > 0 && (
                <ol className="catalog-grid recommendations-page__list" role="list">
                    {recommendations.data.map((item) => (
                        <li key={item.book.id}><RecommendationCard item={item} /></li>
                    ))}
                </ol>
            )}
        </section>
    );
}

export function RecommendationsPage() {
    const { state, session } = useAuth();
    if (state.status !== 'authenticated') return null;

    return <Recommendations key={state.user.id} session={session} userId={state.user.id} />;
}
