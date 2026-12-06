// Petits éléments propres à la page Séquences
import { dayLabel, stepDays } from '../../lib/templates'

export const TARGET_LABEL  = { brand: 'Marques', creator: 'Créateurs' }
export const CHANNEL_LABEL = { email: 'Email', instagram_dm: 'DM Instagram', linkedin: 'LinkedIn', whatsapp: 'WhatsApp', tiktok_dm: 'DM TikTok' }

const PATHS = {
  mail:    <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" /></>,
  dm:      <><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z" /></>,
  clock:   <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  up:      <path d="m6 15 6-6 6 6" />,
  down:    <path d="m6 9 6 6 6-6" />,
  trash:   <><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" /></>,
  plus:    <path d="M12 5v14M5 12h14" />,
  back:    <path d="M19 12H5M11 6l-6 6 6 6" />,
  spark:   <path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" />,
  users:   <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0M16 4.6a3.5 3.5 0 0 1 0 6.8M18 14.5a6.5 6.5 0 0 1 3.5 5.5" /></>,
  file:    <><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8Z" /><path d="M14 3v5h5" /></>,
}

export function Icon({ name, size = 16, className = '' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden="true">
      {PATHS[name]}
    </svg>
  )
}

/** Interrupteur (rôle switch), cible tactile de 40 px. */
export function Toggle({ checked, onChange, label, disabled, busy }) {
  return (
    <button
      type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled || busy}
      onClick={() => onChange(!checked)}
      className="group inline-flex items-center h-10 px-1 -mx-1 shrink-0 disabled:cursor-not-allowed disabled:opacity-60"
    >
      <span className={`relative w-11 h-6 rounded-full transition-colors ${checked ? 'bg-blue' : 'bg-white/15 group-hover:bg-white/20'}`}>
        <span className={`absolute top-0.5 left-0.5 w-5 h-5 rounded-full bg-white transition-transform ${checked ? 'translate-x-5' : ''}`} />
      </span>
    </button>
  )
}

/** Sélecteur segmenté comme <Seg>, avec des options désactivables : [valeur, libellé, raison si désactivé]. */
export function Choice({ value, onChange, options, label, className = '' }) {
  return (
    <div className={`seg ${className}`} role="group" aria-label={label}>
      {options.map(([v, l, why]) => (
        <button
          key={String(v)} type="button" aria-pressed={value === v} disabled={Boolean(why)} title={why || undefined}
          onClick={() => onChange(v)} className={why ? '!text-tx3 opacity-50 cursor-not-allowed' : ''}
        >{l}</button>
      ))}
    </div>
  )
}

/** Puces Cible et Canal. */
export function Tags({ target, canal }) {
  return (
    <>
      <span className="chip">{TARGET_LABEL[target] || target}</span>
      <span className="chip"><Icon name={canal === 'email' ? 'mail' : 'dm'} size={13} />{CHANNEL_LABEL[canal] || canal}</span>
    </>
  )
}

/** Calendrier des étapes : J0 · J+4 · J+8 */
export function Timeline({ steps, className = '' }) {
  const days = stepDays(steps)
  return (
    <span className={`inline-flex flex-wrap items-center gap-x-1.5 gap-y-1 font-mono text-xs tabular-nums ${className}`}>
      {days.map((d, i) => (
        <span key={i} className="inline-flex items-center gap-1.5">
          {i > 0 && <span className="w-3 h-px bg-white/20" aria-hidden="true" />}
          <span className="px-2 py-0.5 rounded-md bg-white/[0.06] text-tx">{dayLabel(d)}</span>
        </span>
      ))}
    </span>
  )
}

export const plural = (n, one, many = `${one}s`) => `${n} ${n > 1 ? many : one}`
