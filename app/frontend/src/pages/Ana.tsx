import { useState } from 'react'
import { api } from '../api'
import { ReportAlerts } from '../components/ReportAlerts'
import { ReportTable } from '../components/ReportTable'
import { ReservationTable } from '../components/ReservationTable'
import { Timeline } from '../components/Timeline'
import { errorMessage, useLoad, usePlan } from '../hooks'
import type { Report, ReportDecision } from '../types'

// How often the page asks for new reports.
const REPORT_POLL_MS = 5000

export function Ana() {
  const plan = usePlan()
  const reports = useLoad(() => api.listReports(), REPORT_POLL_MS)
  const [error, setError] = useState<string | null>(null)
  const [removing, setRemoving] = useState<string | null>(null)
  const [deciding, setDeciding] = useState<string | null>(null)

  async function decide(report: Report, decision: ReportDecision) {
    const question =
      decision === 'removed'
        ? `Remover a alocação da aeronave ${report.registration}? O despachante será avisado.`
        : `Manter a alocação da aeronave ${report.registration}? O reporte fica fechado.`
    if (!window.confirm(question)) return
    setDeciding(report.id)
    setError(null)
    try {
      await api.decideReport(report.id, decision)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setDeciding(null)
      reports.reload()
      plan.reload()
    }
  }

  async function remove(id: string, label: string) {
    if (!window.confirm(`Remover a alocação da aeronave ${label}? O despachante será avisado.`)) return
    setRemoving(id)
    setError(null)
    try {
      await api.removeReservation(id)
      plan.reload()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setRemoving(null)
    }
  }

  return (
    <>
      <div className="page-head">
        <h1>Revisão do plano</h1>
        <p>
          A ANA pode remover alocações, não pode reorganizá-las. O despachante recebe um aviso com o contacto da ANA.
        </p>
      </div>

      <div className="stack">
        {reports.data && (
          <ReportAlerts
            reports={reports.data}
            stands={plan.data?.stands ?? []}
            busyId={deciding}
            onDecide={(r, d) => void decide(r, d)}
          />
        )}
        {error && (
          <p className="msg error" role="alert">
            {error}
          </p>
        )}
        {plan.error && (
          <p className="msg error" role="alert">
            {plan.error}
          </p>
        )}

        {plan.data && (
          <>
            <Timeline stands={plan.data.stands} aircraft={plan.data.aircraft} reservations={plan.data.reservations} />
            <ReservationTable
              title="Alocações"
              reservations={plan.data.reservations}
              stands={plan.data.stands}
              aircraft={plan.data.aircraft}
              empty="Não há alocações."
              showRequester
              action={(r) => (
                <button
                  type="button"
                  className="danger small"
                  disabled={removing === r.id}
                  onClick={() => void remove(r.id, r.registration)}
                >
                  Remover
                </button>
              )}
            />
          </>
        )}

        <ReportTable title="Reportes do controlador" reports={reports.data ?? []} stands={plan.data?.stands ?? []} />
      </div>
    </>
  )
}
