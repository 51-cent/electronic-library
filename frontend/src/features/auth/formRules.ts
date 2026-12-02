export const usernameRules = [
    { required: true, transform: (value: string | undefined) => value?.trim(), message: 'Введите логин.' },
    {
        pattern: /^[a-zA-Z0-9_]{3,64}$/,
        transform: (value: string | undefined) => value?.trim(),
        message: 'От 3 до 64 латинских букв, цифр или знаков подчёркивания.',
    },
]

export const newPasswordRules = [
    { required: true, message: 'Введите пароль.' },
    { min: 8, max: 128, message: 'Введите от 8 до 128 символов.' },
]
