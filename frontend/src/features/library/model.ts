import type { BookSummary } from '../catalog/api'
import { positiveInteger } from '../catalog/searchParams'

const READING_STATUSES = ['planned', 'reading', 'finished'] as const
export type ReadingStatus = typeof READING_STATUSES[number]

export const readingStatusLabels: Record<ReadingStatus, string> = {
    planned: 'Хочу прочитать',
    reading: 'Читаю',
    finished: 'Прочитано',
}

export const readingStatusOptions = READING_STATUSES.map((value) => ({
    value,
    label: readingStatusLabels[value],
}))

export interface LibraryEntry {
    user_id: number
    book_id: number
    is_favorite: boolean
    reading_status: ReadingStatus
    finished_at: string | null
    created_at: string
    updated_at: string
    book: BookSummary
}

export interface LibraryFilters {
    readingStatus?: ReadingStatus
    favorite?: boolean
    page: number
    pageSize: number
}

const DEFAULT_PAGE_SIZE = 20

export function parseLibraryFilters(params: URLSearchParams): LibraryFilters {
    const status = params.get('reading_status')
    const favorite = params.get('is_favorite')

    return {
        readingStatus: READING_STATUSES.find((value) => value === status),
        favorite: favorite === 'true' || favorite === 'false' ? favorite === 'true' : undefined,
        page: positiveInteger(params.get('page')) ?? 1,
        pageSize: positiveInteger(params.get('page_size'), 100) ?? DEFAULT_PAGE_SIZE,
    }
}

export function libraryParams(filters: LibraryFilters) {
    const params = new URLSearchParams()
    if (filters.readingStatus) params.set('reading_status', filters.readingStatus)
    if (filters.favorite !== undefined) params.set('is_favorite', String(filters.favorite))
    if (filters.page > 1) params.set('page', String(filters.page))
    if (filters.pageSize !== DEFAULT_PAGE_SIZE) params.set('page_size', String(filters.pageSize))
    return params
}
