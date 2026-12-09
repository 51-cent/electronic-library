import { skipToken, useQuery } from '@tanstack/react-query';
import { Card, Result, Skeleton, Typography } from 'antd';
import { Link, useParams } from 'react-router-dom';
import { ApiError } from '../../api/client';
import { RequestError } from '../../components/RequestError';
import { BookEditor } from '../../features/admin/BookEditor';
import { useAuth } from '../../features/auth/AuthProvider';
import { bookDetailsKey, getBook } from '../../features/catalog/api';
import { positiveInteger } from '../../features/catalog/searchParams';
import { PdfUpload } from '../../features/reader/PdfUpload';

export function AdminBookEditorPage({ editing = false }: { editing?: boolean }) {
    const { state, session } = useAuth();
    const { id } = useParams();
    const bookId = positiveInteger(id, 2_147_483_647);
    const book = useQuery({
        queryKey: bookDetailsKey(bookId),
        queryFn: !editing || bookId === undefined ? skipToken : ({ signal }) => getBook(bookId, signal),
    });
    const missing = editing && (bookId === undefined || (book.error instanceof ApiError && book.error.status === 404));

    if (state.status !== 'authenticated') return null;

    return (
        <section className="admin-page" aria-labelledby="book-editor-title">
            <Link to="/admin/books" className="admin-page__link">К управлению книгами</Link>
            <Typography.Title id="book-editor-title" level={1} className="admin-page__title">
                {editing ? 'Редактирование книги' : 'Новая книга'}
            </Typography.Title>
            {missing && <Result status="404" title="Книга не найдена" />}
            {editing && !missing && book.isPending && (
                <Card role="status" aria-label="Загружаем книгу" aria-busy="true"><Skeleton active /></Card>
            )}
            {editing && !missing && book.isError && (
                <RequestError
                    title="Не удалось загрузить книгу"
                    error={book.error}
                    onRetry={() => { void book.refetch(); }}
                />
            )}
            {(!editing || book.isSuccess) && (
                <BookEditor
                    key={`${state.user.id}-${bookId ?? 'new'}`}
                    book={book.data}
                    session={session}
                    userId={state.user.id}
                />
            )}
            {editing && book.isSuccess && <Card><PdfUpload key={book.data.id} book={book.data} /></Card>}
        </section>
    );
}
