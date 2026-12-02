import { Alert, Button, Form, Input } from 'antd'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { AuthFormPage } from '../../features/auth/AuthFormPage'
import { registerAccount } from '../../features/auth/api'
import type { RegistrationInput } from '../../features/auth/api'
import { newPasswordRules, usernameRules } from '../../features/auth/formRules'
import { useAuthForm } from '../../features/auth/useAuthForm'

const fields = ['first_name', 'last_name', 'username', 'email', 'password']
const trim = (value: string | undefined) => value?.trim()

export function RegisterPage() {
    const navigate = useNavigate()
    const { state: navigationState } = useLocation()
    const { returnTo } = navigationState ?? {}
    const { form, submitting, errorMessage, submit } = useAuthForm(fields)

    return (
        <AuthFormPage
            title="Регистрация"
            footer={<>Уже есть аккаунт? <Link to="/login" state={{ returnTo }}>Войти</Link></>}
        >
            {errorMessage && <Alert type="error" title={errorMessage} showIcon />}
            <Form<RegistrationInput>
                form={form}
                name="register"
                layout="vertical"
                requiredMark={false}
                disabled={submitting}
                onFinish={(data) => submit(async () => {
                    const user = await registerAccount(data)
                    void navigate('/login', { replace: true, state: { registeredUsername: user.username, returnTo } })
                })}
                className="auth-form"
            >
                <div className="auth-form__names">
                    <Form.Item
                        name="first_name"
                        label="Имя"
                        rules={[
                            { required: true, transform: trim, message: 'Введите имя.' },
                            { max: 100, transform: trim, message: 'Максимум 100 символов.' },
                        ]}
                    >
                        <Input autoComplete="given-name" />
                    </Form.Item>
                    <Form.Item
                        name="last_name"
                        label="Фамилия"
                        rules={[
                            { required: true, transform: trim, message: 'Введите фамилию.' },
                            { max: 100, transform: trim, message: 'Максимум 100 символов.' },
                        ]}
                    >
                        <Input autoComplete="family-name" />
                    </Form.Item>
                </div>
                <Form.Item name="username" label="Логин" rules={usernameRules}>
                    <Input autoComplete="username" autoCapitalize="none" spellCheck={false} />
                </Form.Item>
                <Form.Item
                    name="email"
                    label="Электронная почта"
                    rules={[{ required: true, transform: trim, message: 'Введите адрес электронной почты.' }]}
                >
                    <Input autoComplete="email" inputMode="email" />
                </Form.Item>
                <Form.Item name="password" label="Пароль" rules={newPasswordRules} extra="От 8 до 128 символов">
                    <Input.Password autoComplete="new-password" />
                </Form.Item>
                <Button type="primary" htmlType="submit" loading={submitting} block>Создать аккаунт</Button>
            </Form>
        </AuthFormPage>
    )
}
