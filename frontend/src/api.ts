export type Bucket = 'D' | 'W' | 'M'

export type CategoryMode = 'include' | 'exclude'

export interface Meta {
  categories: string[]
  default_categories: string[]
  date_min: string | null
  date_max: string | null
  months: string[]
  merchant_count: number
  row_count: number
}

export interface FilterState {
  mode: CategoryMode
  selectedCategories: string[]
  start: string
  end: string
  month: string
  merchant: string | null
  q: string
  bucket: Bucket
}

export interface Summary {
  total_spend: number
  transaction_count: number
  payroll_income: number
  pnl: number
}

export interface CategoryRow {
  category: string
  amount: number
  count: number
}

export interface MerchantRow {
  merchant: string
  amount: number
  count: number
  avg: number
}

export interface TimePoint {
  date: string
  amount: number
  cumulative: number
  rolling_7?: number
  rolling_30?: number
}

export interface Mom {
  current_month: string | null
  prior_month: string | null
  current_amount: number
  prior_amount: number
  delta: number
  delta_pct: number | null
}

export interface TrendRow {
  category: string
  current: number
  prior: number | null
  avg: number | null
  vs_prior: number | null
  vs_prior_pct: number | null
  vs_avg: number | null
  vs_avg_pct: number | null
  direction_prior: 'up' | 'down' | 'flat'
  direction_avg: 'up' | 'down' | 'flat'
}

export interface CategoryTrends {
  focus_month: string | null
  prior_month: string | null
  avg_months: number
  avg_window: string[]
  rows: TrendRow[]
}

export interface TxRow {
  date: string
  description: string
  category: string
  amount: number
}

export function buildQuery(f: FilterState, extra: Record<string, string | number | boolean | undefined | null> = {}): string {
  const params = new URLSearchParams()
  if (f.mode === 'include') {
    if (f.selectedCategories.length) params.set('categories', f.selectedCategories.join(','))
  } else if (f.selectedCategories.length) {
    params.set('exclude_categories', f.selectedCategories.join(','))
  }
  if (f.start) params.set('start', f.start)
  if (f.end) params.set('end', f.end)
  if (f.month && f.month !== 'All months') params.set('month', f.month)
  if (f.merchant) params.set('merchant', f.merchant)
  if (f.q.trim()) params.set('q', f.q.trim())
  for (const [k, v] of Object.entries(extra)) {
    if (v === undefined || v === null) continue
    params.set(k, String(v))
  }
  const s = params.toString()
  return s ? `?${s}` : ''
}

export async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(path)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText} for ${path}`)
  return res.json() as Promise<T>
}

export function money(n: number): string {
  return n.toLocaleString(undefined, { style: 'currency', currency: 'USD' })
}

export function pct(n: number | null | undefined): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  const sign = n > 0 ? '+' : ''
  return `${sign}${n.toFixed(1)}%`
}
