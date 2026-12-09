import { Button, Typography } from 'antd';
import type { Review } from './api';

interface ReviewItemProps {
    review: Review;
    pending: boolean;
    onEdit?: () => void;
    onDelete?: () => void;
}

const dateFormat = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeZone: 'UTC' });

export function ReviewItem({ review, pending, onEdit, onDelete }: ReviewItemProps) {
    const { user, rating, text, created_at: createdAt } = review;

    return (
        <article className="review-item">
            <div className="review-item__header">
                <div className="review-item__author">
                    <Typography.Text strong>{user.first_name} {user.last_name}</Typography.Text>
                    <Typography.Text type="secondary">
                        <time dateTime={createdAt}>{dateFormat.format(new Date(createdAt))}</time>
                    </Typography.Text>
                </div>
                <div className="review-item__rating">
                    <span className="book-rating__star" aria-hidden="true">★</span>
                    <Typography.Text strong>{rating} из 5</Typography.Text>
                </div>
            </div>
            {text && <Typography.Paragraph className="review-item__text">{text}</Typography.Paragraph>}
            {(onEdit || onDelete) && (
                <div className="review-item__actions">
                    {onEdit && (
                        <Button className="review-item__edit" size="small" type="link" disabled={pending} onClick={onEdit}>
                            Изменить
                        </Button>
                    )}
                    {onDelete && <Button size="small" type="link" danger disabled={pending} onClick={onDelete}>Удалить</Button>}
                </div>
            )}
        </article>
    );
}
