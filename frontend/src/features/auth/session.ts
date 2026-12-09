import { ApiError } from '../../api/client'
import {
    loginAccount, logoutAccount, readCsrfCookie, readProfile, refreshTokens, requestPdfWithToken, requestWithToken, updatePassword,
} from './api';
import type { LoginInput, PasswordChangeInput, UserProfile } from './api'

interface Notice {
    type: 'success' | 'warning'
    message: string
}

type AuthState =
    | { status: 'restoring' }
    | { status: 'anonymous'; notice?: Notice }
    | { status: 'authenticated'; user: UserProfile }

function sessionRequired() {
    return new ApiError(401, 'authentication_required', 'Войдите в аккаунт.')
}

function needsRefresh(error: unknown) {
    return error instanceof ApiError
        && error.status === 401
        && ['invalid_session', 'authentication_required'].includes(error.code)
}

export function authErrorMessage(error: unknown) {
    if (error instanceof ApiError && error.code === 'origin_not_allowed') {
        return 'Адрес интерфейса не разрешён в настройках API.'
    }
    if (error instanceof ApiError) return error.message
    return 'Не удалось связаться с сервером. Повторите попытку.'
}

const expiredNotice: Notice = { type: 'warning', message: 'Сессия завершена. Войдите снова.' }

export const privateQueryKey = (userId: number) => ['private', userId] as const

export class AuthSession {
    private state: AuthState = readCsrfCookie() ? { status: 'restoring' } : { status: 'anonymous' }

    private accessToken?: string

    private csrfCookie?: string

    private generation = 0

    private refreshInFlight?: Promise<string>

    private cookieOperations = Promise.resolve()

    private readonly listeners = new Set<() => void>()

    getSnapshot = () => this.state

    subscribe = (listener: () => void) => {
        this.listeners.add(listener)
        return () => { this.listeners.delete(listener) }
    }

    restore = async () => {
        if (this.state.status !== 'restoring') return

        try {
            await this.refresh()
        } catch {
            // Обновление уже сохранило состояние гостя и сообщение для страницы входа.
        }
    }

    signIn = (data: LoginInput) => this.withCookies(async () => {
        const { access_token: accessToken } = await loginAccount(data)
        const user = await readProfile(accessToken)

        this.generation += 1
        this.setSession(accessToken, user)
    })

    signOut = () => {
        const generation = this.generation
        return this.withCookies(async () => {
            this.checkGeneration(generation)
            if (this.state.status !== 'authenticated') return

            try {
                await this.checkCookieAccount()
                await logoutAccount(readCsrfCookie())
            } catch (error) {
                if (!needsRefresh(error)) throw error
            }

            this.setAnonymous({ type: 'success', message: 'Вы вышли из аккаунта.' })
        })
    }

    changePassword = (data: PasswordChangeInput) => {
        const generation = this.generation
        return this.requestWithRefresh((token) => this.withCookies(async () => {
            this.checkGeneration(generation)
            const currentToken = await this.checkCookieAccount()
            await updatePassword(data, currentToken ?? token)
            this.setAnonymous({ type: 'success', message: 'Пароль изменён. Войдите с новым паролем.' })
        }))
    }

    requestAuthenticated<T>(userId: number, path: string, options: RequestInit = {}): Promise<T> {
        return this.requestForUser(userId, options.signal, (token) => requestWithToken<T>(path, token, options));
    }

    requestAuthenticatedPdf(userId: number, path: string, signal: AbortSignal): Promise<Blob> {
        return this.requestForUser(userId, signal, (token) => requestPdfWithToken(path, token, { signal }));
    }

    private async requestForUser<T>(
        userId: number,
        signal: AbortSignal | null | undefined,
        send: (token: string) => Promise<T>,
    ): Promise<T> {
        if (this.state.status !== 'authenticated' || this.state.user.id !== userId) throw sessionRequired();

        const generation = this.generation;
        return this.requestWithRefresh(async (token) => {
            signal?.throwIfAborted();
            const data = await send(token);
            signal?.throwIfAborted();
            this.checkGeneration(generation);
            return data;
        });
    }

    private async requestWithRefresh<T>(send: (accessToken: string) => Promise<T>): Promise<T> {
        const generation = this.generation
        const originalToken = this.accessToken
        if (!originalToken) throw sessionRequired()

        try {
            return await send(originalToken)
        } catch (error) {
            if (!needsRefresh(error) || this.generation !== generation) throw error
        }

        // Другой запрос мог завершить обновление, пока сервер отвечал 401.
        const token = this.accessToken && this.accessToken !== originalToken
            ? this.accessToken
            : await this.refresh()
        this.checkGeneration(generation)

        try {
            return await send(token)
        } catch (error) {
            if (needsRefresh(error) && this.generation === generation && this.accessToken === token) {
                this.setAnonymous(expiredNotice)
            }
            throw error
        }
    }

    private refresh() {
        if (this.refreshInFlight) return this.refreshInFlight

        const generation = this.generation
        this.refreshInFlight = this.withCookies(async () => {
            this.checkGeneration(generation)
            return this.loadCookieSession()
        }).catch((error: unknown) => {
            if (this.generation === generation) {
                this.setAnonymous(needsRefresh(error)
                    ? expiredNotice
                    : { type: 'warning', message: `Не удалось восстановить сессию. ${authErrorMessage(error)}` })
            }
            throw error
        }).finally(() => {
            this.refreshInFlight = undefined
        })

        return this.refreshInFlight
    }

    private async loadCookieSession() {
        const csrf = readCsrfCookie()
        if (!csrf) throw sessionRequired()

        const generation = this.generation
        const previousUser = this.state.status === 'authenticated' ? this.state.user : undefined
        const { access_token: token } = await refreshTokens(csrf)
        const user = await readProfile(token)
        this.checkGeneration(generation)

        if (previousUser && previousUser.id !== user.id) {
            this.setAnonymous(expiredNotice)
            throw sessionRequired()
        }

        this.setSession(token, user)
        return token
    }

    private async checkCookieAccount() {
        const csrf = readCsrfCookie()
        if (csrf && csrf !== this.csrfCookie) {
            // Соседняя вкладка могла обновить cookies или войти в другой аккаунт.
            return this.loadCookieSession()
        }
        return undefined
    }

    private withCookies<T>(action: () => Promise<T>): Promise<T> {
        // Web Locks сериализует запросы, меняющие cookies, между вкладками одного origin.
        const operation = this.cookieOperations.then(() => (
            navigator.locks?.request('electronic-library-auth', action) ?? action()
        ))
        this.cookieOperations = operation.then(() => undefined, () => undefined)
        return operation
    }

    private checkGeneration(generation: number) {
        if (this.generation !== generation) throw sessionRequired()
    }

    private setSession(accessToken: string, user: UserProfile) {
        this.accessToken = accessToken
        this.csrfCookie = readCsrfCookie()
        this.state = { status: 'authenticated', user }
        this.listeners.forEach((listener) => listener())
    }

    private setAnonymous(notice?: Notice) {
        this.generation += 1
        this.accessToken = undefined
        this.csrfCookie = undefined
        this.state = { status: 'anonymous', notice }
        this.listeners.forEach((listener) => listener())
    }
}
