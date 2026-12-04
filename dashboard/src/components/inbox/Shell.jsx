// Cadre de l'inbox, façon Gmail : barre du haut (titre, vue, grande recherche), puis sur ordinateur un seul panneau
// pleine hauteur avec la liste à gauche (défile seule) et l'élément ouvert en grand à droite (défile seul).
// Sur mobile : la liste, et l'élément ouvert en plein écran par-dessus.
import { useLayoutEffect, useRef, useState } from 'react'

/** Hauteur disponible sous le haut du cadre (bandeau démo compris), mesurée : le panneau remplit l'écran. */
function useFill() {
  const ref = useRef(null)
  const [top, setTop] = useState(0)
  useLayoutEffect(() => {
    const measure = () => { if (ref.current) setTop(Math.max(0, ref.current.getBoundingClientRect().top + window.scrollY)) }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])
  return [ref, top]
}

export default function InboxShell({ title = 'Inbox', switcher, search, counts, listHeader, list, reader, placeholder, open }) {
  const [ref, top] = useFill()
  return (
    <div ref={ref} style={{ '--inbox-top': `${top}px` }}
      className="px-3 sm:px-5 lg:px-6 py-4 lg:py-4 flex flex-col gap-3 lg:h-[calc(100dvh-var(--inbox-top))] lg:min-h-[560px] max-w-[1800px] mx-auto">
      {/* Barre du haut */}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2.5 shrink-0">
        <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">{title}</h1>
        {switcher}
        <div className="order-last w-full lg:order-none lg:w-auto lg:flex-1 lg:max-w-2xl">{search}</div>
        {counts && <span className="ml-auto font-mono text-xs sm:text-sm text-tx3 tabular-nums">{counts}</span>}
      </div>

      {/* Panneau : liste | lecture */}
      <div className="flex-1 min-h-0 lg:grid lg:grid-cols-[minmax(320px,380px)_minmax(0,1fr)] xl:grid-cols-[420px_minmax(0,1fr)]
                      lg:rounded-r2 lg:border lg:border-white/10 lg:bg-s1 lg:overflow-hidden">
        <section aria-label="Liste" className="min-w-0 flex flex-col lg:min-h-0 lg:border-r lg:border-white/8">
          <div className="shrink-0 space-y-2 pb-2 lg:pb-0 lg:space-y-0 lg:border-b lg:border-white/8">{listHeader}</div>
          <div className="flex-1 min-h-0 lg:overflow-y-auto overscroll-contain">{list}</div>
        </section>
        {open ? reader : (
          <div className="hidden lg:flex h-full items-center justify-center text-center px-8">{placeholder}</div>
        )}
      </div>
    </div>
  )
}

/** Grande recherche arrondie, comme celle de Gmail. */
export function SearchBar({ value, onChange, placeholder, label }) {
  return (
    <label className="relative block">
      <span className="sr-only">{label}</span>
      <svg className="absolute left-4 top-1/2 -translate-y-1/2 text-tx3 pointer-events-none" width="18" height="18" viewBox="0 0 24 24"
        fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
      </svg>
      <input type="search" value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder}
        className="w-full h-11 rounded-full bg-s2 border border-white/10 pl-11 pr-4 text-[15px] text-white placeholder:text-tx3
                   focus:outline-none focus:border-blue/60 focus:bg-s1" />
    </label>
  )
}

/** Onglets soulignés (dossiers, états) : défilent à l'horizontale sur petit écran. */
export function Tabs({ items, value, onChange, label }) {
  return (
    <div role="tablist" aria-label={label} className="flex overflow-x-auto -mx-3 px-3 sm:mx-0 sm:px-0 lg:px-2 border-b border-white/8 lg:border-0">
      {items.map(({ value: v, label: l, count, dot }) => {
        const on = v === value
        return (
          <button key={v || 'all'} type="button" role="tab" aria-selected={on} onClick={() => onChange(v)}
            className={`relative shrink-0 inline-flex items-center gap-1.5 px-3 min-h-[44px] text-[13px] font-bold transition-colors
              ${on ? 'text-white' : 'text-tx3 hover:text-tx'}`}>
            {dot && <span className={`w-1.5 h-1.5 rounded-full ${dot}`} aria-hidden="true" />}
            {l}
            {count != null && <span className="font-mono text-[11px] font-medium tabular-nums opacity-70">{count}</span>}
            {on && <span className="absolute left-2 right-2 bottom-0 h-0.5 rounded-full bg-blue" aria-hidden="true" />}
          </button>
        )
      })}
    </div>
  )
}

/** Petites pastilles de filtre (catégories, non lus…), sur une ligne qui défile. */
export function Pills({ children, label }) {
  return (
    <div role="group" aria-label={label} className="flex gap-1.5 overflow-x-auto -mx-3 px-3 sm:mx-0 sm:px-0 lg:px-3 lg:py-2 [&>*]:shrink-0">
      {children}
    </div>
  )
}

export function Pill({ active, onClick, children, count, dot }) {
  return (
    <button type="button" aria-pressed={active} onClick={onClick}
      className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full border text-xs font-bold transition-colors
        ${active ? 'bg-white border-white text-bg' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}>
      {dot && <span className="w-1.5 h-1.5 rounded-full bg-blue" aria-hidden="true" />}
      {children}
      {count != null && <span className="font-mono text-[11px] font-medium tabular-nums opacity-70">{count}</span>}
    </button>
  )
}

/** Date courte façon Gmail : heure aujourd'hui, « 3 déc. » cette année, sinon « 03/12/2025 ». */
export function mailDate(iso) {
  if (!iso) return ''
  const d = new Date(iso), now = new Date()
  if (d.toDateString() === now.toDateString()) return d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  const y = new Date(now); y.setDate(now.getDate() - 1)
  if (d.toDateString() === y.toDateString()) return 'Hier'
  if (d.getFullYear() === now.getFullYear()) return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
  return d.toLocaleDateString('fr-FR')
}

/** Pastille ronde avec l'initiale (expéditeur, prospect). */
export function Avatar({ name, size = 36 }) {
  const s = (name || '?').replace(/^[@"'\s]+/, '')
  const initial = (s[0] || '?').toUpperCase()
  let h = 0
  for (const ch of s) h = (h * 31 + ch.charCodeAt(0)) % 360
  return (
    <span aria-hidden="true" className="shrink-0 inline-flex items-center justify-center rounded-full font-bold text-white"
      style={{ width: size, height: size, fontSize: size * 0.42, background: `hsl(${h} 45% 38%)` }}>
      {initial}
    </span>
  )
}
