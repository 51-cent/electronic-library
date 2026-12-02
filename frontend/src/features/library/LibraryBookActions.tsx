import { useQuery } from '@tanstack/react-query'
import { Skeleton } from 'antd'
import { Link, useLocation } from 'react-router-dom'
import { RequestError } from '../../components/RequestError'
import { useAuth } from '../auth/AuthProvider'
import type { AuthSession } from '../auth/session'
import type { BookSummary } from '../catalog/api'
import { LibraryControls } from './LibraryControls'
import { findLibraryEntry, libraryQueryKey } from './api'

function BookActionsSkeleton() {
    return (
        <div role="status" aria-label="Загружаем состояние книги" aria-busy="true">
            <Skeleton.Button active />
        </div>
    )
}

function SavedBookActions({ session, userId, book }: {
    session: AuthSession
    userId: number
    book: BookSummary
}) {
    const entry = useQuery({
        queryKey: [...libraryQueryKey(userId), 'book', book.id],
        queryFn: ({ signal }) => findLibraryEntry(session, userId, book.id, signal),
    })

    if (entry.isPending) return <BookActionsSkeleton />
    if (entry.isError) {
        return (
            <RequestError
                title="Не удалось загрузить состояние книги"
                error={entry.error}
                onRetry={() => { void entry.refetch() }}
            />
        )
    }

    return <LibraryControls session={session} userId={userId} book={book} entry={entry.data} />
}

export function LibraryBookActions({ book }: { book: BookSummary }) {
    const { state, session } = useAuth()
    const { pathname, search, hash } = useLocation()

    if (state.status === 'restoring') return <BookActionsSkeleton />
    if (state.status === 'anonymous') {
        return (
            <Link className="library-login" to="/login" state={{ returnTo: `${pathname}${search}${hash}` }}>
                Войдите, чтобы сохранить книгу
            </Link>
        )
    }
    return <SavedBookActions session={session} userId={state.user.id} book={book} />
}
