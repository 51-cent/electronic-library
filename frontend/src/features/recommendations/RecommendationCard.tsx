import { Card, Tag, Typography } from 'antd';
import { Link } from 'react-router-dom';
import { BookCover } from '../catalog/BookCover';
import { BookRating } from '../catalog/BookRating';
import type { Recommendation } from './api';

const reasonLabels: Record<Recommendation['reason_type'], string> = {
    similar_to_read: 'Похожа на прочитанное',
    popular: 'Популярная книга',
    new: 'Новинка',
};

export function RecommendationCard({ item }: { item: Recommendation }) {
    const { book, reason_type: reason } = item;
    const reasonId = `recommendation-reason-${book.id}`;

    return (
        <Link
            to={`/books/${book.id}`}
            state={{ fromRecommendations: true }}
            className="book-card__link"
            aria-label={book.title}
            aria-describedby={reasonId}
        >
            <Card
                hoverable
                className="book-card"
                classNames={{ body: 'book-card__body' }}
                cover={<div className="book-card__visual"><BookCover book={book} /></div>}
            >
                <Typography.Title level={2} className="book-card__title">{book.title}</Typography.Title>
                <div className="book-card__categories">
                    <Tag id={reasonId}>{reasonLabels[reason]}</Tag>
                </div>
                <div className="book-card__rating"><BookRating book={item} /></div>
            </Card>
        </Link>
    );
}
