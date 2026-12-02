import { privateQueryKey } from '../auth/session'
import type { AuthSession } from '../auth/session'
import type { Page } from '../catalog/api'
import type { LibraryEntry, ReadingStatus } from './model'

export const libraryQueryKey = (userId: number) => [...privateQueryKey(userId), 'library'] as const

export function getLibrary(session: AuthSession, userId: number, params: URLSearchParams, signal?: AbortSignal) {
    const query = params.toString()
    const path = query ? `/me/library?${query}` : '/me/library'
    return session.requestAuthenticated<Page<LibraryEntry>>(userId, path, { signal })
}

export async function findLibraryEntry(session: AuthSession, userId: number, bookId: number, signal: AbortSignal) {
    // В API есть постраничный список. Ищем книгу по всей личной библиотеке.
    const params = new URLSearchParams({ page_size: '100' })
    for (let page = 1; ; page += 1) {
        params.set('page', String(page))
        const result = await getLibrary(session, userId, params, signal)
        const entry = result.items.find((item) => item.book_id === bookId)
        if (entry) return entry
        if (!result.items.length || page * result.page_size >= result.total) return null
    }
}

export function setFavorite(session: AuthSession, userId: number, bookId: number, favorite: boolean) {
    return session.requestAuthenticated<LibraryEntry | void>(userId, `/me/favorites/${bookId}`, {
        method: favorite ? 'PUT' : 'DELETE',
    })
}

export function setReadingStatus(session: AuthSession, userId: number, bookId: number, status: ReadingStatus) {
    return session.requestAuthenticated<LibraryEntry>(userId, `/me/library/${bookId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reading_status: status }),
    })
}
