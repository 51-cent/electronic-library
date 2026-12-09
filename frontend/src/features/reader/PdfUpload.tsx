import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Alert, Button, Typography, Upload } from 'antd';
import type { UploadFile, UploadProps } from 'antd';
import { useState } from 'react';
import { useAuth } from '../auth/AuthProvider';
import { authErrorMessage, privateQueryKey } from '../auth/session';
import type { AuthSession } from '../auth/session';
import { bookDetailsKey, bookListsKey } from '../catalog/api';
import type { Book } from '../catalog/api';
import { libraryQueryKey } from '../library/api';
import { uploadPdf } from './api';

interface UploadFormProps {
    book: Book;
    session: AuthSession;
    userId: number;
}

function UploadForm({ book, session, userId }: UploadFormProps) {
    const queryClient = useQueryClient();
    const [file, setFile] = useState<UploadFile['originFileObj']>();
    const [selectionError, setSelectionError] = useState('');
    const upload = useMutation({
        mutationKey: [...privateQueryKey(userId), 'book-pdf', book.id],
        scope: { id: `book-pdf-${book.id}` },
        gcTime: 0,
        mutationFn: (selected: File) => uploadPdf(session, userId, book.id, selected),
        onSuccess: async () => {
            setFile(undefined);
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: bookDetailsKey(book.id) }),
                queryClient.invalidateQueries({ queryKey: bookListsKey }),
                queryClient.invalidateQueries({ queryKey: libraryQueryKey(userId) }),
            ]);
        },
    });

    function clearSelection() {
        upload.reset();
        setFile(undefined);
        setSelectionError('');
    }

    const selectFile: NonNullable<UploadProps['beforeUpload']> = (selected) => {
        clearSelection();
        const unknownType = !selected.type || selected.type === 'application/octet-stream';
        const isPdf = selected.type === 'application/pdf' || (unknownType && /\.pdf$/i.test(selected.name));

        if (!isPdf || selected.size === 0) {
            setSelectionError(selected.size === 0 ? 'Файл пуст. Выберите PDF с содержимым.' : 'Выберите файл PDF.');
            return Upload.LIST_IGNORE;
        }

        setFile(selected);
        return false;
    };

    function submitFile() {
        if (!file || upload.isPending) return;

        upload.mutate(file);
    }

    const error = selectionError || (upload.isError ? authErrorMessage(upload.error) : '');

    return (
        <section className="pdf-upload" aria-labelledby="book-pdf-upload-title">
            <Typography.Title level={2} id="book-pdf-upload-title" className="pdf-upload__title">
                Загрузка PDF
            </Typography.Title>
            <div className="pdf-upload__actions">
                <Upload
                    accept=".pdf,application/pdf"
                    maxCount={1}
                    fileList={file ? [{ uid: file.uid, name: file.name, originFileObj: file }] : []}
                    beforeUpload={selectFile}
                    onRemove={clearSelection}
                    disabled={upload.isPending}
                    showUploadList={{ showRemoveIcon: !upload.isPending }}
                >
                    <Button disabled={upload.isPending}>Выбрать PDF</Button>
                </Upload>
                <Button
                    className="pdf-upload__submit"
                    type="primary"
                    disabled={!file || upload.isPending}
                    loading={upload.isPending}
                    onClick={submitFile}
                >
                    {book.has_content ? 'Заменить PDF' : 'Загрузить PDF'}
                </Button>
            </div>
            {error && <Alert showIcon type="error" title={error} />}
            {upload.isSuccess && <Alert showIcon type="success" title="PDF сохранён." />}
        </section>
    );
}

export function PdfUpload({ book }: { book: Book }) {
    const { state, session } = useAuth();

    if (state.status !== 'authenticated' || state.user.role !== 'admin' || book.is_archived) return null;

    return <UploadForm key={`${state.user.id}-${book.id}`} book={book} session={session} userId={state.user.id} />;
}
