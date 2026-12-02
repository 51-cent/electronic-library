import { Alert, Button } from 'antd'
import { ApiError } from '../api/client'

interface RequestErrorProps {
    title: string
    error: Error
    onRetry: () => void
}

export function RequestError({ title, error, onRetry }: RequestErrorProps) {
    return (
        <Alert
            type="error"
            showIcon
            title={title}
            description={error instanceof ApiError ? error.message : 'Проверьте подключение к серверу и повторите запрос.'}
            action={<Button onClick={onRetry}>Повторить</Button>}
        />
    )
}
