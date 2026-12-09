import { skipToken, useQuery } from '@tanstack/react-query'
import { Descriptions, Result, Skeleton, Tag, Typography } from 'antd'
import { Link, useLocation, useParams } from 'react-router-dom'
import { ApiError } from '../../api/client'
import { RequestError } from '../../components/RequestError'
import { useAuth } from '../../features/auth/AuthProvider';
import { BookCover } from '../../features/catalog/BookCover'
import { BookRating } from '../../features/catalog/BookRating'
import { bookDetailsKey, getBook } from '../../features/catalog/api';
import type { Book } from '../../features/catalog/api'
import { filterParams, positiveInteger } from '../../features/catalog/searchParams'
import { LibraryBookActions } from '../../features/library/LibraryBookActions'
import { PdfUpload } from '../../features/reader/PdfUpload';
import { BookReviews } from '../../features/reviews/BookReviews';

const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeZone: 'UTC' })

function BookDetails({ book }: { book: Book }) {
    const { state } = useLocation();
    const { state: auth } = useAuth();

    return (
        <article className="book-detail">
            <div className="book-detail__visual">
                <BookCover book={book} />
            </div>
            <div className="book-detail__body">
                <div className="book-detail__heading">
                    <Typography.Title level={1} className="book-detail__title">{book.title}</Typography.Title>
                    <div className="book-detail__authors" aria-label="Авторы">
                        {book.authors.map((author) => (
                            <Link
                                key={author.id}
                                to={{ pathname: '/books', search: filterParams({ author_id: author.id }).toString() }}
                            >
                                {author.full_name}
                            </Link>
                        ))}
                    </div>
                    <div className="book-detail__categories" aria-label="Категории">
                        {book.categories.map((category) => (
                            <Link
                                key={category.id}
                                to={{ pathname: '/books', search: filterParams({ category_id: category.id }).toString() }}
                            >
                                <Tag>{category.name}</Tag>
                            </Link>
                        ))}
                    </div>
                    <BookRating book={book} />
                </div>
                {book.has_content && (
                    <Link className="book-detail__reader-link" to={`/reader/${book.id}`} state={state}>
                        Читать PDF
                    </Link>
                )}
                <LibraryBookActions book={book} />
                {auth.status === 'authenticated' && auth.user.role === 'admin' && (
                    <Link to={`/admin/books/${book.id}/edit`} className="admin-page__link">Редактировать книгу</Link>
                )}
                <section aria-labelledby="book-description-heading">
                    <Typography.Title level={2} id="book-description-heading" className="book-detail__subtitle">
                        О книге
                    </Typography.Title>
                    <Typography.Paragraph className="book-detail__description">
                        {book.description}
                    </Typography.Paragraph>
                </section>
                <Descriptions
                    className="book-detail__metadata"
                    column={{ xs: 1, sm: 2, lg: 4 }}
                    colon={false}
                    layout="vertical"
                    items={[
                        { key: 'year', label: 'Год издания', children: book.publication_year ?? 'Не указан' },
                        { key: 'isbn', label: 'ISBN', children: book.isbn ?? 'Не указан' },
                        { key: 'date', label: 'Добавлена', children: dateFormat.format(new Date(book.created_at)) },
                        { key: 'content', label: 'Текст', children: book.has_content ? 'PDF в библиотеке' : 'Недоступен' },
                    ]}
                />
                <PdfUpload key={book.id} book={book} />
                <BookReviews bookId={book.id} />
            </div>
        </article>
    )
}

export function BookPage() {
    const { id } = useParams()
    const bookId = positiveInteger(id, 2_147_483_647)
    const { state } = useLocation()
    const catalogSearch = typeof state?.catalogSearch === 'string' ? state.catalogSearch : ''
    const librarySearch = typeof state?.librarySearch === 'string' ? state.librarySearch : undefined
    const book = useQuery({
        queryKey: bookDetailsKey(bookId),
        queryFn: bookId === undefined ? skipToken : ({ signal }) => getBook(bookId, signal),
    })
    const isMissing = bookId === undefined || (book.error instanceof ApiError && book.error.status === 404)
    const previousList = librarySearch === undefined
        ? { to: { pathname: '/books', search: catalogSearch }, label: 'К каталогу' }
        : { to: { pathname: '/library', search: librarySearch }, label: 'К моим книгам' };
    const backLink = state?.fromRecommendations === true
        ? { to: '/recommendations', label: 'К рекомендациям' }
        : previousList;

    return (
        <div className="book-page">
            <Link className="book-page__back" to={backLink.to}>
                <span aria-hidden="true">←</span>
                {backLink.label}
            </Link>
            {isMissing && (
                <Result
                    status="404"
                    title={<Typography.Title level={1}>Книга не найдена</Typography.Title>}
                    subTitle="Проверьте адрес или выберите другую книгу в каталоге."
                />
            )}
            {!isMissing && book.isPending && (
                <div role="status" aria-label="Загружаем книгу" aria-busy="true">
                    <Skeleton active paragraph={{ rows: 5 }} />
                </div>
            )}
            {!isMissing && book.isError && (
                <RequestError
                    title="Не удалось загрузить книгу"
                    error={book.error}
                    onRetry={() => { void book.refetch() }}
                />
            )}
            {book.isSuccess && <BookDetails book={book.data} />}
        </div>
    )
}
