import { useQuery } from '@tanstack/react-query'
import { Button, Card, Empty, Pagination, Select, Skeleton, Typography } from 'antd'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { RequestError } from '../../components/RequestError'
import { useAuth } from '../../features/auth/AuthProvider'
import type { AuthSession } from '../../features/auth/session'
import { LibraryEntryCard } from '../../features/library/LibraryEntryCard'
import { getLibrary, libraryQueryKey } from '../../features/library/api'
import { libraryParams, parseLibraryFilters, readingStatusOptions } from '../../features/library/model'
import type { LibraryFilters, ReadingStatus } from '../../features/library/model'

const statusOptions = [{ value: 'all', label: 'Все статусы' }, ...readingStatusOptions]
const favoriteOptions = [
    { value: 'all', label: 'Все книги' },
    { value: 'true', label: 'В избранном' },
    { value: 'false', label: 'Вне избранного' },
]

function LibraryCabinet({ session, userId }: { session: AuthSession; userId: number }) {
    const [params, setParams] = useSearchParams()
    const filters = parseLibraryFilters(params)
    const query = libraryParams(filters)
    const librarySearch = query.toString()
    const library = useQuery({
        queryKey: [...libraryQueryKey(userId), 'list', librarySearch],
        queryFn: ({ signal }) => getLibrary(session, userId, query, signal),
    })
    const filtered = filters.readingStatus !== undefined || filters.favorite !== undefined
    const lastPage = library.data && Math.max(1, Math.ceil(library.data.total / library.data.page_size))

    if (lastPage && filters.page > lastPage) {
        const search = libraryParams({ ...filters, page: lastPage }).toString()
        return <Navigate to={{ pathname: '/library', search }} replace />
    }

    function applyFilters(next: Partial<LibraryFilters>) {
        setParams(libraryParams({ ...filters, ...next, page: 1 }), { preventScrollReset: true })
    }

    return (
        <section className="library-page" aria-labelledby="library-title">
            <div className="library-page__heading">
                <Typography.Title id="library-title" level={1} className="library-page__title">Мои книги</Typography.Title>
                {library.data && <Typography.Text type="secondary" aria-live="polite">Всего {library.data.total}</Typography.Text>}
            </div>

            <Card classNames={{ body: 'library-filters' }}>
                <div className="library-filters__field">
                    <label htmlFor="library-status-filter">Статус чтения</label>
                    <Select<ReadingStatus | 'all'>
                        id="library-status-filter"
                        value={filters.readingStatus ?? 'all'}
                        options={statusOptions}
                        onChange={(value) => applyFilters({ readingStatus: value === 'all' ? undefined : value })}
                    />
                </div>
                <div className="library-filters__field">
                    <label htmlFor="library-favorite-filter">Избранное</label>
                    <Select<string>
                        id="library-favorite-filter"
                        value={filters.favorite === undefined ? 'all' : String(filters.favorite)}
                        options={favoriteOptions}
                        onChange={(value) => applyFilters({ favorite: value === 'all' ? undefined : value === 'true' })}
                    />
                </div>
                <Button
                    disabled={!filtered}
                    onClick={() => applyFilters({ readingStatus: undefined, favorite: undefined })}
                >
                    Сбросить фильтры
                </Button>
            </Card>

            {library.isPending && (
                <Card role="status" aria-label="Загружаем личную библиотеку" aria-busy="true">
                    <Skeleton active />
                </Card>
            )}
            {library.isError && (
                <RequestError
                    title="Не удалось загрузить личную библиотеку"
                    error={library.error}
                    onRetry={() => { void library.refetch() }}
                />
            )}
            {library.isSuccess && library.data.items.length === 0 && (
                <Card>
                    <Empty description={filtered ? 'По этим фильтрам книг нет' : 'В личной библиотеке пока нет книг'}>
                        {!filtered && <Link className="library-login" to="/books">Перейти в каталог</Link>}
                    </Empty>
                </Card>
            )}
            {library.isSuccess && library.data.items.length > 0 && (
                <>
                    <div className="library-page__entries">
                        {library.data.items.map((entry) => (
                            <LibraryEntryCard
                                key={entry.book_id}
                                session={session}
                                userId={userId}
                                entry={entry}
                                librarySearch={librarySearch}
                            />
                        ))}
                    </div>
                    <Pagination
                        align="center"
                        current={library.data.page}
                        pageSize={library.data.page_size}
                        total={library.data.total}
                        hideOnSinglePage
                        showSizeChanger={false}
                        responsive
                        onChange={(page) => setParams(libraryParams({ ...filters, page }))}
                    />
                </>
            )}
        </section>
    )
}

export function LibraryPage() {
    const { state, session } = useAuth()
    if (state.status !== 'authenticated') return null

    return <LibraryCabinet key={state.user.id} session={session} userId={state.user.id} />
}
