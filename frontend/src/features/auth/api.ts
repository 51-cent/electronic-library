import { request, requestPdf } from '../../api/client';

export interface LoginInput {
    username: string
    password: string
}

export interface RegistrationInput extends LoginInput {
    first_name: string
    last_name: string
    email: string
}

export interface PasswordChangeInput {
    old_password: string
    new_password: string
}

export interface UserProfile {
    id: number
    username: string
    first_name: string
    last_name: string
    email: string
    role: 'user' | 'admin'
    is_active: boolean
    created_at: string
}

interface TokenResponse {
    access_token: string
    token_type: 'bearer'
    expires_in: number
}

const CSRF_COOKIE_PREFIX = 'library_csrf='

export function readCsrfCookie() {
    return document.cookie
        .split(';')
        .map((entry) => entry.trim())
        .find((entry) => entry.startsWith(CSRF_COOKIE_PREFIX))
        ?.slice(CSRF_COOKIE_PREFIX.length) || undefined
}

function jsonBody(data: RegistrationInput | PasswordChangeInput): RequestInit {
    return {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data),
    }
}

function csrfPost(csrf: string | undefined): RequestInit {
    return {
        method: 'POST',
        headers: csrf ? { 'X-CSRF-Token': csrf } : {},
    }
}

export function registerAccount(data: RegistrationInput) {
    return request<UserProfile>('/auth/register', jsonBody({
        ...data,
        username: data.username.trim(),
        first_name: data.first_name.trim(),
        last_name: data.last_name.trim(),
        email: data.email.trim(),
    }))
}

export function loginAccount({ username, password }: LoginInput) {
    return request<TokenResponse>('/auth/login', {
        method: 'POST',
        body: new URLSearchParams({ username: username.trim(), password }),
    })
}

export function refreshTokens(csrf: string) {
    return request<TokenResponse>('/auth/refresh', csrfPost(csrf))
}

export function logoutAccount(csrf: string | undefined) {
    return request<void>('/auth/logout', csrfPost(csrf))
}

function withAccessToken(accessToken: string, options: RequestInit): RequestInit {
    const headers = new Headers(options.headers);
    headers.set('Authorization', `Bearer ${accessToken}`);
    return { ...options, headers };
}

export function requestWithToken<T>(path: string, accessToken: string, options: RequestInit = {}) {
    return request<T>(path, withAccessToken(accessToken, options));
}

export function requestPdfWithToken(path: string, accessToken: string, options: RequestInit) {
    return requestPdf(path, withAccessToken(accessToken, options));
}

export function readProfile(accessToken: string) {
    return requestWithToken<UserProfile>('/me', accessToken)
}

export function updatePassword(data: PasswordChangeInput, accessToken: string) {
    return requestWithToken<void>('/auth/change-password', accessToken, jsonBody(data))
}
