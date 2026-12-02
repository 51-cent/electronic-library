import { useState } from 'react'
import type { BookSummary } from './api'

const COVER_TONES = ['sage', 'clay', 'ink', 'ochre']

export function BookCover({ book }: { book: BookSummary }) {
    const [failedUrl, setFailedUrl] = useState<string | null>(null)
    const url = book.cover_url

    if (url && failedUrl !== url) {
        return (
            <img
                className="book-cover book-cover--image"
                src={url}
                alt=""
                loading="lazy"
                referrerPolicy="no-referrer"
                onError={() => setFailedUrl(url)}
            />
        )
    }

    const tone = COVER_TONES[book.id % COVER_TONES.length]

    return (
        <div className={`book-cover book-cover--${tone}`} aria-hidden="true">
            <span className="book-cover__title">{book.title}</span>
        </div>
    )
}
