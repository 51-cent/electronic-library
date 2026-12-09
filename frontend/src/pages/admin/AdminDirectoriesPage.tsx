import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Alert, Button, Card, Empty, Input, Modal, Pagination, Skeleton, Typography } from 'antd';
import { useState } from 'react';
import { RequestError } from '../../components/RequestError';
import { DirectoryEditor, directoryRecordName } from '../../features/admin/DirectoryEditor';
import type { DirectoryKind, DirectoryRecord, DirectoryValues } from '../../features/admin/DirectoryEditor';
import { useAuth } from '../../features/auth/AuthProvider';
import { authErrorMessage, privateQueryKey } from '../../features/auth/session';
import type { AuthSession } from '../../features/auth/session';
import { authorsKey, categoriesKey, getAuthors, getCategories } from '../../features/catalog/api';
import { recommendationsQueryKey } from '../../features/recommendations/api';

const directories = {
    authors: {
        title: 'Авторы',
        addLabel: 'Добавить автора',
        searchLabel: 'Имя автора',
        queryKey: authorsKey,
        fetch: getAuthors,
    },
    categories: {
        title: 'Категории',
        addLabel: 'Добавить категорию',
        searchLabel: 'Название категории',
        queryKey: categoriesKey,
        fetch: getCategories,
    },
};

const pageSize = 10;

type Dialog = { mode: 'edit'; record: DirectoryRecord | null } | { mode: 'delete'; record: DirectoryRecord };

type DirectoryChange =
    | { mode: 'edit'; record: DirectoryRecord | null; values: DirectoryValues }
    | { mode: 'delete'; recordId: number };

function directoryPayload(kind: DirectoryKind, values: DirectoryValues, record: DirectoryRecord | null) {
    const name = values.name.trim();
    if (kind === 'categories') return { name: record && directoryRecordName(record) === name ? undefined : name };

    const author = record && 'full_name' in record ? record : null;
    const birthYear = values.birth_year ?? null;
    const biography = values.biography?.trim() || null;
    return {
        full_name: author?.full_name === name ? undefined : name,
        birth_year: author?.birth_year === birthYear ? undefined : birthYear,
        biography: author?.biography === biography ? undefined : biography,
    };
}

function DirectoryPanel({ session, userId, kind }: { session: AuthSession; userId: number; kind: DirectoryKind }) {
    const queryClient = useQueryClient();
    const [search, setSearch] = useState('');
    const [page, setPage] = useState(1);
    const [dialog, setDialog] = useState<Dialog | null>(null);
    const directory = directories[kind];
    const records = useQuery({
        queryKey: directory.queryKey,
        queryFn: ({ signal }): Promise<DirectoryRecord[]> => directory.fetch(signal),
    });

    const change = useMutation({
        mutationKey: [...privateQueryKey(userId), 'directory', kind],
        scope: { id: `directory-${kind}` },
        mutationFn: (command: DirectoryChange): Promise<DirectoryRecord | void> => {
            if (command.mode === 'delete') {
                return session.requestAuthenticated<void>(userId, `/${kind}/${command.recordId}`, { method: 'DELETE' });
            }

            const { record, values } = command;
            const path = record ? `/${kind}/${record.id}` : `/${kind}`;
            return session.requestAuthenticated<DirectoryRecord>(userId, path, {
                method: record ? 'PATCH' : 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(directoryPayload(kind, values, record)),
            });
        },
        onSuccess: () => setDialog(null),
        onSettled: async () => {
            const account = session.getSnapshot();
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: directory.queryKey }),
                queryClient.invalidateQueries({ queryKey: ['books'] }),
                account.status === 'authenticated' && queryClient.invalidateQueries({
                    queryKey: recommendationsQueryKey(account.user.id),
                }),
            ]);
        },
    });
    const searchTerm = search.trim().toLocaleLowerCase('ru');
    const filtered = records.data?.filter(
        (record) => directoryRecordName(record).toLocaleLowerCase('ru').includes(searchTerm),
    ) ?? [];
    const currentPage = Math.min(page, Math.max(1, Math.ceil(filtered.length / pageSize)));
    const visible = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

    function openDialog(next: Dialog) {
        change.reset();
        setDialog(next);
    }

    return (
        <div className="directory-panel">
            <div className="directory-panel__toolbar">
                <Input
                    className="directory-panel__search"
                    value={search}
                    allowClear
                    aria-label={directory.searchLabel}
                    placeholder={directory.searchLabel}
                    onChange={(event) => {
                        setSearch(event.target.value);
                        setPage(1);
                    }}
                />
                <Button
                    type="primary"
                    disabled={change.isPending}
                    onClick={() => openDialog({ mode: 'edit', record: null })}
                >
                    {directory.addLabel}
                </Button>
            </div>

            {change.isSuccess && (
                <Alert
                    type="success"
                    showIcon
                    title={change.variables.mode === 'delete' ? 'Запись удалена.' : 'Изменения сохранены.'}
                />
            )}
            {records.isPending && (
                <Card role="status" aria-label="Загружаем справочник" aria-busy="true"><Skeleton active /></Card>
            )}
            {records.isError && (
                <RequestError
                    title="Не удалось загрузить справочник"
                    error={records.error}
                    onRetry={() => { void records.refetch(); }}
                />
            )}
            {records.isSuccess && visible.length === 0 && (
                <Card><Empty description={searchTerm ? 'По запросу ничего не найдено' : 'Справочник пока пуст'} /></Card>
            )}
            {visible.length > 0 && (
                <Card classNames={{ body: 'directory-panel__body' }}>
                    <ul className="directory-panel__list" role="list">
                        {visible.map((record) => (
                            <li key={record.id} className="directory-panel__row">
                                <div className="directory-panel__record">
                                    <Typography.Text strong>{directoryRecordName(record)}</Typography.Text>
                                    {'birth_year' in record && record.birth_year !== null && (
                                        <Typography.Text type="secondary">Год рождения {record.birth_year}</Typography.Text>
                                    )}
                                    {'biography' in record && record.biography && (
                                        <Typography.Paragraph
                                            className="directory-panel__biography"
                                            type="secondary"
                                            ellipsis={{ rows: 2 }}
                                        >
                                            {record.biography}
                                        </Typography.Paragraph>
                                    )}
                                </div>
                                <div className="directory-panel__actions">
                                    <Button
                                        disabled={change.isPending}
                                        onClick={() => openDialog({ mode: 'edit', record })}
                                    >
                                        Изменить
                                    </Button>
                                    <Button
                                        danger
                                        disabled={change.isPending}
                                        onClick={() => openDialog({ mode: 'delete', record })}
                                    >
                                        Удалить
                                    </Button>
                                </div>
                            </li>
                        ))}
                    </ul>
                    <Pagination
                        align="center"
                        current={currentPage}
                        pageSize={pageSize}
                        total={filtered.length}
                        hideOnSinglePage
                        showSizeChanger={false}
                        responsive
                        onChange={setPage}
                    />
                </Card>
            )}

            {dialog?.mode === 'edit' && (
                <DirectoryEditor
                    kind={kind}
                    record={dialog.record}
                    pending={change.isPending}
                    error={change.error}
                    onSubmit={(values) => change.mutate({ mode: 'edit', record: dialog.record, values })}
                    onClose={() => setDialog(null)}
                />
            )}
            {dialog?.mode === 'delete' && (
                <Modal
                    open
                    title={`Удалить «${directoryRecordName(dialog.record)}»?`}
                    okText="Удалить"
                    cancelText="Отмена"
                    confirmLoading={change.isPending}
                    okButtonProps={{ danger: true }}
                    cancelButtonProps={{ disabled: change.isPending }}
                    closable={!change.isPending}
                    keyboard={!change.isPending}
                    mask={{ closable: !change.isPending }}
                    onOk={() => change.mutate({ mode: 'delete', recordId: dialog.record.id })}
                    onCancel={() => setDialog(null)}
                >
                    {change.error
                        ? <Alert type="error" showIcon title={authErrorMessage(change.error)} />
                        : <Typography.Text>Удалить можно только запись, которая не связана с книгами.</Typography.Text>}
                </Modal>
            )}
        </div>
    );
}

export function AdminDirectoriesPage({ directory }: { directory: DirectoryKind }) {
    const { state, session } = useAuth();
    if (state.status !== 'authenticated' || state.user.role !== 'admin') return null;

    return (
        <section className="admin-directories" aria-labelledby="admin-directories-title">
            <Typography.Title level={1} id="admin-directories-title" className="admin-directories__title">
                {directories[directory].title}
            </Typography.Title>
            <DirectoryPanel
                key={`${directory}-${state.user.id}`}
                kind={directory}
                session={session}
                userId={state.user.id}
            />
        </section>
    );
}
