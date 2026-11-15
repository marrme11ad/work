// HTTP client for the backend API. Errors become ApiError; a 401 signs the user out.

import { isPreviewing } from '../lib/importPreview'
import { play } from '../utils/sound'

// Finished actions that deserve a little chime (utils/sound.ts). Failed changes always get the error tone.
const CHIME = /^\/(purchase-orders\/|signals\/\d+\/apply|users\/invite|reports(\/\d+\/apply)?$|billing\/(subscribe|resume)|alerts\/test|import\/(undo|sample))/

export class ApiError extends Error {
  status: number
  errors: string[]
  constructor(status: number, message: string, errors: string[] = []) {
    super(message)
    this.status = status
    this.errors = errors
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, {
    credentials: 'same-origin',
    ...init,
    // X-Requested-With is required by the server's CSRF check on state-changing requests
    headers: {
      'Content-Type': 'application/json', 'X-Requested-With': 'fetch', ...init?.headers,
      // looking around on the demo of an import: read the demo copy of the data (see lib/importPreview.ts)
      ...(isPreviewing() && !path.startsWith('/import') ? { 'X-Import-Preview': '1' } : {}),
    },
  })
  const changes = !!init?.method && init.method !== 'GET'
  if (!res.ok) {
    if (changes && res.status !== 401) play('error')
    const body = await res.json().catch(() => ({}))
    const detail = body.detail
    if (res.status === 401 && path !== '/auth/me') window.dispatchEvent(new Event('scm:signed-out'))
    if (detail && typeof detail === 'object' && !Array.isArray(detail)) {
      throw new ApiError(res.status, detail.message ?? 'Request failed', detail.errors ?? [])
    }
    const msg = Array.isArray(detail) ? detail.map((d: { msg: string }) => d.msg).join('; ') : detail
    throw new ApiError(res.status, msg ?? `Request failed (${res.status})`)
  }
  if (changes && CHIME.test(path)) play('success')
  return res.json()
}

export const api = {
  get: <T,>(path: string) => request<T>(path),
  post: <T,>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T,>(path: string, body: unknown) => request<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  put: <T,>(path: string, body: unknown) => request<T>(path, { method: 'PUT', body: JSON.stringify(body) }),
  del: <T,>(path: string) => request<T>(path, { method: 'DELETE' }),
}
