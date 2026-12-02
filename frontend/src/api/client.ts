const API_BASE_URL = '/api/v1'

export class ApiError extends Error {
    readonly status: number
    readonly code: string
    readonly invalidFields: readonly string[]

    constructor(status: number, code: string, message: string, invalidFields: readonly string[] = []) {
        super(message)
        this.name = 'ApiError'
        this.status = status
        this.code = code
        this.invalidFields = invalidFields
    }
}

function getInvalidFields(issues: unknown[]): string[] {
    return issues.flatMap((issue) => {
        if (!issue || typeof issue !== 'object' || !('loc' in issue) || !Array.isArray(issue.loc)) return []

        const [source, field] = issue.loc

        return source === 'body' && typeof field === 'string' ? [field] : []
    })
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers = new Headers(options.headers)
    headers.set('Accept', 'application/json')

    const response = await fetch(`${API_BASE_URL}${path}`, {
        credentials: 'same-origin',
        ...options,
        headers,
    })

    const body: unknown = await response.json().catch(() => null)

    if (!response.ok) {
        const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
        if (Array.isArray(detail)) {
            throw new ApiError(response.status, 'validation_error', 'Проверьте введённые данные.', getInvalidFields(detail))
        }

        let code = 'request_failed'
        let message = 'Не удалось выполнить запрос.'

        if (detail && typeof detail === 'object') {
            if ('code' in detail && typeof detail.code === 'string') code = detail.code
            if ('message' in detail && typeof detail.message === 'string') message = detail.message
        }

        throw new ApiError(response.status, code, message)
    }

    return response.status === 204 ? undefined as T : body as T
}
