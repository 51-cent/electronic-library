import { Card, Tag, Typography } from 'antd'
import { Link } from 'react-router-dom'
import { BookCover } from './BookCover'
import { BookRating } from './BookRating'
import type { Book } from './api'

export function BookCard({ book, catalogSearch }: { book: Book; catalogSearch: string }) {
    return (
        <Link
            to={`/books/${book.id}`}
            state={{ catalogSearch }}
            className="book-card__link"
            aria-label={book.title}
        >
            <Card
                hoverable
                className="book-card"
                classNames={{ body: 'book-card__body' }}
                cover={<div className="book-card__visual"><BookCover book={book} /></div>}
            >
                <div className="book-card__heading">
                    <Typography.Title level={3} className="book-card__title">{book.title}</Typography.Title>
                    <Typography.Text type="secondary" className="book-card__authors">
                        {book.authors.map((author) => author.full_name).join(', ')}
                        {book.publication_year !== null && ` · ${book.publication_year}`}
                    </Typography.Text>
                </div>
                <div className="book-card__categories">
                    {book.categories.slice(0, 2).map((category) => <Tag key={category.id}>{category.name}</Tag>)}
                </div>
                <div className="book-card__rating"><BookRating book={book} /></div>
            </Card>
        </Link>
    )
}
