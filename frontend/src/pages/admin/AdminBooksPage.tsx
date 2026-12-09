import { useQuery } from '@tanstack/react-query';
import { Button, Card, Empty, Input, Pagination, Skeleton, Tag, Typography } from 'antd';
import { Link, Navigate, useLinkClickHandler, useSearchParams } from 'react-router-dom';
import { RequestError } from '../../components/RequestError';
import { bookListsKey, getBooks } from '../../features/catalog/api';
import { booksQuery, catalogParams, parseCatalogSearch } from '../../features/catalog/searchParams';

export function AdminBooksPage() {
    const [params, setParams] = useSearchParams();
    const createBook = useLinkClickHandler('/admin/books/new');
    const search = parseCatalogSearch(params);
    const query = booksQuery(search);
    const books = useQuery({
        queryKey: [...bookListsKey, query],
        queryFn: ({ signal }) => getBooks(query, signal),
    });
    const lastPage = books.data && Math.max(1, Math.ceil(books.data.total / books.data.page_size));

    if (lastPage && search.page > lastPage) {
        return (
            <Navigate
                replace
                to={{ pathname: '/admin/books', search: catalogParams({ ...search, page: lastPage }).toString() }}
            />
        );
    }

    return (
        <section className="admin-page" aria-labelledby="admin-books-title">
            <div className="admin-page__heading">
                <Typography.Title id="admin-books-title" level={1} className="admin-page__title">
                    Управление книгами
                </Typography.Title>
                <Button type="primary" href="/admin/books/new" onClick={createBook}>Добавить книгу</Button>
            </div>
            <Input.Search
                key={search.filters.q ?? ''}
                aria-label="Поиск книг"
                placeholder="Название, автор или категория"
                defaultValue={search.filters.q}
                maxLength={256}
                allowClear
                enterButton="Найти"
                onSearch={(value) => setParams(catalogParams({
                    ...search,
                    page: 1,
                    filters: { q: value.trim() },
                }))}
            />
            {books.isPending && (
                <Card role="status" aria-label="Загружаем книги" aria-busy="true"><Skeleton active /></Card>
            )}
            {books.isError && (
                <RequestError
                    title="Не удалось загрузить книги"
                    error={books.error}
                    onRetry={() => { void books.refetch(); }}
                />
            )}
            {books.isSuccess && books.data.items.length === 0 && (
                <Card><Empty description={search.filters.q ? 'Книги не найдены' : 'В каталоге пока нет книг'} /></Card>
            )}
            {books.isSuccess && books.data.items.length > 0 && (
                <>
                    <ul className="admin-book-list" role="list">
                        {books.data.items.map((book) => (
                            <li key={book.id}>
                                <Card classNames={{ body: 'admin-book-list__item' }} size="small">
                                    <div className="admin-book-list__summary">
                                        <Link className="admin-page__link" to={`/books/${book.id}`}>{book.title}</Link>
                                        <Typography.Text type="secondary">
                                            {book.authors.map((author) => author.full_name).join(', ')}
                                        </Typography.Text>
                                    </div>
                                    <div className="admin-book-list__actions">
                                        <Tag>{book.status === 'active' ? 'Активна' : 'Недоступна'}</Tag>
                                        {book.has_content && <Tag>PDF</Tag>}
                                        <Link
                                            className="admin-page__link"
                                            to={`/admin/books/${book.id}/edit`}
                                            aria-label={`Редактировать «${book.title}»`}
                                        >
                                            Редактировать
                                        </Link>
                                    </div>
                                </Card>
                            </li>
                        ))}
                    </ul>
                    <Pagination
                        align="center"
                        current={books.data.page}
                        pageSize={books.data.page_size}
                        total={books.data.total}
                        hideOnSinglePage
                        showSizeChanger={false}
                        responsive
                        onChange={(page) => setParams(catalogParams({ ...search, page }))}
                    />
                </>
            )}
        </section>
    );
}
