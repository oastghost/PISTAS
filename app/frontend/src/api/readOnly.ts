import { useSyncExternalStore } from 'react'

/**
 * Whether the last answer from the backend came from a database node without quorum
 * (header X-Read-Only). The plan can still be consulted; nothing can be saved.
 */
let readOnly = false
const listeners = new Set<() => void>()

export function setReadOnly(value: boolean) {
  if (value === readOnly) return
  readOnly = value
  listeners.forEach((listener) => listener())
}

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useReadOnly(): boolean {
  return useSyncExternalStore(subscribe, () => readOnly)
}
