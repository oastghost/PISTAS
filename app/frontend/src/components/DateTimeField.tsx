import { useState } from 'react'
import { DayPicker } from './DayPicker'

const MINUTE_STEP = 5
const HOURS = Array.from({ length: 24 }, (_, h) => h)

const pad = (n: number) => String(n).padStart(2, '0')
const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate())
const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString()

interface Props {
  label: string
  /** Milliseconds since the epoch. */
  value: number
  onChange(value: number): void
  /** Earlier days cannot be picked. Defaults to today. */
  minDay?: number
}

/** A day picker (calendar popover with Today and Tomorrow shortcuts) plus hour and minute lists. */
export function DateTimeField({ label, value, onChange, minDay }: Props) {
  const date = new Date(value)
  // Read once: the form is short-lived, and reading the clock in render is not pure.
  const [today] = useState(() => startOfDay(new Date()))
  const floor = Math.max(minDay ?? 0, today.getTime())
  const tomorrow = new Date(today.getFullYear(), today.getMonth(), today.getDate() + 1)

  function setDay(day: Date) {
    const next = new Date(value)
    next.setFullYear(day.getFullYear(), day.getMonth(), day.getDate())
    onChange(next.getTime())
  }

  function setTime(hour: number, minute: number) {
    const next = new Date(value)
    next.setHours(hour, minute, 0, 0)
    onChange(next.getTime())
  }

  // Every 5 minutes, plus the current minute when it falls in between.
  const minute = date.getMinutes()
  const steps = Array.from({ length: 60 / MINUTE_STEP }, (_, i) => i * MINUTE_STEP)
  const minutes = steps.includes(minute) ? steps : [...steps, minute].sort((a, b) => a - b)

  return (
    <div className="dtf">
      <span className="dtf-label">{label}</span>
      <div className="dtf-row">
        <DayPicker label={label} value={value} minDay={floor} onChange={setDay} />
        <div className="dtf-time">
          <select aria-label={`${label}, hora`} value={date.getHours()} onChange={(e) => setTime(Number(e.target.value), date.getMinutes())}>
            {HOURS.map((h) => (
              <option key={h} value={h}>
                {pad(h)}
              </option>
            ))}
          </select>
          <span aria-hidden="true">:</span>
          <select aria-label={`${label}, minutos`} value={date.getMinutes()} onChange={(e) => setTime(date.getHours(), Number(e.target.value))}>
            {minutes.map((m) => (
              <option key={m} value={m}>
                {pad(m)}
              </option>
            ))}
          </select>
        </div>
      </div>
      <div className="dtf-quick">
        <button type="button" className="chip" aria-pressed={sameDay(date, today)} onClick={() => setDay(today)}>
          Hoje
        </button>
        <button type="button" className="chip" aria-pressed={sameDay(date, tomorrow)} onClick={() => setDay(tomorrow)}>
          Amanhã
        </button>
      </div>
    </div>
  )
}
