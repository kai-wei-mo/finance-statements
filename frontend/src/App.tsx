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

function GitHubMark() {
  return (
    <a
      className="gh-link"
      href="https://github.com/kai-wei-mo/finance-statements"
      target="_blank"
      rel="noopener noreferrer"
      aria-label="GitHub"
    >
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
        <path
          fill="currentColor"
          d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0 0 16 8c0-4.42-3.58-8-8-8z"
        />
      </svg>
    </a>
  )
}

function BuildMark() {
  const [version, setVersion] = useState<string | null>(null)
  useEffect(() => {
    getJson<{ version?: string | null }>('/api/version')
      .then((body) => setVersion(body.version || null))
      .catch(() => setVersion(null))
  }, [])
  return (
    <div className="build-tag">
      <GitHubMark />
      {version ? <span>{version}</span> : null}
    </div>
  )
}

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
      <>
        <div className="boot">
          <h1>Statements</h1>
          <p>The API isn’t running. Start it, then reload.</p>
          <pre>cd finance-statements && make serve</pre>
          <p>{error}</p>
        </div>
        <BuildMark />
      </>
    )
  }

  if (!meta || !filters) {
    return (
      <>
        <div className="boot">
          <h1>Statements</h1>
          <p>Loading…</p>
        </div>
        <BuildMark />
      </>
    )
  }

  return (
    <div className="app">
      <BuildMark />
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
