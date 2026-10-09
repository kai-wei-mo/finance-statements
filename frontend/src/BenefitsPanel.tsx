import { getJson, money } from './api'
import { Fragment, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

type Status = 'hit' | 'partial' | 'missed' | 'in_progress'

interface MatchRow {
  date: string
  amount: number
  description: string
  kind: string
}

interface PeriodRow {
  id: string
  label: string
  start: string
  end: string
  cadence: string
  cap: number
  used: number
  eligible_spend: number
  posted_credits: number
  status: Status
  confidence: string
  open: boolean
  note: string
  matches: MatchRow[]
}

interface BenefitRow {
  id: string
  name: string
  cadence: string
  cap: number
  annual_cap: number | null
  detection: string
  used_mode: string
  notes: string
  sources: string[]
  totals: { used: number; cap: number; hit: number; partial: number; missed: number; periods: number }
  periods: PeriodRow[]
}

interface CardRow {
  id: string
  name: string
  annual_fee: number
  recurring_annual_value: number
  notes: string
  anniversary: string | null
  coverage_start: string
  coverage_end: string
  totals: { used: number; cap: number }
  benefits: BenefitRow[]
}

interface BenefitsReport {
  as_of: string
  facts_checked: string
  warnings: string[]
  cards: CardRow[]
  summary: { used: number; cap: number }
}

function statusLabel(s: Status): string {
  return { hit: 'Hit', partial: 'Partial', missed: 'Missed', in_progress: 'Open' }[s]
}

function Bar({ used, cap }: { used: number; cap: number }) {
  const pct = cap > 0 ? Math.max(0, Math.min(100, (used / cap) * 100)) : 0
  return (
    <div className="benefit-bar" title={`${money(used)} / ${money(cap)}`}>
      <div className="benefit-bar-fill" style={{ width: `${pct}%` }} />
    </div>
  )
}

function PeriodTable({
  benefitId,
  periods,
  expanded,
}: {
  benefitId: string
  periods: PeriodRow[]
  expanded: boolean
}) {
  const [openId, setOpenId] = useState<string | null>(null)
  const [limit, setLimit] = useState<number | null>(null)
  const bodyRef = useRef<HTMLTableSectionElement>(null)
  const sorted = useMemo(
    () => [...periods].sort((a, c) => (a.start < c.start ? 1 : a.start > c.start ? -1 : 0)),
    [periods],
  )
  const clipped = sorted.length > 3

  useLayoutEffect(() => {
    if (!clipped || expanded) return
    const body = bodyRef.current
    if (!body) return
    const rows = Array.from(body.children).filter(
      (el): el is HTMLTableRowElement => el instanceof HTMLTableRowElement && !el.classList.contains('benefit-detail'),
    )
    const head = body.parentElement?.querySelector('thead')
    const headH = head?.getBoundingClientRect().height ?? 0
    const height = rows.slice(0, 3).reduce((sum, row) => sum + row.getBoundingClientRect().height, headH)
    if (height > 0) setLimit(Math.ceil(height))
  }, [clipped, expanded, sorted])

  return (
    <>
      <div
        className={`table-wrap period-window${expanded ? ' expanded' : ''}`}
        style={clipped && !expanded ? { maxHeight: limit ?? 168 } : undefined}
      >
        <table>
          <thead>
            <tr>
              <th>Period</th>
              <th>Used / cap</th>
              <th></th>
              <th>Status</th>
              <th>Eligible spend</th>
            </tr>
          </thead>
          <tbody ref={bodyRef}>
            {sorted.map((p) => {
              const id = `${benefitId}:${p.id}`
              const open = openId === id
              return (
                <Fragment key={id}>
                  <tr
                    className={p.matches.length ? 'clickable' : ''}
                    onClick={() => p.matches.length && setOpenId(open ? null : id)}
                  >
                    <td>{p.label}</td>
                    <td>
                      {money(p.used)} / {money(p.cap)}
                      {p.confidence !== 'posted' ? <small className="muted"> {p.confidence}</small> : null}
                    </td>
                    <td>
                      <Bar used={p.used} cap={p.cap} />
                    </td>
                    <td className={`status-text status-${p.status}`}>{statusLabel(p.status)}</td>
                    <td>{p.eligible_spend ? money(p.eligible_spend) : '—'}</td>
                  </tr>
                  {open && (
                    <tr className="benefit-detail">
                      <td colSpan={5}>
                        {p.note && <p className="hint">{p.note}</p>}
                        <ul className="match-list">
                          {p.matches.map((m, i) => (
                            <li key={`${m.date}-${m.description}-${i}`}>
                              {m.date} · {m.kind} · {money(m.amount)} · {m.description}
                            </li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </>
  )
}

function BenefitBlock({ benefit }: { benefit: BenefitRow }) {
  const [expanded, setExpanded] = useState(false)
  const clipped = benefit.periods.length > 3
  return (
    <div className="benefit-block">
      <div className="benefit-title-row">
        <div>
          <h4>
            {benefit.name}{' '}
            <span className="muted">
              {money(benefit.cap)}/{benefit.cadence}
              {benefit.annual_cap != null ? ` · ${money(benefit.annual_cap)}/yr` : ''}
            </span>
          </h4>
          <p className="hint">{benefit.notes}</p>
        </div>
        <div className="benefit-head-right">
          <Bar used={benefit.totals.used} cap={benefit.totals.cap} />
          <span className="muted">
            {benefit.totals.hit} hit · {benefit.totals.partial} partial · {benefit.totals.missed} missed
          </span>
        </div>
      </div>
      {clipped && (
        <div className="period-tools">
          <button
            type="button"
            className="text-toggle"
            aria-expanded={expanded}
            onClick={() => setExpanded((v) => !v)}
          >
            {expanded ? 'Collapse' : 'Show all'}
          </button>
        </div>
      )}
      <PeriodTable benefitId={benefit.id} periods={benefit.periods} expanded={expanded} />
    </div>
  )
}

export function BenefitsPanel() {
  const [data, setData] = useState<BenefitsReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [cardId, setCardId] = useState<string>('all')

  useEffect(() => {
    getJson<BenefitsReport>('/api/benefits?v=5')
      .then(setData)
      .catch((e) => setError(String(e)))
  }, [])

  const cards = useMemo(() => {
    if (!data) return []
    if (cardId === 'all') return data.cards
    return data.cards.filter((c) => c.id === cardId)
  }, [data, cardId])

  if (error) {
    return (
      <div className="card wide">
        <h3>Benefits</h3>
        <p className="muted">{error}</p>
      </div>
    )
  }
  if (!data) {
    return (
      <div className="card wide">
        <p className="muted">Loading benefit redemptions…</p>
      </div>
    )
  }

  return (
    <div className="benefits">
      <div className="metrics">
        <div className="metric">
          <span>Captured</span>
          <strong>
            {money(data.summary.used)} / {money(data.summary.cap)}
          </strong>
          <small>across tracked windows</small>
        </div>
        <div className="metric">
          <span>Issuer facts</span>
          <strong>{data.facts_checked}</strong>
          <small>as of {data.as_of}</small>
        </div>
      </div>

      {data.warnings.length > 0 && (
        <p className="hint">
          {data.warnings.map((w) => (
            <span key={w}>
              {w}
              <br />
            </span>
          ))}
        </p>
      )}

      <div className="seg" role="tablist" aria-label="Cards">
        <button type="button" className={cardId === 'all' ? 'active' : ''} aria-pressed={cardId === 'all'} onClick={() => setCardId('all')}>
          All cards
        </button>
        {data.cards.map((c) => (
          <button
            key={c.id}
            type="button"
            className={cardId === c.id ? 'active' : ''}
            aria-pressed={cardId === c.id}
            onClick={() => setCardId(c.id)}
          >
            {c.name}
          </button>
        ))}
      </div>

      {cards.map((card) => (
        <section key={card.id} className="card wide benefit-card">
          <div className="card-head">
            <div>
              <h3>{card.name}</h3>
              <p className="muted">
                Annual fee {money(card.annual_fee)} · recurring credits {money(card.recurring_annual_value)}
                /yr
                {card.anniversary ? ` · anniversary ${card.anniversary}` : ''}
              </p>
            </div>
            <div className="benefit-head-right">
              <Bar used={card.totals.used} cap={card.totals.cap} />
              <strong>
                {money(card.totals.used)} / {money(card.totals.cap)}
              </strong>
            </div>
          </div>
          <p className="hint">{card.notes}</p>

          {card.benefits.map((b) => (
          <BenefitBlock key={b.id} benefit={b} />
          ))}
        </section>
      ))}
    </div>
  )
}
