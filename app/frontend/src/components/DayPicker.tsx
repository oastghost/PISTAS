import { useEffect, useId, useMemo, useRef, useState } from 'react'

const WEEKDAYS = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']

const monthFmt = new Intl.DateTimeFormat('pt-PT', { month: 'long', year: 'numeric' })
const dayFmt = new Intl.DateTimeFormat('pt-PT', { weekday: 'short', day: 'numeric', month: 'short' })

const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate())
const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString()

interface Props {
  /** Used for the accessible names of the button and the calendar. */
  label: string
  /** Any time in the chosen day, in milliseconds since the epoch. */
  value: number
  /** Called with midnight (local time) of the picked day. */
  onChange(day: Date): void
  /** Earlier days cannot be picked. null allows any day. */
  minDay: number | null
  /** Which edge of the button the calendar lines up with. */
  align?: 'left' | 'right'
}

/** The app's one calendar: a button showing the day and a Monday-first month popover in Portuguese. */
export function DayPicker({ label, value, onChange, minDay, align = 'left' }: Props) {
  const date = new Date(value)
  const [open, setOpen] = useState(false)
  const [shown, setShown] = useState(() => new Date(date.getFullYear(), date.getMonth(), 1))
  const box = useRef<HTMLDivElement>(null)
  const popupId = useId()

  const [today] = useState(() => startOfDay(new Date()))
  const floor = minDay === null ? null : startOfDay(new Date(minDay))

  useEffect(() => {
    if (!open) return
    const close = (e: Event) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !box.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  // Monday-first grid of the shown month, padded with the neighbouring days.
  const cells = useMemo(() => {
    const first = new Date(shown.getFullYear(), shown.getMonth(), 1)
    const lead = (first.getDay() + 6) % 7
    return Array.from({ length: 42 }, (_, i) => new Date(first.getFullYear(), first.getMonth(), 1 - lead + i))
  }, [shown])

  const canGoBack = floor === null || new Date(shown.getFullYear(), shown.getMonth(), 0) >= floor

  return (
    <div className="dp" ref={box}>
      <button
        type="button"
        className="dtf-date"
        aria-label={`${label}: ${dayFmt.format(date)}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={popupId}
        onClick={() => {
          setShown(new Date(date.getFullYear(), date.getMonth(), 1))
          setOpen((o) => !o)
        }}
      >
        <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
          <path
            d="M5 2v2M15 2v2M3 7h14M4.5 4h11A1.5 1.5 0 0 1 17 5.500v10a1.500 1.500 0 0 1-1.500 1.500h-11A1.500 1.500 0 0 1 3 15.500v-10A1.500 1.500 0 0 1 4.500 4Z"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        </svg>
        {dayFmt.format(date)}
      </button>

      {open && (
        <div
          className={align === 'right' ? 'dtf-pop right' : 'dtf-pop'}
          id={popupId}
          role="dialog"
          aria-label={`${label}, escolher dia`}
        >
          <div className="dtf-month">
            <button
              type="button"
              className="icon"
              aria-label="Mês anterior"
              disabled={!canGoBack}
              onClick={() => setShown(new Date(shown.getFullYear(), shown.getMonth() - 1, 1))}
            >
              ‹
            </button>
            <strong>{monthFmt.format(shown)}</strong>
            <button
              type="button"
              className="icon"
              aria-label="Mês seguinte"
              onClick={() => setShown(new Date(shown.getFullYear(), shown.getMonth() + 1, 1))}
            >
              ›
            </button>
          </div>
          <div className="dtf-grid" role="grid">
            {WEEKDAYS.map((w) => (
              <span key={w} className="dtf-wd" role="columnheader">
                {w}
              </span>
            ))}
            {cells.map((day) => {
              const inMonth = day.getMonth() === shown.getMonth()
              const classes = ['dtf-day', inMonth ? '' : 'outside', sameDay(day, today) ? 'today' : '']
                .filter(Boolean)
                .join(' ')
              return (
                <button
                  key={day.getTime()}
                  type="button"
                  role="gridcell"
                  className={classes}
                  aria-selected={sameDay(day, date)}
                  disabled={floor !== null && day < floor}
                  onClick={() => {
                    onChange(day)
                    setOpen(false)
                  }}
                >
                  {day.getDate()}
                </button>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
