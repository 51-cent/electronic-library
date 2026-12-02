import { Card, Typography } from 'antd'
import type { ReactNode } from 'react'

interface AuthFormPageProps {
    title: string
    children: ReactNode
    footer: ReactNode
}

export function AuthFormPage({ title, children, footer }: AuthFormPageProps) {
    return (
        <section className="auth-page" aria-labelledby="auth-heading">
            <Card className="auth-page__card" variant="borderless" classNames={{ body: 'auth-page__body' }}>
                <Typography.Title level={1} id="auth-heading" className="auth-page__title">
                    {title}
                </Typography.Title>
                {children}
                <div className="auth-page__footer">{footer}</div>
            </Card>
            <div className="auth-page__image" aria-hidden="true" />
        </section>
    )
}
