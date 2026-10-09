import { useEffect, useMemo, useState } from 'react'
import { Filters } from './Filters'
import { ComparePanel, MerchantsPanel, Metrics, MonthlyPanel, OverviewPanel, TimePanel, TransactionsPanel, TrendsPanel } from './panels'
import { BenefitsPanel } from './BenefitsPanel'
import { getJson, type FilterState, type Meta } from './api'

type Tab = 'overview' | 'merchants' | 'time' | 'trends' | 'monthly' | 'compare' | 'transactions' | 'benefits'

export default function App() {
  const [meta, setMeta] = useState<Meta | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<Tab>('overview')
  const [filters, setFilters] = useState<FilterState | null>(null)
  const [filtersOpen, setFiltersOpen] = useState(false)

  useEffect(() => {
    document.body.style.overflow = filtersOpen ? 'hidden' : ''
    return () => {
      document.body.style.overflow = ''
    }
  }, [filtersOpen])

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
          bucket: 'D',
        })
      })
      .catch((e) => setError(String(e)))
  }, [])

  const patch = (next: Partial<FilterState>) => {
    setFilters((f) => (f ? { ...f, ...next } : f))
  }

  const crumbs = useMemo(() => {
    if (!filters) return []
    const parts: { label: string; clear: () => void }[] = [
      {
        label: 'All',
        clear: () =>
          patch({
            merchant: null,
            q: '',
            selectedCategories: meta?.default_categories ?? filters.selectedCategories,
            mode: 'include',
          }),
      },
    ]
    if (filters.mode === 'include' && filters.selectedCategories.length === 1) {
      const cat = filters.selectedCategories[0]
      parts.push({
        label: cat,
        clear: () => patch({ merchant: null, selectedCategories: meta?.default_categories ?? [] }),
      })
    } else if (filters.mode === 'include' && filters.selectedCategories.length > 1 && filters.selectedCategories.length < (meta?.categories.length ?? 0)) {
      parts.push({
        label: `${filters.selectedCategories.length} categories`,
        clear: () => patch({ merchant: null, selectedCategories: meta?.default_categories ?? [] }),
      })
    }
    if (filters.merchant) {
      parts.push({
        label: filters.merchant,
        clear: () => patch({ merchant: null }),
      })
    } else if (filters.q.trim()) {
      parts.push({
        label: `search: ${filters.q.trim()}`,
        clear: () => patch({ q: '' }),
      })
    }
    return parts
  }, [filters, meta])

  if (error) {
    return (
      <div className="boot-error">
        <h1>Finance Explorer</h1>
        <p>Could not reach the API. Start the backend first:</p>
        <pre>cd finances2/backend && ./venv/bin/uvicorn explorer.api:app --reload --port 8000</pre>
        <p>{error}</p>
      </div>
    )
  }

  if (!meta || !filters) {
    return <div className="boot-error">Loading…</div>
  }

  const tabs: { id: Tab; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'merchants', label: 'Merchants' },
    { id: 'time', label: 'Time' },
    { id: 'trends', label: 'Trends' },
    { id: 'monthly', label: 'Monthly' },
    { id: 'compare', label: 'Compare' },
    { id: 'benefits', label: 'Benefits' },
    { id: 'transactions', label: 'Transactions' },
  ]

  return (
    <div className={`layout ${filtersOpen ? 'filters-open' : ''}`}>
      {filtersOpen && (
        <button
          type="button"
          className="filters-backdrop"
          aria-label="Close filters"
          onClick={() => setFiltersOpen(false)}
        />
      )}
      <Filters
        meta={meta}
        filters={filters}
        onChange={patch}
        onClearDrill={() => patch({ merchant: null, q: '' })}
        onClose={() => setFiltersOpen(false)}
      />
      <main className="main">
        <header className="top">
          <div className="top-lead">
            <button
              type="button"
              className="filters-toggle"
              onClick={() => setFiltersOpen((o) => !o)}
              aria-expanded={filtersOpen}
            >
              Filters
            </button>
            <div>
              <h1>Finance Explorer</h1>
              <nav className="breadcrumbs" aria-label="Drill-down">
                {crumbs.map((c, i) => (
                  <span key={`${c.label}-${i}`}>
                    {i > 0 && <span className="sep">→</span>}
                    <button type="button" onClick={c.clear}>
                      {c.label}
                    </button>
                  </span>
                ))}
              </nav>
            </div>
          </div>
          <p className="muted meta-line">
            {meta.row_count.toLocaleString()} rows · {meta.merchant_count} merchants
          </p>
        </header>

        {tab !== 'benefits' && <Metrics filters={filters} />}

        <div className="tabs" role="tablist">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              role="tab"
              aria-selected={tab === t.id}
              className={tab === t.id ? 'active' : ''}
              onClick={() => setTab(t.id)}
            >
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'overview' && (
          <OverviewPanel
            filters={filters}
            onDrillCategory={(category) =>
              patch({ mode: 'include', selectedCategories: [category], merchant: null })
            }
          />
        )}
        {tab === 'merchants' && (
          <MerchantsPanel
            filters={filters}
            onDrillMerchant={(merchant) => patch({ merchant, q: '' })}
          />
        )}
        {tab === 'time' && <TimePanel filters={filters} />}
        {tab === 'trends' && (
          <TrendsPanel
            meta={meta}
            filters={filters}
            onDrillCategory={(category) =>
              patch({ mode: 'include', selectedCategories: [category], merchant: null })
            }
          />
        )}
        {tab === 'monthly' && <MonthlyPanel filters={filters} />}
        {tab === 'compare' && <ComparePanel filters={filters} />}
        {tab === 'benefits' && <BenefitsPanel key="benefits-months-only" />}
        {tab === 'transactions' && (
          <TransactionsPanel filters={filters} meta={meta} onChange={patch} />
        )}
      </main>
    </div>
  )
}
