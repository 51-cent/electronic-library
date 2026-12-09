import { useIsMutating, useMutation, useQueryClient } from '@tanstack/react-query'
import { Alert, Button, Select, Tag } from 'antd'
import { authErrorMessage } from '../auth/session'
import type { AuthSession } from '../auth/session'
import type { BookSummary } from '../catalog/api'
import { recommendationsQueryKey } from '../recommendations/api';
import { libraryQueryKey, setFavorite, setReadingStatus } from './api'
import { readingStatusLabels, readingStatusOptions } from './model'
import type { LibraryEntry, ReadingStatus } from './model'

interface LibraryControlsProps {
    session: AuthSession
    userId: number
    book: BookSummary
    entry: LibraryEntry | null
}

type LibraryChange = { type: 'favorite'; value: boolean } | { type: 'status'; value: ReadingStatus }

export function LibraryControls({ session, userId, book, entry }: LibraryControlsProps) {
    const queryClient = useQueryClient()
    const queryKey = libraryQueryKey(userId)
    const mutationKey = [...queryKey, 'change', book.id]
    const changing = useIsMutating({ mutationKey, exact: true }) > 0
    const favorite = entry?.is_favorite === true

    const change = useMutation({
        mutationKey,
        scope: { id: `library-${userId}-${book.id}` },
        mutationFn: (next: LibraryChange) => (
            next.type === 'favorite'
                ? setFavorite(session, userId, book.id, next.value)
                : setReadingStatus(session, userId, book.id, next.value)
        ),
        onSettled: async (_data, _error, command) => {
            const state = session.getSnapshot();
            if (state.status === 'authenticated' && state.user.id === userId) {
                await Promise.all([
                    queryClient.invalidateQueries({ queryKey }),
                    command.type === 'status' && queryClient.invalidateQueries({
                        queryKey: recommendationsQueryKey(userId),
                    }),
                ]);
            }
        },
    })

    return (
        <div className="library-controls">
            <div className="library-controls__actions">
                {book.is_archived && entry && <Tag>{readingStatusLabels[entry.reading_status]}</Tag>}
                {!book.is_archived && (
                    <Select<ReadingStatus>
                        aria-label="Статус чтения"
                        className="library-controls__status"
                        placeholder="Выбрать статус"
                        value={entry?.reading_status ?? null}
                        options={readingStatusOptions}
                        disabled={changing}
                        loading={change.isPending && change.variables?.type === 'status'}
                        onChange={(value) => change.mutate({ type: 'status', value })}
                    />
                )}
                {(!book.is_archived || favorite) && (
                    <Button
                        type={favorite ? 'primary' : 'default'}
                        aria-pressed={favorite}
                        disabled={changing}
                        loading={change.isPending && change.variables?.type === 'favorite'}
                        onClick={() => change.mutate({ type: 'favorite', value: !favorite })}
                    >
                        {favorite ? 'Убрать из избранного' : 'В избранное'}
                    </Button>
                )}
            </div>
            {change.isError && <Alert type="error" showIcon title={authErrorMessage(change.error)} />}
        </div>
    )
}
