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
  ReportDecision,
  Reservation,
  Stand,
  StandRequest,
  User,
} from '../types'

export type ApiErrorCode =
  | 'READ_ONLY'
  | 'INVALID_CREDENTIALS'
  | 'SESSION_EXPIRED'
  | 'FORBIDDEN'
  | 'PASSWORD_CHANGE_REQUIRED'
  | 'NOT_FOUND'
  | 'CONFLICT'
  | 'INVALID_INPUT'
  | 'STAND_TOO_SMALL'
  | 'STAND_UNAVAILABLE'
  | 'UNAVAILABLE'

export class ApiError extends Error {
  code: ApiErrorCode
  /** Only on a refused stand request: what the AI module proposes instead, best first. */
  alternatives?: Stand[]

  constructor(code: ApiErrorCode, message: string, alternatives?: Stand[]) {
    super(message)
    this.code = code
    this.alternatives = alternatives
  }
}

/**
 * The only contract the screens depend on. The mock implements it today and a
 * fetch-based client for the FastAPI backend replaces it later. Roles are enforced
 * by the backend; the screens hiding buttons is not security.
 */
export interface Api {
  login(username: string, password: string): Promise<User>
  logout(): Promise<void>
  currentUser(): Promise<User | null>
  /** Needs the current password. Clears mustChangePassword. */
  changePassword(currentPassword: string, newPassword: string): Promise<User>

  listStands(): Promise<Stand[]>
  listAircraftTypes(): Promise<AircraftType[]>
  listHandlers(): Promise<HandlingCompany[]>
  listReservations(): Promise<Reservation[]>

  /**
   * Bid for one specific stand. Approved when it is free and the aircraft fits. A refusal is an
   * ApiError that carries the alternatives: nothing is written and the dispatcher bids again.
   */
  requestStand(input: StandRequest): Promise<Reservation>
  removeReservation(reservationId: string): Promise<void>
  listNotices(): Promise<Notice[]>
  /** Hides one notice for the current dispatcher only. */
  dismissNotice(noticeId: string): Promise<void>
  /** Hides every current notice for the current dispatcher. */
  dismissAllNotices(): Promise<void>

  createReport(reservationId: string, text: string): Promise<Report>
  listReports(): Promise<Report[]>
  /** ANA only. 'removed' also removes the allocation and warns the airline. Decided once. */
  decideReport(reportId: string, decision: ReportDecision): Promise<Report>

  // Supervisor only: airlines and accounts. The backend refuses every other role.
  listAirlines(): Promise<Airline[]>
  createAirline(name: string, prefixes: string[]): Promise<Airline>
  addAirlinePrefix(name: string, prefix: string): Promise<Airline>
  removeAirlinePrefix(name: string, prefix: string): Promise<Airline>
  /** Refused while the airline has upcoming allocations. Disables its dispatcher accounts. */
  removeAirline(name: string): Promise<void>
  listHandlingCompanies(): Promise<HandlingCompanyAdmin[]>
  createHandlingCompany(name: string, lightAircraftOnly: boolean): Promise<HandlingCompanyAdmin>
  /** Refused while the company has upcoming allocations. Disables its handler accounts. */
  removeHandlingCompany(name: string): Promise<void>
  listAccounts(): Promise<ManagedAccount[]>
  createAccount(input: NewAccount): Promise<ManagedAccount>
  updateAccount(id: string, change: { active?: boolean; password?: string }): Promise<ManagedAccount>
  listAudit(): Promise<AuditEntry[]>
  /** Supervisor only: the path this request took and whether every node answers. */
  systemStatus(): Promise<SystemStatus>
}
