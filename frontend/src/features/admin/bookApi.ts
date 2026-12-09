import type { AuthSession } from '../auth/session';
import type { Book } from '../catalog/api';

export interface BookDraft {
    title: string;
    description: string;
    isbn: string | null;
    publication_year: number | null;
    status: Book['status'];
    cover_url: string | null;
    author_ids: number[];
    category_ids: number[];
}

type BookWriteResult = Pick<Book, 'id'>;

export function saveBook(session: AuthSession, userId: number, draft: Partial<BookDraft>, bookId?: number) {
    return session.requestAuthenticated<BookWriteResult>(userId, bookId === undefined ? '/books' : `/books/${bookId}`, {
        method: bookId === undefined ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(draft),
    });
}

export function archiveBook(session: AuthSession, userId: number, bookId: number) {
    return session.requestAuthenticated<void>(userId, `/books/${bookId}`, { method: 'DELETE' });
}
