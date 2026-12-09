import { request } from '../../api/client'

export interface Page<T> {
    items: T[]
    total: number
    page: number
    page_size: number
}

export interface Author {
    id: number
    full_name: string
    birth_year: number | null
    biography: string | null
}

export interface Category {
    id: number
    name: string
}

export interface BookSummary {
    id: number
    title: string
    cover_url: string | null
    is_archived: boolean
    has_content: boolean
}

export interface Book extends BookSummary {
    description: string
    isbn: string | null
    publication_year: number | null
    status: 'active' | 'unavailable'
    authors: Author[]
    categories: Category[]
    average_rating: number | null
    ratings_count: number
    created_at: string
    updated_at: string
    deleted_at: string | null
}

export const bookDetailsKey = (bookId: number | undefined) => ['books', 'detail', bookId] as const;
export const bookListsKey = ['books', 'list'] as const;
export const authorsKey = ['authors', 'directory'] as const;
export const categoriesKey = ['categories', 'directory'] as const;

export function getBooks(query: string, signal?: AbortSignal) {
    return request<Page<Book>>(`/books?${query}`, { signal })
}

export function getBook(id: number, signal?: AbortSignal) {
    return request<Book>(`/books/${id}`, { signal })
}

async function getDirectory<T>(path: string, signal?: AbortSignal): Promise<T[]> {
    const pageSize = 100
    const first = await request<Page<T>>(`${path}?page_size=${pageSize}`, { signal })
    const items = [...first.items]

    for (let page = 2; (page - 1) * pageSize < first.total; page += 1) {
        const next = await request<Page<T>>(
            `${path}?page_size=${pageSize}&page=${page}`,
            { signal },
        )
        items.push(...next.items)
    }

    return items
}

export function getAuthors(signal?: AbortSignal) {
    return getDirectory<Author>('/authors', signal)
}

export function getCategories(signal?: AbortSignal) {
    return getDirectory<Category>('/categories', signal)
}
