import { useCallback, useState } from 'react'
import { Alert, Spinner } from '../ui'

/** Erreur lisible : une panne réseau ne doit pas s'afficher en anglais. */
export function errText(e) {
  const msg = e?.message || ''
  if (e instanceof TypeError || /failed to fetch|networkerror|load failed/i.test(msg)) {
    return 'Impossible de joindre le CRM. Vérifie ta connexion et réessaie.'
  }
  return msg || 'Une erreur est survenue. Réessaie.'
}

/** État d'un formulaire : enregistrement en cours, message de réussite, d'attention ou d'erreur. */
export function useSave() {
  const [state, setState] = useState({ saving: false, ok: '', warn: '', error: '' })
  const run = useCallback(async (fn, ok = 'Enregistré.') => {
    setState({ saving: true, ok: '', warn: '', error: '' })
    try {
      const result = await fn()
      const done = typeof ok === 'function' ? ok(result) : ok
      setState({ saving: false, error: '', ...(typeof done === 'string' ? { ok: done, warn: '' } : { ok: '', warn: '', ...done }) })
      return true
    } catch (e) {
      setState({ saving: false, ok: '', warn: '', error: errText(e) })
      return false
    }
  }, [])
  const fail = useCallback((error) => setState({ saving: false, ok: '', warn: '', error }), [])
  return { ...state, run, fail }
}

/** Bas de formulaire : le bouton, puis le résultat de l'enregistrement. */
export function SaveBar({ state, label = 'Enregistrer', busy = 'Enregistrement…', disabled = false, why, holding = false, children }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-col sm:flex-row sm:flex-wrap sm:items-center gap-2 sm:gap-3">
        <button type="submit" className="btn-blue w-full sm:w-auto" disabled={state.saving || disabled}>
          {state.saving && !holding && <Spinner />}
          {state.saving && !holding ? busy : label}
        </button>
        {children}
        {disabled && why && <p className="text-xs text-tx3">{why}</p>}
      </div>
      {state.error && <Alert tone="error">{state.error}</Alert>}
      {state.ok && <Alert tone="success">{state.ok}</Alert>}
      {state.warn && <Alert tone="warn">{state.warn}</Alert>}
    </div>
  )
}

/** Petit bouton qui reste assez haut pour le doigt sur téléphone. */
export const SM = 'btn-sm !px-3 !py-1.5 !text-xs !rounded-[10px] min-h-[40px] sm:min-h-0'

/** Pastille d'état : vert = en place, ambre = à faire, rouge = en panne. */
export function StatePill({ tone = 'muted', children }) {
  const cls = {
    green: 'bg-green/15 text-green', amber: 'bg-amber/15 text-amber', red: 'bg-red/15 text-red',
    blue: 'bg-blue/15 text-blue-t', muted: 'bg-white/5 text-tx2',
  }[tone]
  const dot = { green: 'bg-green', amber: 'bg-amber', red: 'bg-red', blue: 'bg-blue-l', muted: 'bg-tx3' }[tone]
  return (
    <span className={`badge ${cls}`}>
      <span className={`w-1.5 h-1.5 rounded-full ${dot}`} aria-hidden="true" />
      {children}
    </span>
  )
}

/** Champ secret : jamais prérempli, jamais proposé par le navigateur. */
export function SecretInput({ value, onChange, saved = false, placeholder, ...rest }) {
  return (
    <input
      type="password" className="input" autoComplete="new-password" spellCheck={false}
      value={value} onChange={e => onChange(e.target.value)}
      placeholder={saved ? 'Déjà enregistré : laisse vide pour le garder' : placeholder}
      {...rest}
    />
  )
}

/** Lien vers un site extérieur. */
export function Ext({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="link inline-flex items-center gap-1">
      {children}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M7 17 17 7M8 7h9v9" />
      </svg>
    </a>
  )
}

/** Titre de section avec une phrase d'explication. */
export function SectionHead({ title, right, children }) {
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-extrabold text-white tracking-tight">{title}</h2>
        {right}
      </div>
      {children && <p className="text-sm text-tx2 max-w-2xl">{children}</p>}
    </div>
  )
}

/** Confirmation en deux temps, sans fenêtre du navigateur. */
export function ConfirmButton({ label, confirmLabel, question, onConfirm, busy = false, busyLabel = 'Un instant…', className = `btn-danger ${SM}` }) {
  const [asking, setAsking] = useState(false)
  if (busy) return <button type="button" className={className} disabled><Spinner size={12} />{busyLabel}</button>
  if (!asking) return <button type="button" className={className} onClick={() => setAsking(true)}>{label}</button>
  return (
    <span className="inline-flex flex-wrap items-center gap-2" role="group" aria-label={question}>
      <span className="text-xs text-tx2">{question}</span>
      <button type="button" className={`btn-danger ${SM}`} onClick={() => { setAsking(false); onConfirm() }}>{confirmLabel}</button>
      <button type="button" className={`btn-ghost ${SM}`} onClick={() => setAsking(false)}>Annuler</button>
    </span>
  )
}
