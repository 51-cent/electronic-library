import {Button, Result, Typography} from 'antd'
import {useLinkClickHandler} from 'react-router-dom'

export function NotFoundPage() {
    const goHome = useLinkClickHandler('/')

    return (
        <Result
            className="not-found"
            status="404"
            title={<Typography.Title level={1} className="not-found__title">Страница не найдена</Typography.Title>}
            subTitle="Проверьте адрес или вернитесь на главную страницу."
            extra={<Button type="primary" href="/" onClick={goHome}>На главную</Button>}
        />
    )
}
