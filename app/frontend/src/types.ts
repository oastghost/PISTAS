export type Role = 'despachante' | 'ana' | 'ana_supervisor' | 'controlador' | 'handler'

export interface User {
  id: string
  name: string
  role: Role
  /** Airline for dispatchers, handling company for handlers. */
  company: string | null
  /** Set until the owner replaces the temporary password the supervisor gave them. */
  mustChangePassword?: boolean
  /** A dispatcher's flight numbers must start with one of these (RYR, FR). */
  flightPrefixes?: string[]
}

/** ICAO aerodrome reference code letter, derived from wingspan. */
export type Category = 'A' | 'B' | 'C' | 'D' | 'E' | 'F'

export interface Stand {
  id: string
  name: string
  /** Apron number as in the AIP, or "Temporária". */
  apron: string
  /** Critical aircraft as written in the AIP: a type name or "Code C". */
  critical: string
  category: Category
  /** Largest wingspan the stand accepts, in metres. */
  maxWingspanM: number
}

export interface AircraftType {
  code: string
  label: string
  category: Category
  wingspanM: number
  /** Up to 10 t MTOW or 20 seats: may use handlers licensed only for light aircraft. */
  light: boolean
}

/** A ground handling company a dispatcher can ask for assistance. */
export interface HandlingCompany {
  name: string
  /** ANAC licence limited to aircraft up to 10 t MTOW or 20 seats. */
  lightAircraftOnly: boolean
}

/** As the supervisor sees it: with how many handler accounts it has. */
export interface HandlingCompanyAdmin extends HandlingCompany {
  handlers: number
  activeHandlers: number
}

export type ReservationStatus = 'approved' | 'removed'

export interface Reservation {
  id: string
  requestId: string
  standId: string
  /** The aircraft, for example CS-TNP. This is what the screens show. */
  registration: string
  /** The ARRIVAL flight. The aircraft leaves under another number. */
  flightNumber: string
  /** ICAO code of the airport the aircraft came from, for example LEMD. */
  origin: string
  company: string
  aircraftType: string
  /** ISO 8601 */
  start: string
  end: string
  status: ReservationStatus
  handler: string | null
  /** The dispatcher who made the request. */
  requestedBy?: string | null
}

export interface Notice {
  id: string
  reservationId: string
  company: string
  message: string
  createdAt: string
}

export interface Report {
  id: string
  reservationId: string
  text: string
  author: string
  registration: string
  flightNumber: string
  aircraftType: string
  standId: string
  createdAt: string
  /** null until ANA decides: 'removed' (taken off the plan) or 'kept'. */
  decision: ReportDecision | null
  decidedBy: string | null
  decidedAt: string | null
}

export type ReportDecision = 'removed' | 'kept'

export interface StandRequest {
  /** Client-generated. Sending the same id twice never creates a second reservation. */
  requestId: string
  /** The stand the dispatcher bids for. */
  standId: string
  registration: string
  /** Arrival flight number. */
  flightNumber: string
  /** ICAO code of the origin airport. */
  origin: string
  aircraftType: string
  start: string
  end: string
  handler: string | null
}

export interface Airline {
  name: string
  /** Flight number prefixes only this airline may use. */
  prefixes: string[]
  dispatchers: number
  activeDispatchers: number
}

/** An account as the supervisor sees it. Never contains a password. */
export interface ManagedAccount {
  id: string
  username: string
  name: string
  role: Role
  company: string | null
  active: boolean
}

/** Roles the supervisor can create and manage. */
export type ManagedRole = 'despachante' | 'ana' | 'controlador' | 'handler'

export interface NewAccount {
  username: string
  name: string
  role: ManagedRole
  /** The airline of a dispatcher or the handling company of a handler; null otherwise. */
  company: string | null
  /** Temporary password, at least 12 characters. */
  password: string
}

/** readonly: answers, but without quorum (reads only). */
export type NodeStatus = 'up' | 'readonly' | 'down' | 'unknown'

export interface SystemNode {
  name: string
  status: NodeStatus
  detail: string | null
}

/** One layer of the deployment. `path` is the node of this layer that served the request. */
export interface SystemTier {
  key: 'entrance' | 'frontend' | 'gateway' | 'backend' | 'database'
  label: string
  nodes: SystemNode[]
  path: string | null
}

export interface SystemStatus {
  checkedAt: string
  /** The answer came from a database node without quorum: nothing can be saved. */
  readOnly: boolean
  tiers: SystemTier[]
}

export interface AuditEntry {
  id: number
  at: string
  username: string | null
  action: string
  detail: string | null
}
