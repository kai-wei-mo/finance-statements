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
import { useEffect, useMemo, useState } from 'react'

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

/** Ordinary least-squares fit of y on x. */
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

const DEFAULT_AVG_WINDOW = 3

/** Focus = latest (or sidebar month); avg = three months before focus. */
function defaultTrendSelection(months: string[], preferredFocus?: string) {
  if (!months.length) {
    return { focusMonth: '', avgWindow: [] as string[] }
  }
  const focusMonth =
    preferredFocus && preferredFocus !== 'All months' && months.includes(preferredFocus)
      ? preferredFocus
      : months[months.length - 1]
  const focusIdx = months.indexOf(focusMonth)
  const avgWindow = months.slice(Math.max(0, focusIdx - DEFAULT_AVG_WINDOW), focusIdx)
  return { focusMonth, avgWindow }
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

export function Metrics({ filters }: { filters: FilterState }) {
  const q = buildQuery(filters)
  const summary = useQueryData<Summary>(`/api/summary${q}`, [q])
  const mom = useQueryData<Mom>(`/api/mom${buildQuery({ ...filters, month: 'All months' })}`, [
    buildQuery({ ...filters, month: 'All months' }),
  ])
  if (!summary) return <div className="metrics">Loading…</div>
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
        <span>Payroll income</span>
        <strong>{money(summary.payroll_income)}</strong>
      </div>
      <div className="metric">
        <span>PnL</span>
        <strong className={summary.pnl >= 0 ? 'up' : 'down'}>{money(summary.pnl)}</strong>
      </div>
      {mom && (
        <div className="metric">
          <span>MoM spend</span>
          <strong className={(mom.delta ?? 0) > 0 ? 'down' : (mom.delta ?? 0) < 0 ? 'up' : ''}>
            {money(mom.delta)} ({pct(mom.delta_pct)})
          </strong>
          <small>
            {mom.prior_month ?? '—'} → {mom.current_month ?? '—'}
          </small>
        </div>
      )}
    </div>
  )
}

export function OverviewPanel({
  filters,
  onDrillCategory,
}: {
  filters: FilterState
  onDrillCategory: (category: string) => void
}) {
  const q = buildQuery(filters)
  const cats = useQueryData<{ rows: CategoryRow[] }>(`/api/by-category${q}`, [q])
  const timeQ = buildQuery(filters, { bucket: 'M' })
  const time = useQueryData<{ points: TimePoint[] }>(`/api/by-time${timeQ}`, [timeQ])
  const cumQ = buildQuery(filters, { bucket: 'D' })
  const cum = useQueryData<{ points: TimePoint[] }>(`/api/by-time${cumQ}`, [cumQ])

  const rows = cats?.rows ?? []
  const monthPoints = time?.points ?? []
  const monthStats = useMemo(() => {
    const amounts = (time?.points ?? []).map((p) => p.amount)
    return { avg: mean(amounts), median: median(amounts) }
  }, [time?.points])
  const cumPoints = cum?.points ?? []
  const cumFit = useMemo(() => {
    const points = cum?.points ?? []
    if (points.length < 2) return null
    const xs = points.map((p) => new Date(p.date + 'T00:00:00').getTime() / 86_400_000)
    const ys = points.map((p) => p.cumulative)
    const fit = linearFit(xs, ys)
    if (!fit) return null
    const daysPerMonth = 365.25 / 12
    return {
      y: xs.map((x) => fit.intercept + fit.slope * x),
      slopePerMonth: fit.slope * daysPerMonth,
    }
  }, [cum?.points])
  const narrow = useIsNarrow()
  const chartH = narrow ? 280 : 360
  const cumH = narrow ? 220 : 280
  const catMarginL = narrow ? 100 : 140

  return (
    <div className="panel-grid">
      <div className="card">
        <h3>Spend by category</h3>
        <Plot
          data={[
            {
              type: 'bar',
              orientation: 'h',
              y: rows.map((r) => r.category).reverse(),
              x: rows.map((r) => r.amount).reverse(),
              marker: { color: '#2a6f97' },
            },
          ]}
          layout={{
            margin: { l: catMarginL, r: 16, t: 10, b: 40 },
            height: chartH,
            xaxis: { title: 'Amount ($)' },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
          onClick={(ev) => {
            const label = ev.points?.[0]?.y
            if (typeof label === 'string') onDrillCategory(label)
          }}
        />
      </div>
      <div className="card">
        <div className="card-head">
          <h3>Spend by month</h3>
          {monthPoints.length > 0 && (
            <span className="chart-note">
              avg {money(monthStats.avg)} · med {money(monthStats.median)}
            </span>
          )}
        </div>
        <Plot
          data={[
            {
              type: 'bar',
              name: 'Spend',
              x: monthPoints.map((p) => p.date),
              y: monthPoints.map((p) => p.amount),
              marker: { color: '#3d8b6e' },
            },
            ...(monthPoints.length
              ? [
                  {
                    type: 'scatter' as const,
                    mode: 'lines' as const,
                    name: 'Average',
                    x: monthPoints.map((p) => p.date),
                    y: monthPoints.map(() => monthStats.avg),
                    line: { color: 'rgba(45, 55, 65, 0.4)', width: 1.5, dash: 'dot' as const },
                    hovertemplate: `Avg %{y:$,.0f}<extra></extra>`,
                    showlegend: false,
                  },
                  {
                    type: 'scatter' as const,
                    mode: 'lines' as const,
                    name: 'Median',
                    x: monthPoints.map((p) => p.date),
                    y: monthPoints.map(() => monthStats.median),
                    line: { color: 'rgba(90, 70, 40, 0.45)', width: 1.5, dash: 'dash' as const },
                    hovertemplate: `Median %{y:$,.0f}<extra></extra>`,
                    showlegend: false,
                  },
                ]
              : []),
          ]}
          layout={{
            margin: { l: 50, r: 16, t: 10, b: narrow ? 70 : 60 },
            height: chartH,
            xaxis: { tickangle: -35 },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
            showlegend: false,
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card wide">
        <div className="card-head">
          <h3>Cumulative spend</h3>
          {cumFit && (
            <span className="chart-note">LOBF {money(cumFit.slopePerMonth)}/mo</span>
          )}
        </div>
        <Plot
          data={[
            {
              type: 'scatter',
              mode: 'lines',
              name: 'Cumulative',
              x: cumPoints.map((p) => p.date),
              y: cumPoints.map((p) => p.cumulative),
              line: { color: '#1b4332', width: 2 },
            },
            ...(cumFit
              ? [
                  {
                    type: 'scatter' as const,
                    mode: 'lines' as const,
                    name: 'LOBF',
                    x: cumPoints.map((p) => p.date),
                    y: cumFit.y,
                    line: { color: 'rgba(45, 55, 65, 0.45)', width: 1.75, dash: 'dash' as const },
                    hovertemplate: `LOBF %{y:$,.0f}<extra></extra>`,
                  },
                ]
              : []),
          ]}
          layout={{
            margin: { l: 56, r: 16, t: 10, b: 40 },
            height: cumH,
            yaxis: { title: 'Cumulative ($)' },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
            showlegend: false,
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
    </div>
  )
}

export function MerchantsPanel({
  filters,
  onDrillMerchant,
}: {
  filters: FilterState
  onDrillMerchant: (merchant: string) => void
}) {
  const q = buildQuery(filters, { limit: 40 })
  const data = useQueryData<{ rows: MerchantRow[] }>(`/api/by-merchant${q}`, [q])
  const rows = data?.rows ?? []
  const [sort, setSort] = useState<'amount' | 'count' | 'avg'>('amount')
  const sorted = [...rows].sort((a, b) => b[sort] - a[sort])
  const narrow = useIsNarrow()

  return (
    <div className="panel-grid">
      <div className="card">
        <h3>Top merchants</h3>
        <Plot
          data={[
            {
              type: 'bar',
              orientation: 'h',
              y: sorted
                .slice(0, 15)
                .map((r) => {
                  const max = narrow ? 18 : 28
                  return r.merchant.length > max ? `${r.merchant.slice(0, max - 1)}…` : r.merchant
                })
                .reverse(),
              x: sorted
                .slice(0, 15)
                .map((r) => r.amount)
                .reverse(),
              customdata: sorted
                .slice(0, 15)
                .map((r) => r.merchant)
                .reverse(),
              marker: { color: '#5c4d7a' },
            },
          ]}
          layout={{
            margin: { l: narrow ? 110 : 160, r: 16, t: 10, b: 40 },
            height: narrow ? 360 : 420,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
          onClick={(ev) => {
            const full = ev.points?.[0]?.customdata
            if (typeof full === 'string') onDrillMerchant(full)
          }}
        />
      </div>
      <div className="card">
        <div className="card-head">
          <h3>Merchant totals</h3>
          <select value={sort} onChange={(e) => setSort(e.target.value as typeof sort)}>
            <option value="amount">Sort: spend</option>
            <option value="count">Sort: count</option>
            <option value="avg">Sort: avg</option>
          </select>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Merchant</th>
                <th>Spend</th>
                <th>Count</th>
                <th>Avg</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((r) => (
                <tr key={r.merchant} className="clickable" onClick={() => onDrillMerchant(r.merchant)}>
                  <td>{r.merchant}</td>
                  <td>{money(r.amount)}</td>
                  <td>{r.count}</td>
                  <td>{money(r.avg)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

export function TimePanel({ filters }: { filters: FilterState }) {
  const q = buildQuery(filters, { bucket: filters.bucket, rolling: '7,30' })
  const data = useQueryData<{ points: TimePoint[] }>(`/api/by-time${q}`, [q])
  const points = data?.points ?? []
  const traces = [
    {
      type: 'bar' as const,
      name: 'Spend',
      x: points.map((p) => p.date),
      y: points.map((p) => p.amount),
      marker: { color: '#2a6f97' },
    },
    {
      type: 'scatter' as const,
      mode: 'lines' as const,
      name: 'Cumulative',
      x: points.map((p) => p.date),
      y: points.map((p) => p.cumulative),
      yaxis: 'y2',
      line: { color: '#1b4332' },
    },
    ...(filters.bucket === 'D'
      ? [
          {
            type: 'scatter' as const,
            mode: 'lines' as const,
            name: '7d avg',
            x: points.map((p) => p.date),
            y: points.map((p) => p.rolling_7 ?? null),
            line: { color: '#bc6c25', dash: 'dot' as const },
          },
          {
            type: 'scatter' as const,
            mode: 'lines' as const,
            name: '30d avg',
            x: points.map((p) => p.date),
            y: points.map((p) => p.rolling_30 ?? null),
            line: { color: '#9b2226', dash: 'dash' as const },
          },
        ]
      : []),
  ]
  const narrow = useIsNarrow()
  return (
    <div className="card wide">
      <h3>Time series ({filters.bucket})</h3>
      <Plot
        data={traces}
        layout={{
          margin: { l: 48, r: narrow ? 48 : 60, t: 10, b: 40 },
          height: narrow ? 320 : 420,
          yaxis: { title: 'Spend ($)' },
          yaxis2: { title: 'Cumulative ($)', overlaying: 'y', side: 'right' },
          legend: { orientation: 'h' },
          paper_bgcolor: 'transparent',
          plot_bgcolor: 'transparent',
        }}
        config={{ displayModeBar: false, responsive: true }}
        style={{ width: '100%' }}
      />
    </div>
  )
}

export function TrendsPanel({
  meta,
  filters,
  onDrillCategory,
}: {
  meta: Meta
  filters: FilterState
  onDrillCategory: (category: string) => void
}) {
  const months = meta.months
  const defaults = useMemo(() => defaultTrendSelection(months, filters.month), [months, filters.month])

  const [focusMonth, setFocusMonth] = useState(defaults.focusMonth)
  const [avgWindow, setAvgWindow] = useState<string[]>(defaults.avgWindow)

  // When available months / sidebar month hint change, re-seed defaults.
  useEffect(() => {
    setFocusMonth(defaults.focusMonth)
    setAvgWindow(defaults.avgWindow)
  }, [defaults])

  const applyFocusDefaults = (nextFocus: string) => {
    const next = defaultTrendSelection(months, nextFocus)
    setFocusMonth(next.focusMonth)
    setAvgWindow(next.avgWindow)
  }

  const toggleAvgMonth = (m: string) => {
    setAvgWindow((prev) => {
      const set = new Set(prev)
      if (set.has(m)) set.delete(m)
      else set.add(m)
      return months.filter((x) => set.has(x))
    })
  }

  const base = { ...filters, month: 'All months' }
  const q = buildQuery(base, {
    focus_month: focusMonth || undefined,
    avg_window: avgWindow.join(','),
  })
  const data = useQueryData<CategoryTrends>(`/api/category-trends${q}`, [q])

  return (
    <div className="card wide">
      <div className="card-head">
        <h3>Category trends</h3>
        <button
          type="button"
          className="ghost"
          onClick={() => {
            const next = defaultTrendSelection(months, focusMonth || filters.month)
            setFocusMonth(next.focusMonth)
            setAvgWindow(next.avgWindow)
          }}
        >
          Reset window
        </button>
      </div>

      <div className="trend-controls">
        <label className="inline-field">
          <span>Focus</span>
          <select value={focusMonth} onChange={(e) => applyFocusDefaults(e.target.value)}>
            {months.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <div className="inline-field grow">
          <span>Baseline months</span>
          <div className="check-list flat">
            {months.map((m) => {
              const on = avgWindow.includes(m)
              return (
                <label key={m} className="check-item light">
                  <input type="checkbox" checked={on} onChange={() => toggleAvgMonth(m)} />
                  {m}
                </label>
              )
            })}
          </div>
        </div>
      </div>

      {!data ? (
        <p className="muted">Loading trends…</p>
      ) : (
        <>
          <p className="muted trend-summary">
            {data.focus_month ?? '—'}
            {data.avg_window.length
              ? ` vs avg of ${data.avg_window.length}: ${data.avg_window.join(', ')}`
              : ' · no baseline months'}
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Category</th>
                  <th>{data.focus_month ?? 'Focus'}</th>
                  <th>Avg ({data.avg_months})</th>
                  <th>vs avg</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((r) => (
                  <tr key={r.category} className="clickable" onClick={() => onDrillCategory(r.category)}>
                    <td>{r.category}</td>
                    <td>{money(r.current)}</td>
                    <td>{r.avg === null ? '—' : money(r.avg)}</td>
                    <td className={r.direction_avg === 'up' ? 'down' : r.direction_avg === 'down' ? 'up' : ''}>
                      {r.vs_avg === null ? '—' : `${money(r.vs_avg)} (${pct(r.vs_avg_pct)})`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="hint">
            Green = spending down vs baseline; red = spending up. Click a row to drill into that category.
            Changing Focus resets the baseline to the three months before Focus. Pick one baseline month
            to compare against a single month.
          </p>
        </>
      )}
    </div>
  )
}

export function MonthlyPanel({ filters }: { filters: FilterState }) {
  const month = filters.month !== 'All months' ? filters.month : null
  const monthFilters = month ? filters : { ...filters, month: 'All months' }
  // If all months, pick latest from meta via cumulative needing a month — require selection
  const q = buildQuery(monthFilters)
  const cats = useQueryData<{ rows: CategoryRow[] }>(`/api/by-category${q}`, [q])
  const charges = useQueryData<{ rows: TxRow[] }>(`/api/largest-charges${q}&n=10`, [q])
  const merchants = useQueryData<{ rows: MerchantRow[] }>(`/api/by-merchant${buildQuery(monthFilters, { limit: 10 })}`, [
    buildQuery(monthFilters, { limit: 10 }),
  ])
  const mtdMonth = month
  const mtd = useQueryData<{ points: TimePoint[] }>(
    mtdMonth
      ? `/api/cumulative-mtd${buildQuery({ ...filters, month: 'All months' }, { month: mtdMonth })}`
      : '',
    [mtdMonth, buildQuery(filters)],
  )

  if (!month) {
    return (
      <div className="card">
        <p>Select a month in the sidebar to view the monthly detail suite (category pie, largest charges, top merchants, cumulative MTD).</p>
      </div>
    )
  }

  const catRows = cats?.rows ?? []
  return (
    <div className="panel-grid">
      <div className="card">
        <h3>Spending by category — {month}</h3>
        <Plot
          data={[
            {
              type: 'pie',
              labels: catRows.map((r) => r.category),
              values: catRows.map((r) => r.amount),
              hole: 0.35,
              textinfo: 'label+percent',
            },
          ]}
          layout={{ margin: { t: 10, b: 10, l: 10, r: 10 }, height: 360, paper_bgcolor: 'transparent' }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Largest single charges</h3>
        <Plot
          data={[
            {
              type: 'bar',
              orientation: 'h',
              y: (charges?.rows ?? [])
                .map((r) => `${r.date.slice(5)} ${r.description.slice(0, 24)}`)
                .reverse(),
              x: (charges?.rows ?? []).map((r) => r.amount).reverse(),
              marker: { color: '#9b2226' },
            },
          ]}
          layout={{
            margin: { l: 160, r: 20, t: 10, b: 40 },
            height: 360,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Top merchants</h3>
        <Plot
          data={[
            {
              type: 'bar',
              orientation: 'h',
              y: (merchants?.rows ?? [])
                .map((r) => (r.merchant.length > 28 ? `${r.merchant.slice(0, 27)}…` : r.merchant))
                .reverse(),
              x: (merchants?.rows ?? []).map((r) => r.amount).reverse(),
              marker: { color: '#3d8b6e' },
            },
          ]}
          layout={{
            margin: { l: 160, r: 20, t: 10, b: 40 },
            height: 360,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Month-to-date cumulative</h3>
        <Plot
          data={[
            {
              type: 'scatter',
              mode: 'lines+markers',
              x: (mtd?.points ?? []).map((p) => p.date),
              y: (mtd?.points ?? []).map((p) => p.cumulative),
              fill: 'tozeroy',
              line: { color: '#1b4332' },
            },
          ]}
          layout={{
            margin: { l: 50, r: 20, t: 10, b: 40 },
            height: 360,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
    </div>
  )
}

export function ComparePanel({ filters }: { filters: FilterState }) {
  const base = { ...filters, month: 'All months' }
  const q = buildQuery(base)
  const monthly = useQueryData<{ rows: { month: string; amount: number }[] }>(`/api/overall/monthly-totals${q}`, [q])
  const stack = useQueryData<{
    months: string[]
    categories: string[]
    series: Record<string, number[]>
  }>(`/api/overall/category-stack${q}`, [q])
  const pnl = useQueryData<{ rows: { week: string; cumulative_pnl: number }[] }>(`/api/overall/weekly-pnl${q}`, [q])
  const top = useQueryData<{ rows: CategoryRow[] }>(`/api/overall/top-categories${q}`, [q])

  const stackTraces =
    stack?.categories.map((cat) => ({
      type: 'bar' as const,
      name: cat,
      x: stack.months,
      y: stack.series[cat],
    })) ?? []

  return (
    <div className="panel-grid">
      <div className="card">
        <h3>Total spending by month</h3>
        <Plot
          data={[
            {
              type: 'bar',
              x: (monthly?.rows ?? []).map((r) => r.month),
              y: (monthly?.rows ?? []).map((r) => r.amount),
              marker: { color: '#2a6f97' },
            },
          ]}
          layout={{
            margin: { l: 50, r: 20, t: 10, b: 60 },
            height: 340,
            xaxis: { tickangle: -35 },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Category stack by month</h3>
        <Plot
          data={stackTraces}
          layout={{
            barmode: 'stack',
            margin: { l: 50, r: 20, t: 10, b: 60 },
            height: 340,
            xaxis: { tickangle: -35 },
            legend: { orientation: 'h' },
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Cumulative weekly PnL</h3>
        <Plot
          data={[
            {
              type: 'scatter',
              mode: 'lines+markers',
              x: (pnl?.rows ?? []).map((r) => r.week),
              y: (pnl?.rows ?? []).map((r) => r.cumulative_pnl),
              line: { color: '#1d3557' },
            },
          ]}
          layout={{
            margin: { l: 60, r: 20, t: 10, b: 40 },
            height: 340,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
      <div className="card">
        <h3>Top categories (all time)</h3>
        <Plot
          data={[
            {
              type: 'bar',
              orientation: 'h',
              y: (top?.rows ?? []).map((r) => r.category).reverse(),
              x: (top?.rows ?? []).map((r) => r.amount).reverse(),
              marker: { color: '#bc6c25' },
            },
          ]}
          layout={{
            margin: { l: 140, r: 20, t: 10, b: 40 },
            height: 340,
            paper_bgcolor: 'transparent',
            plot_bgcolor: 'transparent',
          }}
          config={{ displayModeBar: false, responsive: true }}
          style={{ width: '100%' }}
        />
      </div>
    </div>
  )
}

function sameStrings(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false
  const set = new Set(a)
  return b.every((x) => set.has(x))
}

export function TransactionsPanel({
  filters,
  meta,
  onChange,
}: {
  filters: FilterState
  meta: Meta
  onChange: (next: Partial<FilterState>) => void
}) {
  const [sort, setSort] = useState('date')
  const [ascending, setAscending] = useState(false)
  const q = buildQuery(filters, { limit: 500, sort, ascending })
  const data = useQueryData<{ total: number; rows: TxRow[] }>(`/api/transactions${q}`, [q])

  const showingAllCategories =
    filters.mode === 'include' &&
    (filters.selectedCategories.length === 0 ||
      sameStrings(filters.selectedCategories, meta.categories) ||
      sameStrings(filters.selectedCategories, meta.default_categories))

  const toggleCategory = (cat: string) => {
    if (showingAllCategories) {
      onChange({ mode: 'include', selectedCategories: [cat], merchant: null })
      return
    }
    const set = new Set(filters.selectedCategories)
    if (set.has(cat)) set.delete(cat)
    else set.add(cat)
    const next = [...set].sort()
    onChange({
      mode: 'include',
      selectedCategories: next.length ? next : [...meta.default_categories],
      merchant: null,
    })
  }

  const exportCsv = () => {
    const rows = data?.rows ?? []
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
    <div className="card wide">
      <div className="card-head">
        <h3>Transactions ({data?.total ?? 0})</h3>
        <div className="row-actions">
          <select
            value={sort}
            onChange={(e) => setSort(e.target.value)}
          >
            <option value="date">Date</option>
            <option value="amount">Amount</option>
            <option value="category">Category</option>
            <option value="description">Description</option>
          </select>
          <button type="button" onClick={() => setAscending((v) => !v)}>
            {ascending ? 'Asc' : 'Desc'}
          </button>
          <button type="button" onClick={exportCsv}>
            Export CSV
          </button>
        </div>
      </div>
      <div className="tx-filters">
        <label className="tx-search-field">
          <span className="sr-only">Search by name</span>
          <input
            type="search"
            className="tx-search"
            placeholder="Search by name…"
            value={filters.q}
            onChange={(e) => onChange({ q: e.target.value, merchant: null })}
          />
        </label>
        <div className="tx-cats" role="group" aria-label="Spend categories">
          <button
            type="button"
            className={`tx-chip${showingAllCategories ? ' active' : ''}`}
            onClick={() =>
              onChange({
                mode: 'include',
                selectedCategories: [...meta.default_categories],
                merchant: null,
              })
            }
          >
            All
          </button>
          {meta.categories.map((cat) => {
            const on = !showingAllCategories && filters.selectedCategories.includes(cat)
            return (
              <button
                key={cat}
                type="button"
                className={`tx-chip${on ? ' active' : ''}`}
                aria-pressed={on}
                onClick={() => toggleCategory(cat)}
              >
                {cat}
              </button>
            )
          })}
        </div>
      </div>
      <div className="table-wrap tall">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Description</th>
              <th>Category</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {(data?.rows ?? []).map((r, i) => (
              <tr key={`${r.date}-${r.description}-${i}`}>
                <td>{r.date}</td>
                <td>{r.description}</td>
                <td>{r.category}</td>
                <td>{money(r.amount)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
