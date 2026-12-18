import { useEffect } from 'react'
import { formatDateTime } from '../format'
import type { Report, ReportDecision, Stand } from '../types'

interface Props {
  reports: Report[]
  stands: Stand[]
  /** The report being decided right now, so its buttons are disabled. */
  busyId: string | null
  onDecide(report: Report, decision: ReportDecision): void
}

/**
 * Controller reports ANA has not decided yet. Each one stays here until an operator removes the
 * allocation or keeps it; the decision is stored in the database, so every ANA operator sees the
 * same list and the controller sees the outcome.
 */
export function ReportAlerts({ reports, stands, busyId, onDecide }: Props) {
  const pending = reports.filter((r) => !r.decision).sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))

  useEffect(() => {
    const base = document.title.replace(/^\(\d+\) /, '')
    document.title = pending.length > 0 ? `(${pending.length}) ${base}` : base
    return () => {
      document.title = base
    }
  }, [pending.length])

  if (pending.length === 0) return null
  const standName = (id: string) => stands.find((s) => s.id === id)?.name ?? id

  return (
    <section className="panel alert" role="alert" aria-live="assertive">
      <div className="panel-head">
        <h2>{pending.length === 1 ? '1 reporte por tratar' : `${pending.length} reportes por tratar`}</h2>
      </div>
      <div className="table-scroll">
        <table className="data">
          <thead>
            <tr>
              <th>Matrícula</th>
              <th>Aeronave</th>
              <th>Stand</th>
              <th>Descrição</th>
              <th>Reportado por</th>
              <th>Decisão</th>
            </tr>
          </thead>
          <tbody>
            {pending.map((r) => (
              <tr key={r.id}>
                <td className="num">
                  <strong>{r.registration}</strong>
                </td>
                <td>{r.aircraftType}</td>
                <td>{standName(r.standId)}</td>
                <td>{r.text}</td>
                <td>
                  {r.author}
                  <br />
                  <span className="muted">{formatDateTime(r.createdAt)}</span>
                </td>
                <td>
                  <div className="row-actions">
                    <button
                      type="button"
                      className="danger small"
                      disabled={busyId === r.id}
                      onClick={() => onDecide(r, 'removed')}
                    >
                      Remover alocação
                    </button>
                    <button type="button" className="small" disabled={busyId === r.id} onClick={() => onDecide(r, 'kept')}>
                      Manter
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
