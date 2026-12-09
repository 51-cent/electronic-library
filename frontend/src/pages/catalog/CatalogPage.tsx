import { useQuery } from '@tanstack/react-query'
import { Button, Card, Empty, Pagination, Select, Skeleton, Typography } from 'antd'
import { Navigate, useSearchParams } from 'react-router-dom'
import { BookCard } from '../../features/catalog/BookCard'
import { RequestError } from '../../components/RequestError'
import { CatalogFilters } from '../../features/catalog/CatalogFilters'
import { bookListsKey, getBooks } from '../../features/catalog/api';
import {
    booksQuery, catalogParams, filterParams, PAGE_SIZES, parseCatalogSearch, SORT_OPTIONS,
} from '../../features/catalog/searchParams'
import type { CatalogSort } from '../../features/catalog/searchParams'

function CatalogSkeleton() {
    return (
        <div className="catalog-grid" role="status" aria-label="Загружаем книги" aria-busy="true">
            {['first', 'second', 'third'].map(sample => (
                <Card key={sample}>
                    <Skeleton active paragraph={{ rows: 5 }} />
                </Card>
            ))}
        </div>
    )
}

export function CatalogPage() {
    const [params, setParams] = useSearchParams()
    const search = parseCatalogSearch(params)
    const query = booksQuery(search)
    const books = useQuery({
        queryKey: [...bookListsKey, query],
        queryFn: ({ signal }) => getBooks(query, signal),
    })
    const pageSizes = PAGE_SIZES.includes(search.pageSize)
        ? PAGE_SIZES
        : [...PAGE_SIZES, search.pageSize].sort((first, second) => first - second)
    const appliedFilters = filterParams(search.filters).toString()
    const catalogSearch = catalogParams(search).toString()
    const lastPage = books.data && Math.max(1, Math.ceil(books.data.total / books.data.page_size))

    if (lastPage && search.page > lastPage) {
        return (
            <Navigate
                replace
                to={{ pathname: '/books', search: catalogParams({ ...search, page: lastPage }).toString() }}
            />
        )
    }

    function resetFilters() {
        setParams(catalogParams({ ...search, filters: {}, page: 1 }), { preventScrollReset: true })
    }

    return (
        <div className="catalog-page">
            <CatalogFilters
                key={appliedFilters}
                filters={search.filters}
                onApply={(filters) => {
                    setParams(catalogParams({ ...search, filters, page: 1 }), { preventScrollReset: true })
                }}
                onReset={resetFilters}
            />

            <section className="catalog-results" aria-labelledby="catalog-results-heading">
                <div className="catalog-results__toolbar">
                    <div className="catalog-results__summary">
                        <Typography.Title level={2} id="catalog-results-heading" className="catalog-results__title">
                            {appliedFilters ? 'Результаты поиска' : 'Все книги'}
                        </Typography.Title>
                        {books.data && (
                            <Typography.Text type="secondary" aria-live="polite">
                                Всего: {books.data.total}
                            </Typography.Text>
                        )}
                    </div>
                    <div className="catalog-results__controls">
                        <Select<CatalogSort>
                            aria-label="Сортировка книг"
                            className="catalog-results__sort"
                            value={search.sort}
                            options={[...SORT_OPTIONS]}
                            onChange={(sort) => {
                                setParams(catalogParams({ ...search, sort, page: 1 }), { preventScrollReset: true })
                            }}
                        />
                        <Select<number>
                            aria-label="Книг на странице"
                            className="catalog-results__size"
                            value={search.pageSize}
                            options={pageSizes.map((size) => ({ label: `По ${size}`, value: size }))}
                            onChange={(pageSize) => {
                                setParams(catalogParams({ ...search, pageSize, page: 1 }), { preventScrollReset: true })
                            }}
                        />
                    </div>
                </div>

                {books.isPending && <CatalogSkeleton />}
                {books.isError && (
                    <RequestError
                        title="Не удалось загрузить каталог"
                        error={books.error}
                        onRetry={() => { void books.refetch() }}
                    />
                )}
                {books.isSuccess && books.data.items.length === 0 && (
                    <Empty description={appliedFilters ? 'По выбранным условиям книг не найдено' : 'В каталоге пока нет книг'}>
                        {appliedFilters && <Button onClick={resetFilters}>Сбросить фильтры</Button>}
                    </Empty>
                )}
                {books.isSuccess && books.data.items.length > 0 && (
                    <>
                        <div className="catalog-grid">
                            {books.data.items.map((book) => (
                                <BookCard key={book.id} book={book} catalogSearch={catalogSearch} />
                            ))}
                        </div>
                        <Pagination
                            className="catalog-results__pagination"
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
        </div>
    )
}
