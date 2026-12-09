import type { AuthSession } from '../auth/session';
import type { BookSummary } from '../catalog/api';

const contentPath = (bookId: number) => `/books/${bookId}/content`;

export function getPdf(session: AuthSession, userId: number, bookId: number, signal: AbortSignal): Promise<Blob> {
    return session.requestAuthenticatedPdf(userId, contentPath(bookId), signal);
}

export function uploadPdf(session: AuthSession, userId: number, bookId: number, file: File): Promise<BookSummary> {
    const body = new FormData();
    const pdf = file.type === 'application/pdf' ? file : new Blob([file], { type: 'application/pdf' });
    body.append('file', pdf, file.name);
    return session.requestAuthenticated<BookSummary>(userId, contentPath(bookId), { method: 'PUT', body });
}
