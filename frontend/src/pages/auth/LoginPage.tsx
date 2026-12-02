import { Alert, Button, Form, Input } from 'antd'
import { Link, useLocation } from 'react-router-dom'
import { AuthFormPage } from '../../features/auth/AuthFormPage'
import { useAuth } from '../../features/auth/AuthProvider'
import type { LoginInput } from '../../features/auth/api'
import { usernameRules } from '../../features/auth/formRules'
import { useAuthForm } from '../../features/auth/useAuthForm'

export function LoginPage() {
    const { state, session } = useAuth()
    const { state: navigationState } = useLocation()
    const registeredUsername = typeof navigationState?.registeredUsername === 'string'
        ? navigationState.registeredUsername
        : undefined
    const { form, submitting, errorMessage, submit } = useAuthForm(['username', 'password'])
    const notice = state.status === 'anonymous' ? state.notice : undefined

    return (
        <AuthFormPage
            title="Вход"
            footer={(
                <>
                    Нет аккаунта? <Link to="/register" state={{ returnTo: navigationState?.returnTo }}>Зарегистрироваться</Link>
                </>
            )}
        >
            {notice && <Alert type={notice.type} title={notice.message} showIcon />}
            {registeredUsername && <Alert type="success" title="Аккаунт создан. Войдите, чтобы продолжить." showIcon />}
            {errorMessage && <Alert type="error" title={errorMessage} showIcon />}
            <Form<LoginInput>
                form={form}
                name="login"
                layout="vertical"
                requiredMark={false}
                initialValues={{ username: registeredUsername }}
                disabled={submitting}
                onFinish={(data) => submit(() => session.signIn(data))}
                className="auth-form"
            >
                <Form.Item name="username" label="Логин" rules={usernameRules}>
                    <Input autoComplete="username" autoCapitalize="none" spellCheck={false} />
                </Form.Item>
                <Form.Item
                    name="password"
                    label="Пароль"
                    rules={[
                        { required: true, message: 'Введите пароль.' },
                        { max: 128, message: 'Максимум 128 символов.' },
                    ]}
                >
                    <Input.Password autoComplete="current-password" />
                </Form.Item>
                <Button type="primary" htmlType="submit" loading={submitting} block>Войти</Button>
            </Form>
        </AuthFormPage>
    )
}
