import { Alert, Form, Input, InputNumber, Modal } from 'antd';
import { authErrorMessage } from '../auth/session';
import type { Author, Category } from '../catalog/api';

export type DirectoryKind = 'authors' | 'categories';
export type DirectoryRecord = Author | Category;

export interface DirectoryValues {
    name: string;
    birth_year?: number | null;
    biography?: string;
}

interface DirectoryEditorProps {
    kind: DirectoryKind;
    record: DirectoryRecord | null;
    pending: boolean;
    error: Error | null;
    onSubmit: (values: DirectoryValues) => void;
    onClose: () => void;
}

export function directoryRecordName(record: DirectoryRecord) {
    return 'full_name' in record ? record.full_name : record.name;
}

export function DirectoryEditor({ kind, record, pending, error, onSubmit, onClose }: DirectoryEditorProps) {
    const [form] = Form.useForm<DirectoryValues>();
    const isAuthor = kind === 'authors';
    const author = record && 'full_name' in record ? record : null;
    const limit = isAuthor ? 256 : 100;
    const noun = isAuthor ? 'автора' : 'категорию';

    return (
        <Modal
            open
            title={record ? `Изменить ${noun}` : `Добавить ${noun}`}
            okText={record ? 'Сохранить' : 'Добавить'}
            cancelText="Отмена"
            confirmLoading={pending}
            cancelButtonProps={{ disabled: pending }}
            closable={!pending}
            keyboard={!pending}
            mask={{ closable: !pending }}
            onOk={form.submit}
            onCancel={onClose}
        >
            <Form<DirectoryValues>
                form={form}
                layout="vertical"
                requiredMark={false}
                initialValues={{
                    name: record ? directoryRecordName(record) : '',
                    birth_year: author?.birth_year ?? null,
                    biography: author?.biography ?? '',
                }}
                disabled={pending}
                onFinish={onSubmit}
            >
                {error && <Alert className="directory-dialog__error" type="error" showIcon title={authErrorMessage(error)} />}
                <Form.Item
                    name="name"
                    label={isAuthor ? 'Имя автора' : 'Название категории'}
                    rules={[
                        { required: true, whitespace: true, message: 'Заполните поле.' },
                        { max: limit, transform: (value?: string) => value?.trim(), message: `Не более ${limit} символов.` },
                    ]}
                >
                    <Input />
                </Form.Item>
                {isAuthor && (
                    <>
                        <Form.Item
                            name="birth_year"
                            label="Год рождения"
                            rules={[{ type: 'integer', min: 1, max: 9999, message: 'Введите целый год от 1 до 9999.' }]}
                        >
                            <InputNumber min={1} max={9999} precision={0} />
                        </Form.Item>
                        <Form.Item
                            name="biography"
                            label="Биография"
                            rules={[{
                                max: 10000,
                                transform: (value?: string) => value?.trim(),
                                message: 'Биография должна содержать не более 10 000 символов.',
                            }]}
                        >
                            <Input.TextArea rows={4} />
                        </Form.Item>
                    </>
                )}
            </Form>
        </Modal>
    );
}
