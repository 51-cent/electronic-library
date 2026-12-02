import { Alert, Button, Card, Descriptions, Form, Input, Typography } from 'antd'
import { useState } from 'react'
import { useAuth } from '../../features/auth/AuthProvider'
import type { PasswordChangeInput } from '../../features/auth/api'
import { newPasswordRules } from '../../features/auth/formRules'
import { authErrorMessage } from '../../features/auth/session'
import { useAuthForm } from '../../features/auth/useAuthForm'

interface PasswordFormValues extends PasswordChangeInput {
    confirm_password: string
}

export function ProfilePage() {
    const { state, session } = useAuth()
    const { form, submitting, errorMessage, submit } = useAuthForm(['old_password', 'new_password'])
    const [loggingOut, setLoggingOut] = useState(false)
    const [logoutError, setLogoutError] = useState('')

    if (state.status !== 'authenticated') return null

    const { user } = state

    async function signOut() {
        setLoggingOut(true)
        setLogoutError('')
        try {
            await session.signOut()
        } catch (error) {
            setLogoutError(authErrorMessage(error))
        } finally {
            setLoggingOut(false)
        }
    }

    return (
        <section className="profile-page" aria-labelledby="profile-heading">
            <div className="profile-page__header">
                <Typography.Title level={1} id="profile-heading" className="profile-page__title">
                    Профиль
                </Typography.Title>
                <Button loading={loggingOut} disabled={submitting} onClick={() => { void signOut() }}>
                    Выйти
                </Button>
            </div>
            {logoutError && <Alert type="error" title={logoutError} showIcon />}
            <div className="profile-page__grid">
                <Card
                    title={(
                        <Typography.Title level={2} className="profile-page__subtitle">Данные аккаунта</Typography.Title>
                    )}
                >
                    <Descriptions
                        className="profile-page__details"
                        layout="vertical"
                        colon={false}
                        column={1}
                        items={[
                            { key: 'first_name', label: 'Имя', children: user.first_name },
                            { key: 'last_name', label: 'Фамилия', children: user.last_name },
                            { key: 'username', label: 'Логин', children: user.username },
                            { key: 'email', label: 'Электронная почта', children: user.email },
                            { key: 'role', label: 'Роль', children: user.role === 'admin' ? 'Администратор' : 'Читатель' },
                        ]}
                    />
                </Card>
                <Card
                    title={(
                        <Typography.Title level={2} className="profile-page__subtitle">Смена пароля</Typography.Title>
                    )}
                    classNames={{ body: 'profile-page__password' }}
                >
                    {errorMessage && <Alert type="error" title={errorMessage} showIcon />}
                    <Form<PasswordFormValues>
                        form={form}
                        name="change-password"
                        layout="vertical"
                        requiredMark={false}
                        disabled={submitting || loggingOut}
                        onFinish={({ old_password, new_password }) => submit(
                            () => session.changePassword({ old_password, new_password }),
                        )}
                        className="auth-form"
                    >
                        <Form.Item
                            name="old_password"
                            label="Текущий пароль"
                            rules={[
                                { required: true, message: 'Введите текущий пароль.' },
                                { max: 128, message: 'Максимум 128 символов.' },
                            ]}
                        >
                            <Input.Password autoComplete="current-password" />
                        </Form.Item>
                        <Form.Item
                            name="new_password"
                            label="Новый пароль"
                            extra="От 8 до 128 символов"
                            dependencies={['old_password']}
                            rules={[
                                ...newPasswordRules,
                                ({ getFieldValue }) => ({
                                    validator(_, value?: string) {
                                        return value && value === getFieldValue('old_password')
                                            ? Promise.reject(new Error('Новый пароль должен отличаться от текущего.'))
                                            : Promise.resolve()
                                    },
                                }),
                            ]}
                        >
                            <Input.Password autoComplete="new-password" />
                        </Form.Item>
                        <Form.Item
                            name="confirm_password"
                            label="Повторите новый пароль"
                            dependencies={['new_password']}
                            rules={[
                                { required: true, message: 'Повторите новый пароль.' },
                                ({ getFieldValue }) => ({
                                    validator(_, value?: string) {
                                        return value && value !== getFieldValue('new_password')
                                            ? Promise.reject(new Error('Пароли не совпадают.'))
                                            : Promise.resolve()
                                    },
                                }),
                            ]}
                        >
                            <Input.Password autoComplete="new-password" />
                        </Form.Item>
                        <Button type="primary" htmlType="submit" loading={submitting}>Изменить пароль</Button>
                    </Form>
                </Card>
            </div>
        </section>
    )
}
