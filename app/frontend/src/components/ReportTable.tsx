import { formatDateTime } from '../format'
import type { Report, Stand } from '../types'

interface Props {
  title: string
  reports: Report[]
  stands: Stand[]
}

/** Every report with ANA's decision. Shown to ANA (history) and to the controller (outcome). */
export function ReportTable({ title, reports, stands }: Props) {
  const standName = (id: string) => stands.find((s) => s.id === id)?.name ?? id
  const sorted = [...reports].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt))

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{title}</h2>
      </div>
      {sorted.length === 0 ? (
        <p className="empty">Sem reportes.</p>
      ) : (
        <div className="table-scroll">
          <table className="data">
            <thead>
              <tr>
                <th>Matrícula</th>
                <th>Stand</th>
                <th>Data</th>
                <th>Autor</th>
                <th>Descrição</th>
                <th>Decisão da ANA</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.id}>
                  <td className="num">{r.registration}</td>
                  <td>{standName(r.standId)}</td>
                  <td className="num">{formatDateTime(r.createdAt)}</td>
                  <td>{r.author}</td>
                  <td>{r.text}</td>
                  <td>
                    {r.decision === 'removed' && <span className="badge danger">Alocação removida</span>}
                    {r.decision === 'kept' && <span className="badge">Mantida</span>}
                    {!r.decision && <span className="badge warn">Por tratar</span>}
                    {r.decision && r.decidedAt && (
                      <>
                        <br />
                        <span className="muted">
                          {r.decidedBy}, {formatDateTime(r.decidedAt)}
                        </span>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
