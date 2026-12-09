import { Alert, Form, Input, Modal, Rate } from 'antd';
import { ApiError } from '../../api/client';
import { authErrorMessage } from '../auth/session';
import type { Review, ReviewDraft } from './api';

interface ReviewEditorProps {
    review: Review | null;
    pending: boolean;
    error: Error | null;
    onSubmit: (draft: ReviewDraft) => void;
    onClose: () => void;
}

interface ReviewFields {
    rating: number;
    text?: string;
}

const textLimit = 5000;

export function ReviewEditor({ review, pending, error, onSubmit, onClose }: ReviewEditorProps) {
    const [form] = Form.useForm<ReviewFields>();
    const conflict = error instanceof ApiError && error.code === 'review_already_exists';

    return (
        <Modal
            open
            title={review ? 'Изменить отзыв' : 'Оставить отзыв'}
            okText={review ? 'Сохранить' : 'Опубликовать'}
            cancelText="Отмена"
            confirmLoading={pending}
            cancelButtonProps={{ disabled: pending }}
            closable={!pending}
            keyboard={!pending}
            onOk={form.submit}
            onCancel={onClose}
        >
            <Form<ReviewFields>
                form={form}
                layout="vertical"
                requiredMark={false}
                initialValues={{ rating: review?.rating ?? 0, text: review?.text ?? '' }}
                disabled={pending}
                onFinish={({ rating, text }) => onSubmit({ rating, text: text?.trim() || null })}
                className="review-editor"
            >
                {error && (
                    <Alert
                        type="error"
                        showIcon
                        title={authErrorMessage(error)}
                        description={conflict ? 'Закройте форму, чтобы открыть сохранённый отзыв.' : undefined}
                    />
                )}
                <Form.Item
                    name="rating"
                    label="Оценка"
                    rules={[{ type: 'integer', required: true, min: 1, max: 5, message: 'Выберите оценку от 1 до 5.' }]}
                >
                    <Rate allowClear={false} aria-label="Оценка книги" disabled={pending} />
                </Form.Item>
                <Form.Item
                    name="text"
                    label="Текст отзыва (по желанию)"
                    rules={[{
                        max: textLimit,
                        transform: (value: string | undefined) => value?.trim(),
                        message: 'Текст отзыва должен содержать не более 5000 символов.',
                    }]}
                >
                    <Input.TextArea rows={4} count={{ show: true, max: textLimit, strategy: (value) => [...value].length }} />
                </Form.Item>
            </Form>
        </Modal>
    );
}
