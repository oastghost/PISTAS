import type {
  HandlingCompany,
  HandlingCompanyAdmin,
  AircraftType,
  Airline,
  AuditEntry,
  SystemStatus,
  ManagedAccount,
  NewAccount,
  Notice,
  Report,
  Reservation,
  Stand,
  StandRequest,
  User,
} from '../types'
import { ApiError, type Api, type ApiErrorCode } from './client'
import { setReadOnly } from './readOnly'

/** Talks to the FastAPI backend. The Vite dev server and nginx both forward /api to it. */

const TOKEN_KEY = 'pistas-token'

let token: string | null = null
try {
  token = sessionStorage.getItem(TOKEN_KEY)
} catch {
  token = null
}

let sessionExpiredListener: (() => void) | null = null

/** Called when the backend says the session is gone, so the app can go back to the login. */
export function onSessionExpired(listener: () => void) {
  sessionExpiredListener = listener
}

function setToken(value: string | null) {
  token = value
  try {
    if (value) sessionStorage.setItem(TOKEN_KEY, value)
    else sessionStorage.removeItem(TOKEN_KEY)
  } catch {
    // the token then lives in memory only
  }
}

interface ErrorBody {
  code?: string
  message?: string
  alternatives?: Stand[]
}

/** A gateway error or a lost connection, for example while a load balancer is replaced. */
const TRANSIENT = new Set([502, 503, 504])

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const send = () =>
    fetch(`/api${path}`, {
      method,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  // Sent again once only when that is safe: a read, or a request with a requestId, which the
  // backend recognises when it arrives twice.
  const repeatable = method === 'GET' || (typeof body === 'object' && body !== null && 'requestId' in body)
  let response: Response | null = null
  for (let attempt = 0; attempt < (repeatable ? 2 : 1); attempt++) {
    if (attempt > 0) await new Promise((resolve) => setTimeout(resolve, 300))
    try {
      response = await send()
      if (!TRANSIENT.has(response.status)) break
    } catch {
      response = null
    }
  }
  if (response === null) {
    throw new ApiError('UNAVAILABLE', 'Sem ligação ao servidor. Tente novamente dentro de instantes.')
  }

  if (!TRANSIENT.has(response.status)) setReadOnly(response.headers.get('X-Read-Only') === '1')

  if (response.status === 429) {
    throw new ApiError('UNAVAILABLE', 'Demasiadas tentativas. Aguarde um minuto e tente novamente.')
  }

  if (response.ok) {
    return response.status === 204 ? (undefined as T) : ((await response.json()) as T)
  }

  let error: ErrorBody = {}
  try {
    error = (await response.json()) as ErrorBody
  } catch {
    // not JSON, for example a gateway error page
  }
  const code = (error.code ?? (response.status >= 500 ? 'UNAVAILABLE' : 'INVALID_INPUT')) as ApiErrorCode
  if (code === 'SESSION_EXPIRED') {
    setToken(null)
    sessionExpiredListener?.()
  }
  throw new ApiError(code, error.message ?? 'Ocorreu um erro inesperado.', error.alternatives)
}

export const httpApi: Api = {
  async login(username, password) {
    const result = await call<{ token: string; user: User }>('POST', '/auth/login', { username, password })
    setToken(result.token)
    return result.user
  },

  async logout() {
    setToken(null)
  },

  changePassword: (currentPassword, newPassword) =>
    call<User>('POST', '/auth/change-password', { currentPassword, newPassword }),

  async currentUser() {
    if (!token) return null
    try {
      return await call<User>('GET', '/auth/me')
    } catch (e) {
      if (e instanceof ApiError && e.code === 'SESSION_EXPIRED') return null
      throw e
    }
  },

  listStands: () => call<Stand[]>('GET', '/stands'),
  listAircraftTypes: () => call<AircraftType[]>('GET', '/aircraft-types'),
  listHandlers: () => call<HandlingCompany[]>('GET', '/handlers'),
  listReservations: () => call<Reservation[]>('GET', '/reservations'),

  requestStand: (input: StandRequest) => call<Reservation>('POST', '/reservations', input),
  removeReservation: (reservationId) => call<void>('DELETE', `/reservations/${reservationId}`),
  listNotices: () => call<Notice[]>('GET', '/notices'),
  dismissNotice: (noticeId) => call<void>('POST', `/notices/${noticeId}/dismiss`),
  dismissAllNotices: () => call<void>('POST', '/notices/dismiss'),

  createReport: (reservationId, text) => call<Report>('POST', '/reports', { reservationId, text }),
  listReports: () => call<Report[]>('GET', '/reports'),
  decideReport: (reportId, decision) => call<Report>('POST', `/reports/${reportId}/decision`, { decision }),

  listAirlines: () => call<Airline[]>('GET', '/admin/airlines'),
  createAirline: (name, prefixes) => call<Airline>('POST', '/admin/airlines', { name, prefixes }),
  addAirlinePrefix: (name, prefix) =>
    call<Airline>('POST', `/admin/airlines/${encodeURIComponent(name)}/prefixes`, { prefix }),
  removeAirlinePrefix: (name, prefix) =>
    call<Airline>('DELETE', `/admin/airlines/${encodeURIComponent(name)}/prefixes/${encodeURIComponent(prefix)}`),
  removeAirline: (name) => call<void>('DELETE', `/admin/airlines/${encodeURIComponent(name)}`),
  listHandlingCompanies: () => call<HandlingCompanyAdmin[]>('GET', '/admin/handling-companies'),
  createHandlingCompany: (name, lightAircraftOnly) =>
    call<HandlingCompanyAdmin>('POST', '/admin/handling-companies', { name, lightAircraftOnly }),
  removeHandlingCompany: (name) => call<void>('DELETE', `/admin/handling-companies/${encodeURIComponent(name)}`),
  listAccounts: () => call<ManagedAccount[]>('GET', '/admin/users'),
  createAccount: (input: NewAccount) => call<ManagedAccount>('POST', '/admin/users', input),
  updateAccount: (id, change) => call<ManagedAccount>('PATCH', `/admin/users/${id}`, change),
  listAudit: () => call<AuditEntry[]>('GET', '/admin/audit'),
  systemStatus: () => call<SystemStatus>('GET', '/admin/system'),
}
