import { useEffect, useId, useState, type KeyboardEvent, type ReactNode } from 'react'

export interface ComboOption {
  value: string
  label: string
  detail?: string
}

interface Props {
  label: string
  value: string
  onChange(value: string): void
  options: ComboOption[]
  placeholder?: string
  maxLength?: number
  /** Shown when nothing matches. */
  emptyText: string
  /** Hint under the control. */
  children?: ReactNode
}

const plain = (s: string) => s.toUpperCase().replace(/[^A-Z0-9]/g, '')

/** A text field with a dropdown that filters by code or name, in place of the browser's datalist. */
export function ComboField({ label, value, onChange, options, placeholder, maxLength, emptyText, children }: Props) {
  const [open, setOpen] = useState(false)
  // Filtering starts when the user types, so reopening a filled field shows the whole list.
  const [typed, setTyped] = useState(false)
  const [active, setActive] = useState(0)
  const id = useId()

  const query = typed ? plain(value) : ''
  const byCode = options.filter((o) => plain(o.value).startsWith(query))
  const matches = query
    ? [...byCode, ...options.filter((o) => !byCode.includes(o) && plain(o.label).includes(query))]
    : options

  useEffect(() => {
    if (open) document.getElementById(`${id}-${active}`)?.scrollIntoView({ block: 'nearest' })
  }, [open, active, id])

  function show() {
    setTyped(false)
    setActive(Math.max(0, options.findIndex((o) => o.value === value)))
    setOpen(true)
  }

  function pick(option: ComboOption) {
    onChange(option.value)
    setOpen(false)
  }

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!open) return show()
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((i) => Math.min(matches.length - 1, Math.max(0, i + step)))
    } else if (e.key === 'Enter' && open && matches[active]) {
      e.preventDefault()
      pick(matches[active])
    } else if (e.key === 'Escape' && open) {
      e.preventDefault()
      setOpen(false)
    }
  }

  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="combo">
        <input
          id={id}
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-activedescendant={open && matches[active] ? `${id}-${active}` : undefined}
          aria-autocomplete="list"
          value={value}
          placeholder={placeholder}
          maxLength={maxLength}
          required
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            onChange(e.target.value)
            setTyped(true)
            setActive(0)
            if (document.activeElement === e.target) setOpen(true)
          }}
          onClick={() => !open && show()}
          onKeyDown={onKeyDown}
          onBlur={() => setOpen(false)}
        />
        <button
          type="button"
          className="combo-toggle"
          tabIndex={-1}
          aria-label={`${label}, abrir lista`}
          onMouseDown={(e) => e.preventDefault()}
          onClick={(e) => {
            if (open) return setOpen(false)
            ;(e.currentTarget.previousElementSibling as HTMLInputElement).focus()
            show()
          }}
        >
          <svg viewBox="0 0 12 8" width="11" height="8" aria-hidden="true">
            <path d="M1 1.5 6 6.5 11 1.5" fill="none" stroke="currentColor" strokeWidth="1.6" />
          </svg>
        </button>
        {open && (
          // Keeping the focus in the input: a click or a drag of the scrollbar must not close the list.
          <ul className="combo-pop" id={`${id}-list`} role="listbox" onMouseDown={(e) => e.preventDefault()}>
            {matches.map((o, i) => (
              <li
                key={o.value}
                id={`${id}-${i}`}
                role="option"
                aria-selected={o.value === value}
                className={i === active ? 'active' : undefined}
                onMouseMove={() => setActive(i)}
                onClick={() => pick(o)}
              >
                <strong>{o.value}</strong>
                <span>{o.label}</span>
                {o.detail && <small>{o.detail}</small>}
              </li>
            ))}
            {matches.length === 0 && <li className="none">{emptyText}</li>}
          </ul>
        )}
      </div>
      {children}
    </div>
  )
}
