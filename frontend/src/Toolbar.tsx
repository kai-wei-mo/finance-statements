import { useEffect, useId, useRef, useState } from 'react'
import type { FilterState, Meta } from './api'

type Preset = 'all' | 'year' | '90' | 'month' | 'custom'

interface Props {
  meta: Meta
  filters: FilterState
  onChange: (next: Partial<FilterState>) => void
}

function iso(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function monthBounds(name: string): { start: string; end: string } | null {
  const parsed = new Date(name.replace(' ', ' 1, '))
  if (Number.isNaN(parsed.getTime())) return null
  const start = new Date(parsed.getFullYear(), parsed.getMonth(), 1)
  const end = new Date(parsed.getFullYear(), parsed.getMonth() + 1, 0)
  return { start: iso(start), end: iso(end) }
}

function clampStart(start: string, meta: Meta): string {
  if (meta.date_min && start < meta.date_min) return meta.date_min
  return start
}

function applyPreset(preset: Exclude<Preset, 'custom'>, meta: Meta, currentMonth: string): Partial<FilterState> {
  const end = meta.date_max ?? ''
  const startAll = meta.date_min ?? ''
  if (preset === 'all') return { start: startAll, end, month: 'All months' }
  if (preset === 'year') {
    const year = end.slice(0, 4)
    return { start: clampStart(year ? `${year}-01-01` : startAll, meta), end, month: 'All months' }
  }
  if (preset === '90') {
    if (!end) return { month: 'All months' }
    const endDate = new Date(`${end}T00:00:00`)
    const startDate = new Date(endDate)
    startDate.setDate(startDate.getDate() - 89)
    return { start: clampStart(iso(startDate), meta), end, month: 'All months' }
  }
  const month =
    currentMonth !== 'All months' && meta.months.includes(currentMonth)
      ? currentMonth
      : (meta.months[meta.months.length - 1] ?? 'All months')
  const bounds = month === 'All months' ? null : monthBounds(month)
  return {
    month,
    start: bounds?.start ?? startAll,
    end: bounds?.end ?? end,
  }
}

function inferPreset(filters: FilterState, meta: Meta): Preset {
  if (filters.month !== 'All months') return 'month'
  const startAll = meta.date_min ?? ''
  const end = meta.date_max ?? ''
  if (filters.start === startAll && filters.end === end) return 'all'
  const year = end.slice(0, 4)
  if (filters.end === end && filters.start === clampStart(year ? `${year}-01-01` : startAll, meta)) return 'year'
  if (end) {
    const endDate = new Date(`${end}T00:00:00`)
    const startDate = new Date(endDate)
    startDate.setDate(startDate.getDate() - 89)
    if (filters.end === end && filters.start === clampStart(iso(startDate), meta)) return '90'
  }
  return 'custom'
}
function formatDay(value: string): string {
  if (!value) return ''
  const d = new Date(`${value}T00:00:00`)
  if (Number.isNaN(d.getTime())) return value
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
}

function categoriesNarrowed(filters: FilterState, meta: Meta): boolean {
  if (filters.mode === 'exclude') return filters.selectedCategories.length > 0
  if (filters.selectedCategories.length !== meta.categories.length) return true
  const selected = new Set(filters.selectedCategories)
  return meta.categories.some((c) => !selected.has(c))
}

export function Toolbar({ meta, filters, onChange }: Props) {
  const derived = inferPreset(filters, meta)
  const [override, setOverride] = useState<Preset | null>(null)
  const preset = override ?? derived
  const [open, setOpen] = useState(false)
  const anchorRef = useRef<HTMLDivElement>(null)
  const panelId = useId()

  useEffect(() => {
    if (!open) return
    const onPointer = (event: MouseEvent) => {
      if (!anchorRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  const choosePreset = (next: Exclude<Preset, 'custom'>) => {
    setOverride(null)
    onChange(applyPreset(next, meta, filters.month))
  }

  const chooseMonth = (month: string) => {
    const bounds = monthBounds(month)
    onChange({
      month,
      start: bounds?.start ?? filters.start,
      end: bounds?.end ?? filters.end,
    })
  }

  const toggleCategory = (cat: string) => {
    const set = new Set(filters.selectedCategories)
    if (set.has(cat)) set.delete(cat)
    else set.add(cat)
    const next = [...set].sort()
    if (filters.mode === 'include' && next.length === 0) {
      onChange({ selectedCategories: [...meta.categories] })
      return
    }
    onChange({ selectedCategories: next })
  }

  const narrowed = categoriesNarrowed(filters, meta)
  const hasDrill = Boolean(filters.merchant || filters.q.trim() || narrowed)
  const categoryChips =
    narrowed && filters.selectedCategories.length <= 4
      ? filters.selectedCategories
      : []
  const categoryCountChip = narrowed && filters.selectedCategories.length > 4

  const rangeLabel =
    filters.month !== 'All months'
      ? filters.month
      : `${formatDay(filters.start)} – ${formatDay(filters.end)}`

  return (
    <div className="toolbar">
      <div className="toolbar-row">
        <div className="seg" role="group" aria-label="Date range">
          {(
            [
              ['all', 'All'],
              ['year', 'This year'],
              ['90', '90 days'],
              ['month', 'Month'],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={preset === id ? 'active' : ''}
              aria-pressed={preset === id}
              onClick={() => choosePreset(id)}
            >
              {label}
            </button>
          ))}
        </div>
        <button
          type="button"
          className={`tool-btn${preset === 'custom' ? ' active' : ''}`}
          aria-pressed={preset === 'custom'}
          onClick={() => setOverride('custom')}
        >
          Dates
        </button>
        {preset === 'month' && (
          <select className="input" value={filters.month} onChange={(e) => chooseMonth(e.target.value)} aria-label="Month">
            {[...meta.months].reverse().map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        )}
        {preset === 'custom' && (
          <>
            <input
              className="input"
              type="date"
              aria-label="Start date"
              value={filters.start}
              min={meta.date_min ?? undefined}
              max={filters.end || meta.date_max || undefined}
              onChange={(e) => onChange({ start: e.target.value, month: 'All months' })}
            />
            <input
              className="input"
              type="date"
              aria-label="End date"
              value={filters.end}
              min={filters.start || meta.date_min || undefined}
              max={meta.date_max ?? undefined}
              onChange={(e) => onChange({ end: e.target.value, month: 'All months' })}
            />
          </>
        )}
        {preset !== 'month' && <span className="range-label">{rangeLabel}</span>}
        <div className="pop-anchor" ref={anchorRef}>
          <button
            type="button"
            className={`tool-btn${narrowed ? ' active' : ''}`}
            aria-expanded={open}
            aria-controls={panelId}
            onClick={() => setOpen((v) => !v)}
          >
            Categories
          </button>
          {open && (
            <div className="popover" id={panelId} role="dialog" aria-label="Categories">
              <div className="seg" role="group" aria-label="Category mode">
                <button
                  type="button"
                  className={filters.mode === 'include' ? 'active' : ''}
                  aria-pressed={filters.mode === 'include'}
                  onClick={() => onChange({ mode: 'include', selectedCategories: [...meta.categories] })}
                >
                  Include
                </button>
                <button
                  type="button"
                  className={filters.mode === 'exclude' ? 'active' : ''}
                  aria-pressed={filters.mode === 'exclude'}
                  onClick={() => onChange({ mode: 'exclude', selectedCategories: [] })}
                >
                  Exclude
                </button>
              </div>
              <div className="check-list">
                {meta.categories.map((cat) => (
                  <label key={cat} className="check-item">
                    <input
                      type="checkbox"
                      checked={filters.selectedCategories.includes(cat)}
                      onChange={() => toggleCategory(cat)}
                    />
                    {cat}
                  </label>
                ))}
              </div>
              <button type="button" className="tool-btn" onClick={() => onChange({ mode: 'include', selectedCategories: [...meta.categories] })}>
                All categories
              </button>
            </div>
          )}
        </div>
        <label className="search">
          <span className="sr-only">Search merchants</span>
          <input
            className="input"
            type="search"
            placeholder="Search merchants"
            value={filters.q}
            onChange={(e) => onChange({ q: e.target.value, merchant: null })}
          />
        </label>
      </div>
      {hasDrill && (
        <div className="chips">
          {categoryChips.map((cat) => (
            <button
              key={cat}
              type="button"
              className="chip"
              onClick={() => toggleCategory(cat)}
            >
              {filters.mode === 'exclude' ? `Not ${cat}` : cat} ×
            </button>
          ))}
          {categoryCountChip && (
            <button
              type="button"
              className="chip"
              onClick={() => onChange({ mode: 'include', selectedCategories: [...meta.categories] })}
            >
              {filters.mode === 'exclude'
                ? `Excluding ${filters.selectedCategories.length} categories`
                : `${filters.selectedCategories.length} categories`}{' '}
              ×
            </button>
          )}
          {filters.merchant && (
            <button type="button" className="chip" onClick={() => onChange({ merchant: null })}>
              {filters.merchant} ×
            </button>
          )}
          {filters.q.trim() && (
            <button type="button" className="chip" onClick={() => onChange({ q: '' })}>
              “{filters.q.trim()}” ×
            </button>
          )}
          <button
            type="button"
            className="chip quiet"
            onClick={() =>
              onChange({
                mode: 'include',
                selectedCategories: [...meta.categories],
                merchant: null,
                q: '',
              })
            }
          >
            Clear
          </button>
        </div>
      )}
    </div>
  )
}
