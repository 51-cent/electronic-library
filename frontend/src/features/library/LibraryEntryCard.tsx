import { Card, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import type { AuthSession } from '../auth/session'
import { BookCover } from '../catalog/BookCover'
import { LibraryControls } from './LibraryControls'
import type { LibraryEntry } from './model'

const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeZone: 'UTC' })

interface LibraryEntryCardProps {
    session: AuthSession
    userId: number
    entry: LibraryEntry
    librarySearch: string
}

export function LibraryEntryCard({ session, userId, entry, librarySearch }: LibraryEntryCardProps) {
    const { book, finished_at: finishedAt } = entry

    return (
        <article className="library-entry" aria-label={book.title}>
            <Card classNames={{ body: 'library-entry__body' }}>
                <BookCover book={book} />
                <div className="library-entry__content">
                    <Typography.Title level={2} className="library-entry__title">
                        {book.is_archived
                            ? book.title
                            : <Link to={`/books/${book.id}`} state={{ librarySearch }}>{book.title}</Link>}
                    </Typography.Title>
                    {book.is_archived && <Tag className="library-entry__archive">Удалена из каталога</Tag>}
                    {finishedAt && (
                        <Typography.Text type="secondary">
                            Завершено <time dateTime={finishedAt}>{dateFormat.format(new Date(finishedAt))}</time>
                        </Typography.Text>
                    )}
                </div>
                <LibraryControls session={session} userId={userId} book={book} entry={entry} />
            </Card>
        </article>
    )
}
