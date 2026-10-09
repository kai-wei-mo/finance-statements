import { useEffect, useState } from 'react'
import { Toolbar } from './Toolbar'
import { Activity, SpendView } from './panels'
import { BenefitsPanel } from './BenefitsPanel'
import { getJson, type FilterState, type Meta } from './api'

type View = 'spend' | 'activity' | 'credits'

const VIEWS: { id: View; label: string }[] = [
  { id: 'spend', label: 'Spending' },
  { id: 'activity', label: 'Activity' },
  { id: 'credits', label: 'Credits' },
]

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<View>('spend')
  const [filters, setFilters] = useState<FilterState | null>(null)

  useEffect(() => {
    getJson<Meta>('/api/meta')
      .then((m) => {
        setMeta(m)
        setFilters({
          mode: 'include',
          selectedCategories: m.default_categories,
          start: m.date_min ?? '',
          end: m.date_max ?? '',
          month: 'All months',
          merchant: null,
          q: '',
          bucket: 'M',
        })
      })
      .catch((e) => setError(String(e)))
  }, [])

  const patch = (next: Partial<FilterState>) => {
    setFilters((f) => (f ? { ...f, ...next } : f))
  }

  if (error) {
    return (
      <div className="boot">
        <h1>Statements</h1>
        <p>The API isn’t running. Start it, then reload.</p>
        <pre>cd finance-statements && make serve</pre>
        <p>{error}</p>
      </div>
    )
  }

  if (!meta || !filters) {
    return (
      <div className="boot">
        <h1>Statements</h1>
        <p>Loading…</p>
      </div>
    )
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true" />
          Statements
        </div>
        <nav className="nav" aria-label="Sections">
          {VIEWS.map((item) => (
            <button
              key={item.id}
              type="button"
              className={view === item.id ? 'active' : ''}
              aria-current={view === item.id ? 'page' : undefined}
              onClick={() => setView(item.id)}
            >
              {item.label}
            </button>
          ))}
        </nav>
        <p className="top-meta">
          {meta.row_count.toLocaleString()} rows · {meta.merchant_count} merchants
        </p>
      </header>
      {view !== 'credits' && <Toolbar meta={meta} filters={filters} onChange={patch} />}
      <main className="main">
        <div className="page">
          {view === 'spend' && <SpendView filters={filters} meta={meta} onChange={patch} />}
          {view === 'activity' && <Activity filters={filters} />}
          {view === 'credits' && <BenefitsPanel />}
        </div>
      </main>
    </div>
  )
}
