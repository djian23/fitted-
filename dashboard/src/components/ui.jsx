import { useEffect, useState } from 'react'
import { domainLabel } from '../lib/domains'
import { creatorLabel } from '../lib/tiktok.js'

/* ───────── Statuts ───────── */
export const STATUS = {
  discovered: { label: 'Découvert',  cls: 'bg-white/5 text-tx2' },
  qualified:  { label: 'Qualifié',   cls: 'bg-blue/15 text-blue-t' },
  contacted:  { label: 'Contacté',   cls: 'bg-amber/15 text-amber' },
  replied:    { label: 'Répondu',    cls: 'bg-green/15 text-green' },
  meeting:    { label: 'RDV',        cls: 'bg-green/20 text-green' },
  signed:     { label: 'Signé',      cls: 'bg-green/25 text-green' },
  registered: { label: 'Inscrit',    cls: 'bg-green/25 text-green' },
  lost:       { label: 'Perdu',      cls: 'bg-red/15 text-red' },
}
export const statusLabel = (s) => STATUS[s]?.label || s || '—'

export function StatusBadge({ status }) {
  const s = STATUS[status] || { label: status || '—', cls: 'bg-white/5 text-tx3' }
  return <span className={`badge ${s.cls}`}>{s.label}</span>
}

export const SENTIMENT = {
  positive: { label: 'Positif',     cls: 'bg-green/15 text-green' },
  negative: { label: 'Négatif',     cls: 'bg-red/15 text-red' },
  neutral:  { label: 'Neutre',      cls: 'bg-white/8 text-tx2' },
  auto:     { label: 'Automatique', cls: 'bg-white/5 text-tx3' },
  bounce:   { label: 'Rejeté',      cls: 'bg-amber/15 text-amber' },
}
export function SentimentBadge({ sentiment }) {
  const s = SENTIMENT[sentiment]
  return s ? <span className={`badge ${s.cls}`}>{s.label}</span> : null
}

export function DomainChip({ slug }) {
  return slug ? <span className="chip">{domainLabel(slug)}</span> : null
}

/** Score sur 100 : barre + chiffre. Bleu à partir de 70, bleu clair à partir de 50. */
export function ScoreDots({ score = 0 }) {
  const v = Math.max(0, Math.min(100, Math.round(Number(score) || 0)))
  const tone = v >= 70 ? 'bg-blue' : v >= 50 ? 'bg-blue/55' : 'bg-white/25'
  return (
    <span className="inline-flex items-center gap-1.5" title={`Score ${v}/100`} aria-label={`Score ${v} sur 100`}>
      <span className="w-9 h-1.5 rounded-full bg-white/10 overflow-hidden"><span className={`block h-full rounded-full ${tone}`} style={{ width: `${v}%` }} /></span>
      <span className={`font-mono text-[11px] tabular-nums w-6 ${v >= 70 ? 'text-blue-l' : 'text-tx2'}`}>{v}</span>
    </span>
  )
}

/* ───────── Mise en page ───────── */
export function Page({ children, width = 'max-w-7xl' }) {
  return <div className={`px-4 py-5 sm:px-6 lg:px-8 lg:py-8 ${width} mx-auto space-y-5 sm:space-y-6`}>{children}</div>
}

export function PageHeader({ eyebrow, title, right, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
      <div className="min-w-0">
        {eyebrow && <p className="label mb-1">{eyebrow}</p>}
        <h1 className="text-2xl sm:text-[28px] font-extrabold text-white tracking-tight leading-tight">{title}</h1>
        {children}
      </div>
      {right}
    </div>
  )
}

export function Section({ title, right, children, className = '' }) {
  return (
    <section className={`card p-4 sm:p-5 ${className}`}>
      {(title || right) && (
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          {title && <h2 className="text-sm font-bold text-white">{title}</h2>}
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

/** Sélecteur segmenté du site. options = [[valeur, libellé], …] */
export function Seg({ value, onChange, options, className = '', label }) {
  return (
    <div className={`seg ${className}`} role="group" aria-label={label}>
      {options.map(([v, l]) => (
        <button key={String(v)} type="button" aria-pressed={value === v} onClick={() => onChange(v)}>{l}</button>
      ))}
    </div>
  )
}

export function Kpi({ label, value, sub, tone }) {
  const color = { blue: 'text-blue-t', green: 'text-green', red: 'text-red', amber: 'text-amber' }[tone] || 'text-white'
  return (
    <div className="kpi">
      <span>{label}</span>
      <b className={color}>{value ?? '—'}</b>
      {sub && <span className="!text-xs !text-tx3">{sub}</span>}
    </div>
  )
}

export function Field({ label, hint, children, className = '' }) {
  return (
    <label className={`flex flex-col gap-1.5 min-w-0 ${className}`}>
      <span className="label">{label}</span>
      {children}
      {hint && <span className="text-xs text-tx3">{hint}</span>}
    </label>
  )
}

export function Notice({ children, tone = 'muted' }) {
  const cls = tone === 'error' ? 'text-red' : 'text-tx3'
  return <div className={`card py-14 px-4 text-center text-sm ${cls}`}>{children}</div>
}

/** Message court sur une ligne (succès, erreur, info). */
export function Alert({ children, tone = 'info' }) {
  const cls = {
    info: 'border-white/10 bg-white/[0.03] text-tx2', success: 'border-green/30 bg-green/10 text-green',
    error: 'border-red/30 bg-red/10 text-red', warn: 'border-amber/30 bg-amber/10 text-amber',
  }[tone]
  return <div className={`rounded-xl border px-3.5 py-2.5 text-sm ${cls}`} role={tone === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null
  return (
    <div className="flex items-center gap-3 justify-center">
      <button className="btn-ghost btn-sm" onClick={() => onChange(page - 1)} disabled={page === 1}>← Préc.</button>
      <span className="font-mono text-xs text-tx3 tabular-nums">{page} / {pages}</span>
      <button className="btn-ghost btn-sm" onClick={() => onChange(page + 1)} disabled={page === pages}>Suiv. →</button>
    </div>
  )
}

/* ───────── Fenêtres ───────── */
function useEscape(onClose) {
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = '' }
  }, [onClose])
}

const CloseIcon = () => (
  <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>
)

/** Fenêtre centrée (plein écran bas sur mobile). */
export function Modal({ title, onClose, children, footer, width = 'max-w-lg' }) {
  useEscape(onClose)
  return (
    <div className="fixed inset-0 z-[60] flex items-end sm:items-center justify-center" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-black/70" onClick={onClose} />
      <div className={`relative w-full ${width} max-h-[92vh] flex flex-col bg-s1 border border-white/10 rounded-t-r2 sm:rounded-r2 shadow-2xl`}>
        <div className="flex items-center justify-between gap-3 px-5 py-4 border-b border-white/8">
          <h2 className="text-base font-bold text-white truncate">{title}</h2>
          <button onClick={onClose} className="p-1.5 -mr-1.5 text-tx2 hover:text-white" aria-label="Fermer"><CloseIcon /></button>
        </div>
        <div className="px-5 py-4 overflow-y-auto space-y-4">{children}</div>
        {footer && <div className="px-5 py-4 border-t border-white/8 flex flex-col-reverse sm:flex-row sm:justify-end gap-2">{footer}</div>}
      </div>
    </div>
  )
}

/** Panneau latéral droit (plein écran sur mobile) : fiche prospect. */
export function Drawer({ title, onClose, children, header }) {
  useEscape(onClose)
  return (
    <div className="fixed inset-0 z-50" role="dialog" aria-modal="true" aria-label={title}>
      <div className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div className="absolute inset-y-0 right-0 w-full sm:w-[560px] lg:w-[640px] bg-bg border-l border-white/10 flex flex-col shadow-2xl">
        <div className="flex items-start justify-between gap-3 px-4 sm:px-6 py-4 border-b border-white/8 bg-s1">
          <div className="min-w-0 flex-1">{header || <h2 className="text-lg font-extrabold text-white truncate">{title}</h2>}</div>
          <button onClick={onClose} className="p-1.5 -mr-1.5 text-tx2 hover:text-white shrink-0" aria-label="Fermer la fiche"><CloseIcon /></button>
        </div>
        <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-5">{children}</div>
      </div>
    </div>
  )
}

export function CopyButton({ text, label = 'Copier', className = 'btn-ghost btn-sm' }) {
  const [done, setDone] = useState(false)
  return (
    <button type="button" className={className} onClick={async () => {
      await navigator.clipboard.writeText(text)
      setDone(true); setTimeout(() => setDone(false), 1500)
    }}>{done ? 'Copié ✓' : label}</button>
  )
}

export function Spinner({ size = 14 }) {
  return (
    <svg className="animate-spin" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" aria-hidden="true">
      <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4M4.93 19.07l2.83-2.83M16.24 7.76l2.83-2.83"/>
    </svg>
  )
}

/* ───────── Hooks & formats ───────── */
export function useDebounced(value, delay = 300) {
  const [v, setV] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setV(value), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return v
}

/** Recharge quand une fiche prospect a changé ailleurs dans l'application. */
export function useOnChanged(callback) {
  useEffect(() => {
    window.addEventListener('fitted:changed', callback)
    return () => window.removeEventListener('fitted:changed', callback)
  }, [callback])
}

export function fmtNum(n) {
  if (n == null || n === '') return '—'
  n = Number(n)
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1).replace('.0', '') + 'M'
  if (n >= 10_000)    return Math.round(n / 1_000) + 'k'
  if (n >= 1_000)     return (n / 1_000).toFixed(1).replace('.0', '') + 'k'
  return String(n)
}
export const fmtInt = (n) => (n == null ? '—' : Number(n).toLocaleString('fr-FR'))
export const fmtPct = (n) => (n == null ? '—' : `${Number(n).toLocaleString('fr-FR', { maximumFractionDigits: 1 })} %`)

export function fmtDate(iso, withTime = false) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('fr-FR', withTime
    ? { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }
    : { day: '2-digit', month: 'short', year: 'numeric' })
}
export function timeAgo(iso) {
  if (!iso) return ''
  const diff = Date.now() - new Date(iso)
  if (diff < 60_000)     return 'à l’instant'
  if (diff < 3_600_000)  return `il y a ${Math.floor(diff / 60_000)} min`
  if (diff < 86_400_000) return `il y a ${Math.floor(diff / 3_600_000)} h`
  if (diff < 7 * 86_400_000) return `il y a ${Math.floor(diff / 86_400_000)} j`
  return fmtDate(iso)
}
export const prospectName = (kind, p) => (kind === 'brand' ? p.nom : creatorLabel(p))
