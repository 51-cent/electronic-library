export const SORT_OPTIONS = [
    { value: 'created_at:desc', label: 'Сначала новые' },
    { value: 'created_at:asc', label: 'Сначала ранние добавления' },
    { value: 'rating:desc', label: 'Высокий рейтинг' },
    { value: 'rating:asc', label: 'Низкий рейтинг' },
    { value: 'title:asc', label: 'Название от А до Я' },
    { value: 'title:desc', label: 'Название от Я до А' },
    { value: 'publication_year:desc', label: 'Новее по году издания' },
    { value: 'publication_year:asc', label: 'Старше по году издания' },
] as const

export const PAGE_SIZES = [6, 12, 24, 48]
const DEFAULT_SORT = SORT_OPTIONS[0].value
const DEFAULT_PAGE_SIZE = 12

export type CatalogSort = typeof SORT_OPTIONS[number]['value']

export interface CatalogFilters {
    q?: string
    author_id?: number
    category_id?: number
    year_from?: number
    year_to?: number
    created_from?: string
    created_to?: string
}

export interface CatalogSearch {
    filters: CatalogFilters
    sort: CatalogSort
    page: number
    pageSize: number
}

const FILTER_NAMES = [
    'q', 'author_id', 'category_id', 'year_from', 'year_to', 'created_from', 'created_to',
] as const satisfies readonly (keyof CatalogFilters)[]

export function positiveInteger(value: string | null | undefined, max = Number.MAX_SAFE_INTEGER) {
    if (!value || !/^[0-9]+$/.test(value)) return undefined

    const number = Number(value)
    return number >= 1 && number <= max ? number : undefined
}

export function dateValue(value: string | null | undefined) {
    if (!value || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(value) || value.startsWith('0000')) {
        return undefined
    }

    const date = new Date(`${value}T00:00:00Z`)
    return Number.isFinite(date.getTime()) && date.toISOString().startsWith(value) ? value : undefined
}

export function parseCatalogSearch(params: URLSearchParams): CatalogSearch {
    const sorting = `${params.get('sort_by') ?? 'created_at'}:${params.get('sort_order') ?? 'desc'}`
    const yearFrom = positiveInteger(params.get('year_from'), 9999)
    const yearTo = positiveInteger(params.get('year_to'), 9999)
    const createdFrom = dateValue(params.get('created_from'))
    const createdTo = dateValue(params.get('created_to'))
    const yearsInOrder = yearFrom === undefined || yearTo === undefined || yearFrom <= yearTo
    const datesInOrder = !createdFrom || !createdTo || createdFrom < createdTo

    return {
        filters: {
            q: params.get('q')?.trim().slice(0, 256) || undefined,
            author_id: positiveInteger(params.get('author_id')),
            category_id: positiveInteger(params.get('category_id')),
            year_from: yearsInOrder ? yearFrom : undefined,
            year_to: yearsInOrder ? yearTo : undefined,
            created_from: datesInOrder ? createdFrom : undefined,
            created_to: datesInOrder ? createdTo : undefined,
        },
        sort: SORT_OPTIONS.find(({ value }) => value === sorting)?.value ?? DEFAULT_SORT,
        page: positiveInteger(params.get('page')) ?? 1,
        pageSize: positiveInteger(params.get('page_size'), 100) ?? DEFAULT_PAGE_SIZE,
    }
}

export function filterParams(filters: CatalogFilters) {
    const params = new URLSearchParams()

    FILTER_NAMES.forEach((name) => {
        const value = filters[name]?.toString().trim()
        if (value) params.set(name, value)
    })

    return params
}

export function catalogParams({ filters, sort, page, pageSize }: CatalogSearch) {
    const params = filterParams(filters)
    const [field, direction] = sort.split(':')

    if (sort !== DEFAULT_SORT) {
        params.set('sort_by', field)
        params.set('sort_order', direction)
    }
    if (page > 1) params.set('page', String(page))
    if (pageSize !== DEFAULT_PAGE_SIZE) params.set('page_size', String(pageSize))

    return params
}

export function booksQuery(search: CatalogSearch) {
    const params = catalogParams(search)
    params.set('page_size', String(search.pageSize))

    // Календарные дни в интерфейсе обозначают полночь UTC.
    if (search.filters.created_from) params.set('created_from', `${search.filters.created_from}T00:00:00Z`)
    if (search.filters.created_to) params.set('created_to', `${search.filters.created_to}T00:00:00Z`)

    return params.toString()
}
