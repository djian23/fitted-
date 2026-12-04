import { useEffect, useState } from 'react'

export const STATUS = {
  discovered: { label: 'Découvert',  cls: 'bg-white/5 text-tx2' },
  qualified:  { label: 'Qualifié',   cls: 'bg-blue/15 text-blue-t' },
  contacted:  { label: 'Contacté',   cls: 'bg-amber/15 text-amber' },
  replied:    { label: 'Répondu',    cls: 'bg-green/15 text-green' },
  meeting:    { label: 'RDV',        cls: 'bg-green/20 text-green' },
  signed:     { label: 'Signé',      cls: 'bg-green/25 text-green' },
  registered: { label: 'Inscrit',    cls: 'bg-green/25 text-green' },
}

export function StatusBadge({ status }) {
  const s = STATUS[status] || { label: status || '—', cls: 'bg-white/5 text-tx3' }
  return <span className={`badge ${s.cls}`}>{s.label}</span>
}

export function PageHeader({ eyebrow, title, right, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
      <div className="min-w-0">
        <p className="label mb-1">{eyebrow}</p>
        <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">{title}</h1>
        {children}
      </div>
      {right}
    </div>
  )
}

export function Page({ children, width = 'max-w-7xl' }) {
  return (
    <div className={`px-4 py-5 sm:px-6 lg:px-8 lg:py-8 ${width} mx-auto space-y-5 sm:space-y-6`}>
      {children}
    </div>
  )
}

export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null
  return (
    <div className="flex items-center gap-3 justify-center">
      <button className="btn-ghost py-2 px-3 text-xs" onClick={() => onChange(page - 1)} disabled={page === 1}>← Préc.</button>
      <span className="font-mono text-xs text-tx3 tabular-nums">{page} / {pages}</span>
      <button className="btn-ghost py-2 px-3 text-xs" onClick={() => onChange(page + 1)} disabled={page === pages}>Suiv. →</button>
    </div>
  )
}

export function Notice({ children, tone = 'muted' }) {
  const cls = tone === 'error' ? 'text-red' : 'text-tx3'
  return <div className={`card py-14 px-4 text-center text-sm ${cls}`}>{children}</div>
}

export function useDebounced(value, delay = 300) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return v
}

export function fmtNum(n) {
  if (!n) return '—'
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1).replace('.0', '') + 'M'
  if (n >= 1_000)     return Math.round(n / 1_000) + 'k'
  return String(n)
}
