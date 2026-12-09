import { skipToken, useQuery } from '@tanstack/react-query';
import { Alert, Button, Result, Spin, Typography } from 'antd';
import { useEffect, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { ApiError } from '../../api/client';
import { RequestError } from '../../components/RequestError';
import { useAuth } from '../../features/auth/AuthProvider';
import type { AuthSession } from '../../features/auth/session';
import { bookDetailsKey, getBook } from '../../features/catalog/api';
import type { Book } from '../../features/catalog/api';
import { positiveInteger } from '../../features/catalog/searchParams';
import { getPdf } from '../../features/reader/api';

type PdfState =
    | { status: 'loading' }
    | { status: 'error'; error: Error }
    | { status: 'ready'; url: string };

interface PdfPreviewProps {
    book: Book;
    session: AuthSession;
    userId: number;
}

function ReaderLoading({ label }: { label: string }) {
    return (
        <div className="reader-page__loading" role="status" aria-busy="true">
            <Spin />
            <Typography.Text>{label}</Typography.Text>
        </div>
    );
}

function PdfUnavailable({ onRetry }: { onRetry: () => void }) {
    return (
        <Alert
            type="info"
            showIcon
            title="Текст книги недоступен"
            action={<Button onClick={onRetry}>Проверить ещё раз</Button>}
        />
    );
}

function PdfPreview({ book, session, userId }: PdfPreviewProps) {
    const [pdf, setPdf] = useState<PdfState>({ status: 'loading' });
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        const controller = new AbortController();
        let url: string | undefined;

        async function load() {
            try {
                const blob = await getPdf(session, userId, book.id, controller.signal);
                if (controller.signal.aborted) return;

                url = URL.createObjectURL(blob);
                setPdf({ status: 'ready', url });
            } catch (error) {
                if (!controller.signal.aborted) {
                    setPdf({
                        status: 'error',
                        error: error instanceof Error ? error : new Error('Не удалось загрузить PDF.'),
                    });
                }
            }
        }

        void load();
        return () => {
            controller.abort();
            if (url) URL.revokeObjectURL(url);
        };
    }, [attempt, book.id, session, userId]);

    function retry() {
        setPdf({ status: 'loading' });
        setAttempt((previous) => previous + 1);
    }

    if (pdf.status === 'loading') return <ReaderLoading label="Загружаем PDF…" />;

    if (pdf.status === 'error') {
        if (pdf.error instanceof ApiError && pdf.error.status === 404) {
            return <PdfUnavailable onRetry={retry} />;
        }
        return <RequestError title="Не удалось загрузить PDF" error={pdf.error} onRetry={retry} />;
    }

    return (
        <>
            <div className="reader-page__actions">
                <Button href={pdf.url} target="_blank" rel="noopener noreferrer">Открыть в новой вкладке</Button>
                <Button href={pdf.url} download={`book-${book.id}.pdf`}>Скачать PDF</Button>
            </div>
            {navigator.pdfViewerEnabled !== false ? (
                <iframe className="reader-page__preview" src={pdf.url} title={`Чтение книги «${book.title}»`} />
            ) : (
                <Alert type="info" showIcon title="Откройте PDF в новой вкладке или скачайте для чтения." />
            )}
        </>
    );
}

export function ReaderPage() {
    const { id } = useParams();
    const { state: navigationState } = useLocation();
    const { state, session } = useAuth();
    const bookId = positiveInteger(id, 2_147_483_647);
    const book = useQuery({
        queryKey: bookDetailsKey(bookId),
        queryFn: bookId === undefined ? skipToken : ({ signal }) => getBook(bookId, signal),
    });
    const isMissing = bookId === undefined || (book.error instanceof ApiError && book.error.status === 404);
    const backLink = isMissing ? '/books' : `/books/${bookId}`;

    if (state.status !== 'authenticated') return null;

    return (
        <section className="reader-page" aria-labelledby="reader-title">
            <Link className="reader-page__back" to={backLink} state={navigationState}>
                <span aria-hidden="true">←</span>
                {isMissing ? 'К каталогу' : 'К карточке книги'}
            </Link>
            <Typography.Title level={1} id="reader-title" className="reader-page__title">
                {book.data?.title ?? 'Чтение книги'}
            </Typography.Title>
            {isMissing && <Result status="404" title="Книга не найдена" />}
            {!isMissing && book.isPending && <ReaderLoading label="Загружаем данные книги…" />}
            {!isMissing && book.isError && (
                <RequestError title="Не удалось загрузить книгу" error={book.error} onRetry={() => { void book.refetch(); }} />
            )}
            {book.isSuccess && !book.data.has_content && (
                <PdfUnavailable onRetry={() => { void book.refetch(); }} />
            )}
            {book.isSuccess && book.data.has_content && (
                <PdfPreview key={`${book.data.id}-${state.user.id}`} book={book.data} session={session} userId={state.user.id} />
            )}
        </section>
    );
}
