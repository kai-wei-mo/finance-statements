import { getJson, money } from './api'
import { Fragment, useEffect, useMemo, useState } from 'react'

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

export function BenefitsPanel() {
  const [data, setData] = useState<BenefitsReport | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [openId, setOpenId] = useState<string | null>(null)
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

      <div className="card-head" style={{ marginBottom: '0.5rem' }}>
        <h3>Cards</h3>
        <select value={cardId} onChange={(e) => setCardId(e.target.value)}>
          <option value="all">All cards</option>
          {data.cards.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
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
            <div key={b.id} className="benefit-block">
              <div className="benefit-title-row">
                <div>
                  <h4>
                    {b.name}{' '}
                    <span className="muted">
                      {money(b.cap)}/{b.cadence}
                      {b.annual_cap != null ? ` · ${money(b.annual_cap)}/yr` : ''}
                    </span>
                  </h4>
                  <p className="hint">{b.notes}</p>
                </div>
                <div className="benefit-head-right">
                  <Bar used={b.totals.used} cap={b.totals.cap} />
                  <span className="muted">
                    {b.totals.hit} hit · {b.totals.partial} partial · {b.totals.missed} missed
                  </span>
                </div>
              </div>

              <div className="table-wrap">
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
                  <tbody>
                    {[...b.periods]
                      .sort((a, c) => (a.start < c.start ? 1 : a.start > c.start ? -1 : 0))
                      .map((p) => {
                      const id = `${b.id}:${p.id}`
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
                              {p.confidence !== 'posted' ? (
                                <small className="muted"> {p.confidence}</small>
                              ) : null}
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
            </div>
          ))}
        </section>
      ))}
    </div>
  )
}
