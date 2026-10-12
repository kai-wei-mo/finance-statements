import Plot from 'react-plotly.js'
import {
  buildQuery,
  getJson,
  money,
  pct,
  type CategoryRow,
  type CategoryTrends,
  type FilterState,
  type MerchantRow,
  type Meta,
  type Mom,
  type Summary,
  type TimePoint,
  type TxRow,
} from './api'
import { useEffect, useMemo, useState, type ReactNode } from 'react'

function mean(xs: number[]): number {
  if (!xs.length) return 0
  return xs.reduce((a, b) => a + b, 0) / xs.length
}

function median(xs: number[]): number {
  if (!xs.length) return 0
  const sorted = [...xs].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 0 ? (sorted[mid - 1] + sorted[mid]) / 2 : sorted[mid]
}

function linearFit(xs: number[], ys: number[]): { slope: number; intercept: number } | null {
  const n = xs.length
  if (n < 2) return null
  const mx = mean(xs)
  const my = mean(ys)
  let num = 0
  let den = 0
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - mx
    num += dx * (ys[i] - my)
    den += dx * dx
  }
  if (den === 0) return null
  const slope = num / den
  return { slope, intercept: my - slope * mx }
}

function useIsNarrow(maxWidth = 720): boolean {
  const [narrow, setNarrow] = useState(
    () => typeof window !== 'undefined' && window.matchMedia(`(max-width: ${maxWidth}px)`).matches,
  )
  useEffect(() => {
    const mq = window.matchMedia(`(max-width: ${maxWidth}px)`)
    const onChange = () => setNarrow(mq.matches)
    onChange()
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [maxWidth])
  return narrow
}

function useQueryData<T>(path: string, deps: unknown[]): T | null {
  const [data, setData] = useState<T | null>(null)
  useEffect(() => {
    if (!path) {
      setData(null)
      return
    }
    let cancelled = false
    setData(null)
    getJson<T>(path)
      .then((d) => {
        if (!cancelled) setData(d)
      })
      .catch((err) => {
        console.error(err)
        if (!cancelled) setData(null)
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  return data
}

const PALETTE = ['#1e4d3a', '#3d6b58', '#8a5a12', '#a33b24', '#3d4f6f', '#6b5344', '#2f6f6a']

const plotFont = { family: 'IBM Plex Sans, system-ui, sans-serif', color: '#6e675f', size: 12 }

function prettyPeriod(value: string | null): string {
  if (!value) return '—'
  const match = /^(\d{4})-(\d{2})/.exec(value)
  if (!match) return value
  const d = new Date(Number(match[1]), Number(match[2]) - 1, 1)
  return d.toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
}

function Metrics({ filters }: { filters: FilterState }) {
  const q = buildQuery(filters)
  const summary = useQueryData<Summary>(`/api/summary${q}`, [q])
  const mom = useQueryData<Mom>(`/api/mom${q}`, [q])
  if (!summary) return <div className="card empty">Loading…</div>
  const momReady = Boolean(mom?.prior_month)
  return (
    <div className="metrics">
      <div className="metric">
        <span>Spend</span>
        <strong>{money(summary.total_spend)}</strong>
      </div>
      <div className="metric">
        <span>Transactions</span>
        <strong>{summary.transaction_count.toLocaleString()}</strong>
      </div>
      <div className="metric">
        <span>Payroll</span>
        <strong>{money(summary.payroll_income)}</strong>
      </div>
      <div className="metric">
        <span>PnL</span>
        <strong className={summary.pnl >= 0 ? 'up' : 'down'}>{money(summary.pnl)}</strong>
      </div>
      <div className="metric">
        <span>Vs prior month</span>
        {momReady && mom ? (
          <>
            <strong className={(mom.delta ?? 0) > 0 ? 'down' : (mom.delta ?? 0) < 0 ? 'up' : ''}>
              {money(mom.delta)} ({pct(mom.delta_pct)})
            </strong>
            <small>
              {prettyPeriod(mom.prior_month)} → {prettyPeriod(mom.current_month)}
            </small>
          </>
        ) : (
          <>
            <strong>—</strong>
            <small>Needs two months in range</small>
          </>
        )}
      </div>
    </div>
  )
}

function CategoryList({
  filters,
  onPick,
}: {
  filters: FilterState
  onPick: (category: string) => void
}) {
  const q = buildQuery(filters)
  const data = useQueryData<{ rows: CategoryRow[] }>(`/api/by-category${q}`, [q])
  const rows = data?.rows ?? []
  const max = rows.reduce((m, r) => Math.max(m, r.amount), 0)
  const sole =
    filters.mode === 'include' && filters.selectedCategories.length === 1
      ? filters.selectedCategories[0]
      : null
  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">Where it went</h2>
      </div>
      {!data ? (
        <p className="empty">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="empty">Nothing in this range.</p>
      ) : (
        <div className="rank-list">
          {rows.map((row) => (
            <button
              key={row.category}
              type="button"
              className={`rank-row${sole === row.category ? ' active' : ''}`}
              onClick={() => onPick(row.category)}
            >
              <span className="rank-name">{row.category}</span>
              <span className="rank-track" aria-hidden="true">
                <span className="rank-fill" style={{ width: `${max ? (row.amount / max) * 100 : 0}%` }} />
              </span>
              <span className="rank-val">{money(row.amount)}</span>
            </button>
          ))}
        </div>
      )}
    </section>
  )
}

type SeriesMode = 'month' | 'stack' | 'cumulative' | 'pace' | 'pnl'

function TimeChart({ filters }: { filters: FilterState }) {
  const singleMonth = filters.month !== 'All months'
  const [series, setSeries] = useState<SeriesMode>(singleMonth ? 'pace' : 'month')
  const [pace, setPace] = useState<'D' | 'W'>('D')
  const narrow = useIsNarrow()

  useEffect(() => {
    setSeries(singleMonth ? 'pace' : 'month')
  }, [singleMonth])

  const monthQ = buildQuery(filters, { bucket: 'M' })
  const months = useQueryData<{ points: TimePoint[] }>(series === 'month' ? `/api/by-time${monthQ}` : '', [series, monthQ])
  const cumQ = buildQuery(filters, { bucket: 'D' })
  const cumulative = useQueryData<{ points: TimePoint[] }>(series === 'cumulative' ? `/api/by-time${cumQ}` : '', [series, cumQ])
  const paceQ = buildQuery(filters, { bucket: pace, rolling: pace === 'D' ? '7,30' : undefined })
  const paceData = useQueryData<{ points: TimePoint[] }>(series === 'pace' ? `/api/by-time${paceQ}` : '', [series, paceQ])
  const rangeFilters = { ...filters, month: 'All months' }
  const stackQ = buildQuery(rangeFilters)
  const stack = useQueryData<{ months: string[]; categories: string[]; series: Record<string, number[]> }>(
    series === 'stack' ? `/api/overall/category-stack${stackQ}` : '',
    [series, stackQ],
  )
  const pnl = useQueryData<{ rows: { week: string; cumulative_pnl: number }[] }>(
    series === 'pnl' ? `/api/overall/weekly-pnl${stackQ}` : '',
    [series, stackQ],
  )

  const monthPoints = months?.points ?? []
  const monthStats = useMemo(() => {
    const amounts = monthPoints.map((p) => p.amount)
    return { avg: mean(amounts), median: median(amounts) }
  }, [monthPoints])
  const cumPoints = cumulative?.points ?? []
  const cumFit = useMemo(() => {
    if (cumPoints.length < 2) return null
    const xs = cumPoints.map((p) => new Date(p.date + 'T00:00:00').getTime() / 86_400_000)
    const ys = cumPoints.map((p) => p.cumulative)
    const fit = linearFit(xs, ys)
    if (!fit) return null
    return {
      y: xs.map((x) => fit.intercept + fit.slope * x),
      slopePerMonth: fit.slope * (365.25 / 12),
    }
  }, [cumPoints])

  const collapsed = useMemo(() => {
    if (!stack) return null
    const ranked = stack.categories
      .map((c) => ({ c, t: (stack.series[c] ?? []).reduce((a, b) => a + b, 0) }))
      .sort((a, b) => b.t - a.t)
    const keep = ranked.slice(0, 6)
    const rest = ranked.slice(6)
    const seriesMap: Record<string, number[]> = {}
    for (const item of keep) seriesMap[item.c] = stack.series[item.c]
    if (rest.length) {
      const other = Array(stack.months.length).fill(0) as number[]
      for (const item of rest) {
        stack.series[item.c].forEach((v, i) => {
          other[i] += v
        })
      }
      seriesMap.Other = other
    }
    return { months: stack.months, categories: Object.keys(seriesMap), series: seriesMap }
  }, [stack])

  const height = narrow ? 280 : 340
  const layoutBase = {
    height,
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: plotFont,
    margin: { l: 52, r: 16, t: 8, b: series === 'stack' ? 88 : 48 },
  }

  let plot: ReactNode = null
  if (series === 'month') {
    plot = months ? (
      <Plot
        data={[
          {
            type: 'bar',
            x: monthPoints.map((p) => p.date),
            y: monthPoints.map((p) => p.amount),
            marker: { color: '#1e4d3a' },
            hovertemplate: '%{x}<br>$%{y:,.0f}<extra></extra>',
            showlegend: false,
          },
          {
            type: 'scatter',
            name: 'Average',
            mode: 'lines',
            x: monthPoints.map((p) => p.date),
            y: monthPoints.map(() => monthStats.avg),
            line: { color: 'rgba(28,25,22,0.45)', width: 1.5, dash: 'dot' },
            hovertemplate: 'Average $%{y:,.0f}<extra></extra>',
          },
          {
            type: 'scatter',
            name: 'Median',
            mode: 'lines',
            x: monthPoints.map((p) => p.date),
            y: monthPoints.map(() => monthStats.median),
            line: { color: '#8a5a12', width: 1.5, dash: 'dash' },
            hovertemplate: 'Median $%{y:,.0f}<extra></extra>',
          },
        ]}
        layout={{
          ...layoutBase,
          margin: { l: 52, r: 16, t: 8, b: 72 },
          xaxis: { tickangle: -35 },
          yaxis: { tickformat: '$,.0f', rangemode: 'tozero' },
          legend: { orientation: 'h', y: -0.35 },
          showlegend: true,
        }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        style={{ width: '100%' }}
      />
    ) : (
      <p className="empty">Loading…</p>
    )
  } else if (series === 'stack') {
    plot = collapsed ? (
      <Plot
        data={collapsed.categories.map((cat, i) => ({
          type: 'bar' as const,
          name: cat,
          x: collapsed.months,
          y: collapsed.series[cat],
          marker: { color: PALETTE[i % PALETTE.length] },
          hovertemplate: `${cat}<br>$%{y:,.0f}<extra></extra>`,
        }))}
        layout={{
          ...layoutBase,
          barmode: 'stack',
          xaxis: { tickangle: -35 },
          yaxis: { tickformat: '$,.0f', rangemode: 'tozero' },
          legend: { orientation: 'h', y: -0.35 },
        }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        style={{ width: '100%' }}
      />
    ) : (
      <p className="empty">Loading…</p>
    )
  } else if (series === 'cumulative') {
    plot = cumulative ? (
      <Plot
        data={[
          {
            type: 'scatter',
            mode: 'lines',
            x: cumPoints.map((p) => p.date),
            y: cumPoints.map((p) => p.cumulative),
            line: { color: '#1e4d3a', width: 2 },
            hovertemplate: '%{x}<br>$%{y:,.0f}<extra></extra>',
          },
          ...(cumFit
            ? [
                {
                  type: 'scatter' as const,
                  mode: 'lines' as const,
                  x: cumPoints.map((p) => p.date),
                  y: cumFit.y,
                  line: { color: 'rgba(28,25,22,0.4)', width: 1.5, dash: 'dash' as const },
                  hovertemplate: 'Trend $%{y:,.0f}<extra></extra>',
                },
              ]
            : []),
        ]}
        layout={{ ...layoutBase, yaxis: { tickformat: '$,.0f' }, showlegend: false }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        style={{ width: '100%' }}
      />
    ) : (
      <p className="empty">Loading…</p>
    )
  } else if (series === 'pace') {
    const points = paceData?.points ?? []
    plot = paceData ? (
      <Plot
        data={[
          {
            type: 'bar',
            name: 'Spend',
            x: points.map((p) => p.date),
            y: points.map((p) => p.amount),
            marker: { color: '#1e4d3a' },
            hovertemplate: '%{x}<br>$%{y:,.0f}<extra></extra>',
          },
          ...(pace === 'D'
            ? [
                {
                  type: 'scatter' as const,
                  mode: 'lines' as const,
                  name: '7-day',
                  x: points.map((p) => p.date),
                  y: points.map((p) => p.rolling_7 ?? null),
                  line: { color: '#8a5a12', width: 1.5 },
                },
                {
                  type: 'scatter' as const,
                  mode: 'lines' as const,
                  name: '30-day',
                  x: points.map((p) => p.date),
                  y: points.map((p) => p.rolling_30 ?? null),
                  line: { color: '#a33b24', width: 1.5, dash: 'dot' as const },
                },
              ]
            : []),
        ]}
        layout={{
          ...layoutBase,
          yaxis: { tickformat: '$,.0f', rangemode: 'tozero' },
          legend: { orientation: 'h' as const, y: -0.2 },
          showlegend: pace === 'D',
        }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        style={{ width: '100%' }}
      />
    ) : (
      <p className="empty">Loading…</p>
    )
  } else {
    const rows = pnl?.rows ?? []
    plot = pnl ? (
      <Plot
        data={[
          {
            type: 'scatter',
            mode: 'lines',
            x: rows.map((r) => r.week),
            y: rows.map((r) => r.cumulative_pnl),
            line: { color: '#1e4d3a', width: 2 },
            hovertemplate: '%{x}<br>$%{y:,.0f}<extra></extra>',
          },
        ]}
        layout={{ ...layoutBase, yaxis: { tickformat: '$,.0f' }, showlegend: false }}
        config={{ displayModeBar: false, responsive: true }}
        useResizeHandler
        style={{ width: '100%' }}
      />
    ) : (
      <p className="empty">Loading…</p>
    )
  }

  const note =
    series === 'month' && monthPoints.length
      ? `avg ${money(monthStats.avg)} · median ${money(monthStats.median)}`
      : series === 'cumulative' && cumFit
        ? `${money(cumFit.slopePerMonth)} / month`
        : series === 'pnl'
          ? 'Payroll minus spend, by week'
          : null

  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">Over time</h2>
        <div className="row-actions">
          {series === 'pace' && (
            <div className="seg" role="group" aria-label="Pace bucket">
              <button type="button" className={pace === 'D' ? 'active' : ''} onClick={() => setPace('D')}>
                Day
              </button>
              <button type="button" className={pace === 'W' ? 'active' : ''} onClick={() => setPace('W')}>
                Week
              </button>
            </div>
          )}
          <div className="seg" role="group" aria-label="Chart">
            {(
              [
                ['month', 'Monthly'],
                ['stack', 'Mix'],
                ['cumulative', 'Total'],
                ['pace', 'Pace'],
                ['pnl', 'Cash'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id}
                type="button"
                className={series === id ? 'active' : ''}
                aria-pressed={series === id}
                onClick={() => setSeries(id)}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </div>
      {note && <p className="hint" style={{ marginBottom: '0.4rem' }}>{note}</p>}
      {plot}
    </section>
  )
}

function MerchantTable({
  filters,
  onPick,
}: {
  filters: FilterState
  onPick: (merchant: string) => void
}) {
  const q = buildQuery(filters, { limit: 40 })
  const data = useQueryData<{ rows: MerchantRow[] }>(`/api/by-merchant${q}`, [q])
  const [sort, setSort] = useState<'amount' | 'count' | 'avg'>('amount')
  const [expanded, setExpanded] = useState(false)
  const rows = data?.rows ?? []
  const sorted = [...rows].sort((a, b) => b[sort] - a[sort])
  const shown = expanded ? sorted : sorted.slice(0, 8)
  const max = shown.reduce((m, r) => Math.max(m, r.amount), 0)

  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">Merchants</h2>
        <select className="input" value={sort} onChange={(e) => setSort(e.target.value as typeof sort)} aria-label="Sort merchants">
          <option value="amount">By spend</option>
          <option value="count">By count</option>
          <option value="avg">By average</option>
        </select>
      </div>
      {!data ? (
        <p className="empty">Loading…</p>
      ) : shown.length === 0 ? (
        <p className="empty">Nothing in this range.</p>
      ) : (
        <>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Merchant</th>
                  <th className="num">Spend</th>
                  <th className="num">Count</th>
                  <th className="num">Avg</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((row) => (
                  <tr key={row.merchant} className="clickable" onClick={() => onPick(row.merchant)}>
                    <td className="merchant-cell">
                      {row.merchant}
                      <div className="rank-track" aria-hidden="true">
                        <div className="rank-fill" style={{ width: `${max ? (row.amount / max) * 100 : 0}%` }} />
                      </div>
                    </td>
                    <td className="num">{money(row.amount)}</td>
                    <td className="num">{row.count}</td>
                    <td className="num">{money(row.avg)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {sorted.length > 8 && (
            <button type="button" className="tool-btn" style={{ marginTop: '0.7rem' }} onClick={() => setExpanded((v) => !v)}>
              {expanded ? 'Show fewer' : `Show all ${sorted.length}`}
            </button>
          )}
        </>
      )}
    </section>
  )
}

function monthWindow(months: string[], focus: string, count: number): string[] {
  const idx = months.indexOf(focus)
  if (idx <= 0) return []
  return months.slice(Math.max(0, idx - count), idx)
}

function Trends({
  meta,
  filters,
  onPick,
}: {
  meta: Meta
  filters: FilterState
  onPick: (category: string) => void
}) {
  const months = meta.months
  const preferred =
    filters.month !== 'All months' && months.includes(filters.month) ? filters.month : (months[months.length - 1] ?? '')
  const [focus, setFocus] = useState(preferred)
  const [baseline, setBaseline] = useState<'3' | '6' | '1'>('3')

  useEffect(() => {
    if (preferred) setFocus(preferred)
  }, [preferred])

  const window = monthWindow(months, focus, baseline === '6' ? 6 : baseline === '1' ? 1 : 3)
  const q = buildQuery(
    { ...filters, month: 'All months', start: '', end: '' },
    { focus_month: focus || undefined, avg_window: window.join(',') },
  )
  const data = useQueryData<CategoryTrends>(focus ? `/api/category-trends${q}` : '', [q, focus])
  const baselineLabel = baseline === '1' ? 'Previous month' : baseline === '6' ? 'Prior 6 months' : 'Prior 3 months'

  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">What changed</h2>
        <div className="row-actions">
          <select className="input" value={focus} aria-label="Focus month" onChange={(e) => setFocus(e.target.value)}>
            {months.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
          <select
            className="input"
            value={baseline}
            aria-label="Baseline"
            onChange={(e) => setBaseline(e.target.value as typeof baseline)}
          >
            <option value="3">Prior 3 months</option>
            <option value="6">Prior 6 months</option>
            <option value="1">Previous month</option>
          </select>
        </div>
      </div>
      {!data ? (
        <p className="empty">Loading…</p>
      ) : data.rows.length === 0 ? (
        <p className="empty">Nothing to compare.</p>
      ) : (
        <>
          <p className="hint" style={{ marginBottom: '0.55rem' }}>
            {data.focus_month ?? focus} against {baselineLabel.toLowerCase()}
            {data.avg_window.length ? `: ${data.avg_window.join(', ')}` : ''}. Green is spending less.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Category</th>
                  <th className="num">{data.focus_month ?? 'Focus'}</th>
                  <th className="num">Baseline</th>
                  <th className="num">Change</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <tr key={row.category} className="clickable" onClick={() => onPick(row.category)}>
                    <td>{row.category}</td>
                    <td className="num">{money(row.current)}</td>
                    <td className="num">{row.avg === null ? '—' : money(row.avg)}</td>
                    <td className={`num ${row.direction_avg === 'up' ? 'down' : row.direction_avg === 'down' ? 'up' : ''}`}>
                      {row.vs_avg === null ? '—' : `${money(row.vs_avg)} (${pct(row.vs_avg_pct)})`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}

function Largest({ filters, onPick }: { filters: FilterState; onPick: (merchant: string) => void }) {
  const q = buildQuery(filters, { n: 8 })
  const data = useQueryData<{ rows: TxRow[] }>(`/api/largest-charges${q}`, [q])
  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">Largest charges</h2>
      </div>
      {!data ? (
        <p className="empty">Loading…</p>
      ) : data.rows.length === 0 ? (
        <p className="empty">Nothing in this range.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Description</th>
                <th>Category</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((row, i) => (
                <tr key={`${row.date}-${row.description}-${i}`} className="clickable" onClick={() => onPick(row.description)}>
                  <td>{row.date}</td>
                  <td>{row.description}</td>
                  <td>{row.category}</td>
                  <td className="num">{money(row.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}

export function SpendView({
  filters,
  meta,
  onChange,
}: {
  filters: FilterState
  meta: Meta
  onChange: (next: Partial<FilterState>) => void
}) {
  const pickCategory = (category: string) => {
    const already = filters.mode === 'include' && filters.selectedCategories.length === 1 && filters.selectedCategories[0] === category
    onChange({
      mode: 'include',
      selectedCategories: already ? [...meta.categories] : [category],
      merchant: null,
    })
  }
  const pickMerchant = (merchant: string) => {
    onChange({ merchant: filters.merchant === merchant ? null : merchant, q: '' })
  }

  return (
    <>
      <Metrics filters={filters} />
      <div className="split">
        <CategoryList filters={filters} onPick={pickCategory} />
        <TimeChart filters={filters} />
      </div>
      <div className="split">
        <MerchantTable filters={filters} onPick={pickMerchant} />
        <Trends meta={meta} filters={filters} onPick={pickCategory} />
      </div>
      <Largest filters={filters} onPick={pickMerchant} />
    </>
  )
}

export function Activity({ filters }: { filters: FilterState }) {
  const [sort, setSort] = useState('date')
  const [ascending, setAscending] = useState(false)
  const q = buildQuery(filters, { limit: 500, sort, ascending })
  const data = useQueryData<{ total: number; rows: TxRow[] }>(`/api/transactions${q}`, [q])
  const rows = data?.rows ?? []

  const exportCsv = () => {
    const header = 'date,description,category,amount\n'
    const body = rows
      .map((r) => `${r.date},"${r.description.replace(/"/g, '""')}",${r.category},${r.amount}`)
      .join('\n')
    const blob = new Blob([header + body], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'transactions.csv'
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <section className="card">
      <div className="section-head">
        <h2 className="kicker">Ledger {data ? `· ${data.total.toLocaleString()}` : ''}</h2>
        <div className="row-actions">
          <select className="input" value={sort} aria-label="Sort" onChange={(e) => setSort(e.target.value)}>
            <option value="date">Date</option>
            <option value="amount">Amount</option>
            <option value="category">Category</option>
            <option value="description">Description</option>
          </select>
          <button type="button" className="tool-btn" onClick={() => setAscending((v) => !v)}>
            {ascending ? 'Ascending' : 'Descending'}
          </button>
          <button type="button" className="tool-btn" onClick={exportCsv}>
            Export
          </button>
        </div>
      </div>
      {data && data.total > rows.length && (
        <p className="hint" style={{ marginBottom: '0.55rem' }}>
          Showing {rows.length.toLocaleString()} of {data.total.toLocaleString()}. Narrow the range to see the rest.
        </p>
      )}
      {!data ? (
        <p className="empty">Loading…</p>
      ) : rows.length === 0 ? (
        <p className="empty">Nothing in this range.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Description</th>
                <th>Category</th>
                <th className="num">Amount</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row, i) => (
                <tr key={`${row.date}-${row.description}-${i}`}>
                  <td>{row.date}</td>
                  <td>{row.description}</td>
                  <td>{row.category}</td>
                  <td className={`num${row.amount < 0 ? ' up' : ''}`}>{money(row.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
