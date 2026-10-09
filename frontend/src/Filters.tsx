import type { FilterState, Meta } from './api'

interface Props {
  meta: Meta
  filters: FilterState
  onChange: (next: Partial<FilterState>) => void
  onClearDrill: () => void
  onClose?: () => void
}

export function Filters({ meta, filters, onChange, onClearDrill, onClose }: Props) {
  const toggleCategory = (cat: string) => {
    const set = new Set(filters.selectedCategories)
    if (set.has(cat)) set.delete(cat)
    else set.add(cat)
    onChange({ selectedCategories: [...set].sort() })
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-head">
        <h2>Filters</h2>
        {onClose && (
          <button type="button" className="sidebar-close" onClick={onClose} aria-label="Close filters">
            Done
          </button>
        )}
      </div>

      <label className="field">
        <span>Category mode</span>
        <select
          value={filters.mode}
          onChange={(e) =>
            onChange({
              mode: e.target.value as FilterState['mode'],
              selectedCategories:
                e.target.value === 'include' ? meta.default_categories : [],
            })
          }
        >
          <option value="include">Include selected</option>
          <option value="exclude">Exclude selected</option>
        </select>
      </label>

      <div className="field">
        <span>Categories</span>
        <div className="check-list">
          {meta.categories.map((c) => {
            const on = filters.selectedCategories.includes(c)
            return (
              <label key={c} className="check-item">
                <input type="checkbox" checked={on} onChange={() => toggleCategory(c)} />
                {c}
              </label>
            )
          })}
        </div>
        <div className="row-actions">
          <button type="button" onClick={() => onChange({ selectedCategories: [...meta.categories] })}>
            All
          </button>
          <button type="button" onClick={() => onChange({ selectedCategories: [...meta.default_categories] })}>
            Default
          </button>
          <button type="button" onClick={() => onChange({ selectedCategories: [] })}>
            None
          </button>
        </div>
      </div>

      <label className="field">
        <span>Start</span>
        <input
          type="date"
          value={filters.start}
          min={meta.date_min ?? undefined}
          max={meta.date_max ?? undefined}
          onChange={(e) => onChange({ start: e.target.value })}
        />
      </label>
      <label className="field">
        <span>End</span>
        <input
          type="date"
          value={filters.end}
          min={meta.date_min ?? undefined}
          max={meta.date_max ?? undefined}
          onChange={(e) => onChange({ end: e.target.value })}
        />
      </label>

      <label className="field">
        <span>Month</span>
        <select value={filters.month} onChange={(e) => onChange({ month: e.target.value })}>
          <option>All months</option>
          {meta.months.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </label>

      <label className="field">
        <span>Merchant search</span>
        <input
          type="search"
          placeholder="Substring…"
          value={filters.q}
          onChange={(e) => onChange({ q: e.target.value })}
        />
      </label>

      <label className="field">
        <span>Time bucket</span>
        <select
          value={filters.bucket}
          onChange={(e) => onChange({ bucket: e.target.value as FilterState['bucket'] })}
        >
          <option value="D">Day</option>
          <option value="W">Week</option>
          <option value="M">Month</option>
        </select>
      </label>

      {(filters.merchant || filters.q) && (
        <button type="button" className="primary" onClick={onClearDrill}>
          Clear drill-down / search
        </button>
      )}
    </aside>
  )
}
