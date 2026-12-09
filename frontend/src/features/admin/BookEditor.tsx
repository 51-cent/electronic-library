import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Alert, Button, Card, Form, Input, InputNumber, Popconfirm, Select } from 'antd';
import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../../api/client';
import { RequestError } from '../../components/RequestError';
import { authErrorMessage, privateQueryKey } from '../auth/session';
import type { AuthSession } from '../auth/session';
import { authorsKey, bookDetailsKey, bookListsKey, categoriesKey, getAuthors, getCategories } from '../catalog/api';
import type { Book } from '../catalog/api';
import { libraryQueryKey } from '../library/api';
import { recommendationsQueryKey } from '../recommendations/api';
import { archiveBook, saveBook } from './bookApi';
import type { BookDraft } from './bookApi';

type BookChange = { type: 'save'; draft: Partial<BookDraft> } | { type: 'archive'; id: number };

const statusOptions = [
    { value: 'active', label: 'Активна' },
    { value: 'unavailable', label: 'Недоступна' },
];

function bookDraft(book?: Book): BookDraft {
    return {
        title: book?.title ?? '',
        description: book?.description ?? '',
        publication_year: book?.publication_year ?? null,
        status: book?.status ?? 'active',
        isbn: book?.isbn ?? null,
        cover_url: book?.cover_url ?? null,
        author_ids: book?.authors.map(({ id }) => id) ?? [],
        category_ids: book?.categories.map(({ id }) => id) ?? [],
    };
}

function validateIsbn(_rule: unknown, value: string | null) {
    if (!value?.trim()) return Promise.resolve();

    const digits = value.replace(/[- ]/g, '');
    if (/^97[89][0-9]{10}$/.test(digits)) {
        const sum = Array.from(digits).reduce((total, digit, index) => (
            total + Number(digit) * (index % 2 === 0 ? 1 : 3)
        ), 0);
        if (sum % 10 === 0) return Promise.resolve();
    }

    return Promise.reject(new Error('Введите корректный ISBN-13.'));
}

interface BookEditorProps {
    book?: Book;
    session: AuthSession;
    userId: number;
}

export function BookEditor({ book, session, userId }: BookEditorProps) {
    const [initial] = useState(() => bookDraft(book));
    const [form] = Form.useForm<BookDraft>();
    const navigate = useNavigate();
    const queryClient = useQueryClient();
    const authors = useQuery({ queryKey: authorsKey, queryFn: ({ signal }) => getAuthors(signal) });
    const categories = useQuery({ queryKey: categoriesKey, queryFn: ({ signal }) => getCategories(signal) });
    const directoriesReady = authors.isSuccess && categories.isSuccess;
    const mutation = useMutation({
        mutationKey: [...privateQueryKey(userId), 'admin-book', book?.id],
        scope: { id: `admin-book-${userId}-${book?.id ?? 'new'}` },
        mutationFn: async (change: BookChange) => {
            if (change.type === 'archive') {
                await archiveBook(session, userId, change.id);
                return change.id;
            }
            const result = await saveBook(session, userId, change.draft, book?.id);
            return result.id;
        },
        onSuccess: async (id) => {
            const viewer = session.getSnapshot();
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: bookDetailsKey(id), refetchType: 'none' }),
                queryClient.invalidateQueries({ queryKey: bookListsKey }),
                viewer.status === 'authenticated' && queryClient.invalidateQueries({
                    queryKey: recommendationsQueryKey(viewer.user.id),
                }),
                viewer.status === 'authenticated' && queryClient.invalidateQueries({
                    queryKey: libraryQueryKey(viewer.user.id),
                }),
            ]);
        },
    });

    function submit(values: BookDraft) {
        if (mutation.isPending || !directoriesReady) return;

        const draft: BookDraft = {
            ...values,
            title: values.title.trim(),
            description: values.description.trim(),
            publication_year: values.publication_year ?? null,
            isbn: values.isbn?.replace(/[- ]/g, '') || null,
            cover_url: values.cover_url?.trim() || null,
        };
        // PATCH получает только изменённые поля, чтобы сохранить параллельные правки других полей.
        const changes = book ? Object.fromEntries(
            (Object.keys(draft) as (keyof BookDraft)[]).filter((key) => (
                JSON.stringify(draft[key]) !== JSON.stringify(initial[key])
            )).map((key) => [key, draft[key]]),
        ) : draft;

        if (book && Object.keys(changes).length === 0) {
            void navigate(`/books/${book.id}`);
            return;
        }

        mutation.mutate({ type: 'save', draft: changes }, {
            onSuccess: (id) => { void navigate(`/books/${id}`, { replace: true }); },
            onError: (error) => {
                if (!(error instanceof ApiError)) return;
                const names = error.invalidFields.filter((name): name is keyof BookDraft => Object.hasOwn(initial, name));
                form.setFields(names.map((name) => ({ name, errors: ['Проверьте значение.'] })));
            },
        });
    }

    return (
        <Card>
            <Form<BookDraft>
                form={form}
                layout="vertical"
                initialValues={initial}
                disabled={mutation.isPending}
                onFinish={submit}
            >
                {mutation.isError && <Alert showIcon type="error" title={authErrorMessage(mutation.error)} />}
                <Form.Item
                    name="title"
                    label="Название"
                    rules={[{ required: true, whitespace: true, message: 'Введите название.' }]}
                >
                    <Input maxLength={256} />
                </Form.Item>
                <Form.Item
                    name="description"
                    label="Описание"
                    rules={[{ required: true, whitespace: true, message: 'Введите описание.' }]}
                >
                    <Input.TextArea maxLength={10000} autoSize={{ minRows: 4, maxRows: 12 }} />
                </Form.Item>
                <div className="admin-book-editor__fields">
                    <Form.Item name="isbn" label="ISBN-13" rules={[{ validator: validateIsbn }]}>
                        <Input maxLength={24} />
                    </Form.Item>
                    <Form.Item
                        name="publication_year"
                        label="Год издания"
                        rules={[{ type: 'integer', min: 1, max: 9999, message: 'Введите год от 1 до 9999.' }]}
                    >
                        <InputNumber min={1} max={9999} precision={0} />
                    </Form.Item>
                    <Form.Item name="status" label="Доступность" rules={[{ required: true }]}>
                        <Select options={statusOptions} />
                    </Form.Item>
                </div>
                <Form.Item
                    name="cover_url"
                    label="Адрес обложки"
                    rules={[{ pattern: /^\s*https?:\/\//i, message: 'Введите адрес, начинающийся с http:// или https://.' }]}
                >
                    <Input maxLength={2048} />
                </Form.Item>
                {authors.isError && (
                    <RequestError
                        title="Не удалось загрузить авторов"
                        error={authors.error}
                        onRetry={() => { void authors.refetch(); }}
                    />
                )}
                {categories.isError && (
                    <RequestError
                        title="Не удалось загрузить категории"
                        error={categories.error}
                        onRetry={() => { void categories.refetch(); }}
                    />
                )}
                <div className="admin-book-editor__fields admin-book-editor__fields--relations">
                    <Form.Item
                        name="author_ids"
                        label="Авторы"
                        rules={[{ type: 'array', required: true, min: 1, message: 'Выберите хотя бы одного автора.' }]}
                    >
                        <Select
                            mode="multiple"
                            loading={authors.isPending}
                            showSearch={{ optionFilterProp: 'label' }}
                            options={authors.data?.map(({ id, full_name: name, birth_year: year }) => ({
                                value: id,
                                label: year === null ? `${name} (№ ${id})` : `${name}, ${year} (№ ${id})`,
                            }))}
                        />
                    </Form.Item>
                    <Form.Item
                        name="category_ids"
                        label="Категории"
                        rules={[{ type: 'array', required: true, min: 1, message: 'Выберите хотя бы одну категорию.' }]}
                    >
                        <Select
                            mode="multiple"
                            loading={categories.isPending}
                            showSearch={{ optionFilterProp: 'label' }}
                            options={categories.data?.map(({ id, name }) => ({ value: id, label: name }))}
                        />
                    </Form.Item>
                </div>
                <div className="admin-book-editor__actions">
                    <Button type="primary" htmlType="submit" disabled={!directoriesReady} loading={mutation.isPending}>
                        {book ? 'Сохранить изменения' : 'Создать книгу'}
                    </Button>
                    {book && (
                        <Popconfirm
                            title="Архивировать книгу?"
                            description="Книга исчезнет из каталога, но сохранится в истории читателей."
                            okText="Архивировать"
                            cancelText="Отмена"
                            onConfirm={() => mutation.mutate({ type: 'archive', id: book.id }, {
                                onSuccess: () => { void navigate('/admin/books', { replace: true }); },
                            })}
                        >
                            <Button danger>Архивировать</Button>
                        </Popconfirm>
                    )}
                </div>
            </Form>
        </Card>
    );
}
