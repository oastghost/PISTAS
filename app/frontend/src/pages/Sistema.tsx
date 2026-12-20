import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { api } from '../api'
import { errorMessage } from '../hooks'
import type { NodeStatus, SystemStatus, SystemTier } from '../types'

const POLL_MS = 5000

const STATUS_LABEL: Record<NodeStatus, string> = {
  up: 'a funcionar',
  readonly: 'só leitura',
  down: 'em baixo',
  unknown: 'sem informação',
}

const TIER_ROLE: Record<SystemTier['key'], string> = {
  entrance: 'O endereço único: termina o HTTPS e escolhe um frontend que responda',
  frontend: 'Serve a página e passa a API aos balanceadores',
  gateway: 'Reparte a API pelos backends e limita os logins',
  backend: 'Regras de reserva e IA (CSP)',
  database: 'Replicação síncrona, quórum de 2 em 3. Sem quórum, um nó sozinho serve só leituras',
}

/**
 * Asks again 5 s after each answer, not every 5 s: with a node down the check can take a few
 * seconds (Docker's DNS is slow to say a stopped container's name is gone), and a fixed timer
 * would drop answers that arrive late.
 */
function useSystemStatus() {
  const [data, setData] = useState<SystemStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [round, setRound] = useState(0)
  const next = useCallback(() => {
    setLoading(true)
    setRound((n) => n + 1)
  }, [])

  useEffect(() => {
    let cancelled = false
    let timer: number | undefined
    api.systemStatus().then(
      (value) => {
        if (cancelled) return
        setData(value)
        setError(null)
      },
      (e: unknown) => {
        if (!cancelled) setError(errorMessage(e))
      },
    ).finally(() => {
      if (cancelled) return
      setLoading(false)
      timer = window.setTimeout(next, POLL_MS)
    })
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [round, next])

  return { data, error, loading, reload: next }
}

/**
 * Supervisor only. Asks a backend which nodes the request went through and whether each node of
 * each tier answers, and draws it: the route of this request is the dashed line.
 */
export function Sistema() {
  const status = useSystemStatus()
  const tiers = status.data?.tiers ?? []
  const down = tiers.flatMap((t) => t.nodes.filter((n) => n.status === 'down').map((n) => n.name))
  const readOnly = status.data?.readOnly ?? false
  const health = !status.data ? '' : down.length ? 'bad' : readOnly ? 'warn' : 'ok'
  const path = tiers.map((t) => t.path).filter((p): p is string => !!p)

  const diagram = useRef<HTMLDivElement>(null)
  const [route, setRoute] = useState<{ points: string; width: number; height: number } | null>(null)

  // The dashed line joins the centres of "Tu" and of the node marked in each tier.
  useLayoutEffect(() => {
    const box = diagram.current
    if (!box) return
    const draw = () => {
      const origin = box.getBoundingClientRect()
      const centres = [...box.querySelectorAll<HTMLElement>('[data-route]')].map((el) => {
        const r = el.getBoundingClientRect()
        return `${r.left - origin.left + r.width / 2},${r.top - origin.top + r.height / 2}`
      })
      setRoute(centres.length > 1 ? { points: centres.join(' '), width: origin.width, height: origin.height } : null)
    }
    draw()
    const observer = new ResizeObserver(draw)
    observer.observe(box)
    return () => observer.disconnect()
  }, [status.data])

  return (
    <>
      <div className="page-head">
        <h1>Sistema</h1>
        <p>Por onde passa a sua ligação e o estado de cada nó. Atualiza a cada 5 segundos.</p>
      </div>

      <div className="stack">
        {status.error && (
          <p className="msg error" role="alert">
            {status.error}
          </p>
        )}

        <div className="sys-cards">
          <section className="sys-card">
            <span className="sys-card-label">A sua ligação</span>
            <strong className="sys-route">{path.length ? path.join(' → ') : '…'}</strong>
            <span className="muted">Entrada, frontend, balanceador, backend e nó da base de dados deste pedido</span>
          </section>
          <section className={`sys-card ${health}`} aria-live="polite">
            <span className="sys-card-label">Estado do sistema</span>
            <strong>
              {!status.data
                ? 'A verificar…'
                : readOnly
                  ? 'Só consulta, sem quórum'
                  : down.length
                    ? `${down.length} nó(s) em baixo`
                    : 'Tudo a funcionar'}
            </strong>
            <span className="muted">
              {readOnly
                ? `Leituras a partir de ${path[path.length - 1] ?? 'um só nó'}; gravações recusadas. ${down.length ? `Em baixo: ${down.join(', ')}` : ''}`
                : down.length
                  ? down.join(', ')
                  : 'Todos os nós responderam'}
            </span>
          </section>
          <section className="sys-card">
            <span className="sys-card-label">Última verificação</span>
            <strong>{status.data ? new Date(status.data.checkedAt).toLocaleTimeString('pt-PT') : '…'}</strong>
            <span>
              <button type="button" className="small" onClick={status.reload} disabled={status.loading}>
                {status.loading ? 'A verificar…' : 'Verificar agora'}
              </button>
            </span>
          </section>
        </div>

        <section className="panel">
          <div className="panel-head">
            <h2>Arquitetura</h2>
            <ul className="sys-legend" aria-label="Legenda">
              <li>
                <span className="dot up" /> a funcionar
              </li>
              <li>
                <span className="dot readonly" /> só leitura
              </li>
              <li>
                <span className="dot down" /> em baixo
              </li>
              <li>
                <span className="dot unknown" /> sem informação
              </li>
              <li>
                <span className="dash" /> a sua ligação
              </li>
            </ul>
          </div>
          <div className="sys-diagram" ref={diagram}>
            {route && (
              <svg className="sys-route-line" width={route.width} height={route.height} aria-hidden="true">
                <polyline points={route.points} />
              </svg>
            )}
            <div className="sys-tier sys-you">
              <div className="sys-node here" data-route>
                <span className="dot up" />
                <span>
                  <strong>Tu</strong>
                  <small>browser</small>
                </span>
              </div>
            </div>
            {tiers.map((tier) => (
              <div key={tier.key} className="sys-tier">
                <div className="sys-tier-head">
                  <strong>{tier.label}</strong>
                  <span className="muted">{TIER_ROLE[tier.key]}</span>
                </div>
                <div className="sys-nodes">
                  {tier.nodes.map((node) => {
                    const here = node.name === tier.path
                    return (
                      <div
                        key={node.name}
                        className={`sys-node ${node.status}${here ? ' here' : ''}`}
                        data-route={here ? '' : undefined}
                        title={`${node.name}: ${STATUS_LABEL[node.status]}${node.detail ? ` (${node.detail})` : ''}`}
                      >
                        {here && <span className="sys-here">está aqui</span>}
                        <span className={`dot ${node.status}`} aria-label={STATUS_LABEL[node.status]} />
                        <span>
                          <strong>{node.name}</strong>
                          <small>{node.detail ?? STATUS_LABEL[node.status]}</small>
                        </span>
                      </div>
                    )
                  })}
                </div>
              </div>
            ))}
            {status.loading && !status.data && <p className="empty">A verificar os nós…</p>}
          </div>
        </section>
      </div>
    </>
  )
}
