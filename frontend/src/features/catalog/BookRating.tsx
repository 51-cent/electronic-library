import { Typography } from 'antd'
import type { Book } from './api'

const decimal = new Intl.NumberFormat('ru-RU', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const plural = new Intl.PluralRules('ru-RU')
const ratingNouns: Partial<Record<Intl.LDMLPluralRule, string>> = {
    one: 'оценка',
    few: 'оценки',
    many: 'оценок',
}

export function BookRating({ book }: { book: Pick<Book, 'average_rating' | 'ratings_count'> }) {
    const { average_rating: average, ratings_count: count } = book

    if (average === null) {
        return <Typography.Text type="secondary">Пока без оценок</Typography.Text>
    }

    return (
        <div className="book-rating">
            <span className="book-rating__star" aria-hidden="true">★</span>
            <Typography.Text strong>{decimal.format(average)} из 5</Typography.Text>
            <Typography.Text type="secondary">{count} {ratingNouns[plural.select(count)] ?? 'оценок'}</Typography.Text>
        </div>
    )
}
