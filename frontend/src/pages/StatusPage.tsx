import { useQuery } from '@tanstack/react-query';
import { Badge, Button, Card, Descriptions, Flex, Skeleton, Typography } from 'antd';
import { getHealth } from '../api/health';
import { RequestError } from '../components/RequestError';

const availableServices = [
    { key: 'api', label: 'API', children: <Badge status="success" text="Доступен" /> },
    { key: 'database', label: 'База данных MySQL', children: <Badge status="success" text="Подключена" /> },
];

export function StatusPage() {
    const health = useQuery({
        queryKey: ['health'],
        queryFn: async ({ signal }) => {
            const result = await getHealth(signal);
            if (result?.status !== 'ok' || result?.database !== 'ok') {
                throw new Error('Сервис вернул неожиданный ответ.');
            }
            return result;
        },
        staleTime: 0,
        gcTime: 0,
    });

    function checkAgain() {
        void health.refetch();
    }

    return (
        <section className="status-page" aria-labelledby="status-title">
            <Typography.Title id="status-title" level={1} className="status-page__title">
                Состояние сервиса
            </Typography.Title>
            {health.isPending && (
                <Card role="status" aria-label="Проверяем подключение" aria-busy="true">
                    <Skeleton active />
                </Card>
            )}
            {health.isError && (
                <RequestError title="Проверка не удалась" error={health.error} onRetry={checkAgain} />
            )}
            {health.isSuccess && (
                <Card>
                    <Flex vertical align="start" gap="middle">
                        <Descriptions column={1} items={availableServices} />
                        <Button loading={health.isFetching} onClick={checkAgain}>Обновить проверку</Button>
                    </Flex>
                </Card>
            )}
        </section>
    );
}
