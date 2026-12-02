import { request } from './client'

export interface HealthResponse {
  status: 'ok'
  database: 'ok'
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>('/health', { signal })
}
