import { useState } from 'react'

/* ───────── Icônes (trait 2) ───────── */
const PATHS = {
  mail:     <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" /></>,
  sequence: <><path d="M4 6h10M4 12h16M4 18h7" /><path d="m17 16 3 2-3 2" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M3 10h18M8 3v4M16 3v4" /></>,
  match:    <><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1" /><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1" /></>,
  copy:     <><rect x="9" y="9" width="11" height="11" rx="2" /><path d="M5 15V6a2 2 0 0 1 2-2h9" /></>,
  check:    <path d="m5 12 5 5 9-10" />,
  out:      <path d="M7 17 17 7M9 7h8v8" />,
  in:       <path d="M17 7 7 17M15 17H7V9" />,
  note:     <><path d="M4 20h4L19 9l-4-4L4 16v4Z" /><path d="m13 7 4 4" /></>,
  status:   <><path d="M5 21V4" /><path d="M5 4h12l-2 4 2 4H5" /></>,
  dot:      <circle cx="12" cy="12" r="3" />,
  plus:     <path d="M12 5v14M5 12h14" />,
  pencil:   <><path d="M4 20h4L19 9l-4-4L4 16v4Z" /></>,
}

export function Icon({ name, size = 16 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
      {PATHS[name]}
    </svg>
  )
}

/** Petit bouton « copier » (email, téléphone, lien). */
export function CopyIcon({ text, label }) {
  const [state, setState] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setState('ok')
    } catch {
      setState('ko')
    }
    setTimeout(() => setState(''), 1500)
  }
  return (
    <button type="button" onClick={copy} aria-label={label} title={state === 'ko' ? 'Copie impossible' : label}
      className={`shrink-0 grid place-items-center w-10 h-10 sm:w-8 sm:h-8 -my-2 rounded-[10px] hover:bg-white/8 ${state === 'ok' ? 'text-green' : state === 'ko' ? 'text-red' : 'text-tx3 hover:text-white'}`}>
      <Icon name={state === 'ok' ? 'check' : 'copy'} size={15} />
    </button>
  )
}

/* ───────── Dates ───────── */
/** Date locale au format AAAA-MM-JJ (toISOString décalerait d'un jour la nuit). */
export function isoDay(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
export function inDays(n) {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return isoDay(d)
}
/** « AAAA-MM-JJ » → date locale (sans décalage de fuseau). */
export function parseDay(iso) {
  const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}
export function dayLong(iso) {
  const d = parseDay(iso)
  return isNaN(d) ? '' : d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })
}
export const dayShort = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' })

/** Échéance d'une relance : libellé + en retard ou non. */
export function dueInfo(iso) {
  const days = Math.round((parseDay(iso) - parseDay(isoDay())) / 86_400_000)
  const date = parseDay(iso).toLocaleDateString('fr-FR', { day: '2-digit', month: 'short' })
  if (days < 0)   return { late: true,  label: `En retard · ${date}` }
  if (days === 0) return { late: false, today: true, label: 'Aujourd’hui' }
  if (days === 1) return { late: false, label: 'Demain' }
  return { late: false, label: date }
}

/* ───────── Liens ───────── */
export const webUrl   = (v) => (/^https?:\/\//i.test(v) ? v : `https://${v}`)
export const webLabel = (v) => String(v).replace(/^https?:\/\//i, '').replace(/^www\./i, '').replace(/\/$/, '')
export const instaUrl = (handle) => `https://instagram.com/${encodeURIComponent(String(handle).replace(/^@/, ''))}`
export const telUrl   = (v) => `tel:${String(v).replace(/[^\d+]/g, '')}`

export function ExtLink({ href, children }) {
  return <a href={href} target="_blank" rel="noopener noreferrer" className="link break-all">{children}</a>
}
