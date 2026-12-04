import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { isEmpty, screensOf } from '../../lib/forms-api'
import { Spinner } from '../ui'

const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
const KEYFRAMES = '@keyframes fadeUp{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}@media (prefers-reduced-motion:reduce){[class*=fadeUp]{animation:none!important}}'

/**
 * Formulaire à la Typeform : un écran par question (ou par petit groupe), barre de progression, clavier.
 * - Entrée : écran suivant (Ctrl+Entrée dans un texte long) ; lettres A, B, C… : choisir une réponse.
 * - preview : aperçu dans l'éditeur (rien n'est envoyé, l'écran de fin s'affiche directement).
 */
export default function FormRunner({ form, prefill = {}, onSubmit, onStart, preview = false, honeypot = null, compact = false }) {
  const screens = useMemo(() => screensOf(form.questions), [form.questions])
  const [answers, setAnswers] = useState(() => ({ ...prefill }))
  const [i, setI]             = useState(0)
  const [errors, setErrors]   = useState({})
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const [done, setDone]       = useState(false)
  const [trap, setTrap]       = useState('')
  const started = useRef(false)
  const t0 = useRef(Date.now())
  const box = useRef(null)
  const tu = form.tutoiement

  useEffect(() => { setI(x => Math.min(x, Math.max(0, screens.length - 1))) }, [screens.length])
  const screen = screens[i] || []
  const last = i === screens.length - 1

  // À chaque écran : le premier champ prend le focus (sans faire défiler la page sur mobile)
  useEffect(() => {
    if (preview) return
    const el = box.current?.querySelector('input:not([type=hidden]):not([type=checkbox]), textarea, [data-option]')
    el?.focus({ preventScroll: true })
  }, [i, preview])

  const set = useCallback((id, v) => {
    setAnswers(a => ({ ...a, [id]: v }))
    setErrors(e => ({ ...e, [id]: undefined }))
    setError('')
    if (!started.current && !preview) { started.current = true; onStart?.() }
  }, [onStart, preview])

  function check() {
    const errs = {}
    for (const q of screen) {
      const v = answers[q.id]
      if (q.required && isEmpty(v)) errs[q.id] = q.type === 'consent' ? (tu ? 'Coche la case pour continuer.' : 'Cochez la case pour continuer.') : (tu ? 'Réponds à cette question pour continuer.' : 'Répondez à cette question pour continuer.')
      else if (q.type === 'email' && v && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v)) errs[q.id] = 'Cette adresse ne semble pas valide.'
      else if (q.type === 'url' && v && !/^(https?:\/\/)?[^\s/]+\.[^\s]+$/i.test(v)) errs[q.id] = 'Ce lien ne semble pas valide.'
    }
    setErrors(errs)
    return Object.keys(errs).length === 0
  }

  async function next() {
    if (busy || !check()) return
    if (!last) { setI(i + 1); return }
    if (preview) { setDone(true); return }
    setBusy(true); setError('')
    try {
      const clean = Object.fromEntries(Object.entries(answers).filter(([, v]) => !isEmpty(v) || v === false))
      await onSubmit({ answers: clean, duration_s: Math.round((Date.now() - t0.current) / 1000), ...(honeypot ? { [honeypot]: trap } : {}) })
      setDone(true)
    } catch (e) {
      if (e.question) {
        const at = screens.findIndex(s => s.some(q => q.id === e.question))
        if (at >= 0) { setI(at); setErrors({ [e.question]: e.message }) }
        else setError(e.message)
      } else setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  // Clavier : Entrée = suivant, lettres = choix (écran d'une seule question à choix)
  function onKeyDown(e) {
    if (e.defaultPrevented || e.altKey || e.metaKey && e.key !== 'Enter') return
    const tag = e.target.tagName
    if (e.key === 'Enter') {
      if (tag === 'TEXTAREA' && !(e.ctrlKey || e.metaKey)) return
      if (tag === 'BUTTON' && e.target.dataset.nav) return
      if (tag === 'BUTTON' && e.target.dataset.option) return
      e.preventDefault(); next(); return
    }
    if (tag === 'INPUT' || tag === 'TEXTAREA' || e.ctrlKey) return
    const choice = screen.length === 1 && ['single', 'range', 'multiple'].includes(screen[0].type) ? screen[0] : null
    const k = LETTERS.indexOf(e.key.toUpperCase())
    if (choice && k >= 0 && k < choice.options.length) {
      e.preventDefault()
      pick(choice, choice.options[k].value)
    }
  }

  function pick(q, value) {
    if (q.type === 'multiple') {
      const cur = answers[q.id] || []
      set(q.id, cur.includes(value) ? cur.filter(v => v !== value) : [...cur, value])
      return
    }
    set(q.id, value)
    // Choix unique seul à l'écran : on avance tout seul, comme un Typeform
    if (screen.length === 1 && !last) setTimeout(() => setI(x => (x === i ? i + 1 : x)), 260)
  }

  if (done) return <EndScreen form={form} preview={preview} onRestart={preview ? () => { setDone(false); setI(0) } : null} />

  const pct = Math.round(((i) / Math.max(1, screens.length)) * 100)
  return (
    <div className="flex flex-col min-h-0" onKeyDown={onKeyDown}>
      <style>{KEYFRAMES}</style>
      <div className={`flex items-center gap-3 ${compact ? 'mb-4' : 'mb-6 sm:mb-8'}`}>
        <div className="flex-1 h-1.5 rounded-full bg-white/10 overflow-hidden" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}
             aria-label={`Question ${i + 1} sur ${screens.length}`}>
          <span className="block h-full rounded-full bg-blue transition-all duration-300" style={{ width: `${Math.max(4, pct)}%` }} />
        </div>
        <span className="font-mono text-xs text-tx3 tabular-nums shrink-0">{i + 1}/{screens.length}</span>
      </div>

      <div ref={box} key={i} className="space-y-7 animate-[fadeUp_.25s_ease-out]">
        {screen.map((q, n) => (
          <Question key={q.id} q={q} n={n} first={n === 0} solo={screen.length === 1} value={answers[q.id]} error={errors[q.id]}
                    onChange={(v) => set(q.id, v)} onPick={(v) => pick(q, v)} tu={tu} compact={compact} />
        ))}
      </div>

      {honeypot && (
        <div aria-hidden="true" className="absolute -left-[9999px] w-px h-px overflow-hidden">
          <label>Ne pas remplir<input type="text" name={honeypot} tabIndex={-1} autoComplete="off" value={trap} onChange={e => setTrap(e.target.value)} /></label>
        </div>
      )}

      {error && <p className="mt-5 rounded-xl border border-red/30 bg-red/10 text-red text-sm px-3.5 py-2.5" role="alert">{error}</p>}

      <div className={`${compact ? 'mt-6' : 'mt-8 sm:mt-10'} flex items-center gap-3`}>
        {i > 0 && (
          <button type="button" data-nav="1" className="btn-ghost min-h-[48px] sm:min-h-[44px] px-4" onClick={() => setI(i - 1)} aria-label="Question précédente">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m15 18-6-6 6-6" /></svg>
            <span className="hidden sm:inline">Précédent</span>
          </button>
        )}
        <button type="button" data-nav="1" className="btn-blue min-h-[48px] sm:min-h-[44px] flex-1 sm:flex-none sm:px-6 text-[15px]" onClick={next} disabled={busy}>
          {busy ? <><Spinner /> Envoi…</> : last ? (tu ? 'Envoyer mes réponses' : 'Envoyer mes réponses') : 'Suivant'}
        </button>
        <span className="hidden md:inline text-xs text-tx3">ou <kbd className="font-mono text-tx2">Entrée ↵</kbd></span>
      </div>
    </div>
  )
}

function Question({ q, n, first, solo, value, error, onChange, onPick, tu, compact }) {
  const id = `q-${q.id}`
  const big = solo && !compact
  return (
    <fieldset className="min-w-0 space-y-3" aria-describedby={error ? `${id}-err` : undefined}>
      {q.type !== 'consent' && (
        <legend className="w-full">
          <label htmlFor={['single', 'multiple', 'range'].includes(q.type) ? undefined : id}
                 className={`block font-extrabold text-white tracking-tight leading-snug ${big ? 'text-[22px] sm:text-[28px]' : first && !compact ? 'text-xl sm:text-2xl' : 'text-[17px] sm:text-lg'}`}>
            {q.label}{q.required && <span className="text-blue-l" aria-hidden="true"> *</span>}
          </label>
          {q.help && <p className="mt-1.5 text-sm text-tx2">{q.help}</p>}
          {q.type === 'multiple' && <p className="mt-1.5 text-sm text-tx3">{tu ? 'Plusieurs réponses possibles.' : 'Plusieurs réponses possibles.'}</p>}
        </legend>
      )}
      <Input q={q} id={id} value={value} onChange={onChange} onPick={onPick} tu={tu} />
      {error && <p id={`${id}-err`} className="text-sm text-red" role="alert">{error}</p>}
    </fieldset>
  )
}

const inputCls = 'w-full bg-transparent border-0 border-b-2 border-white/15 focus:border-blue rounded-none px-0.5 py-2.5 text-lg sm:text-xl text-white placeholder-tx3/70 outline-none transition-colors'

function Input({ q, id, value, onChange, onPick, tu }) {
  if (['single', 'multiple', 'range'].includes(q.type)) {
    const multi = q.type === 'multiple'
    return (
      <div className="grid gap-2 sm:max-w-xl" role={multi ? 'group' : 'radiogroup'} aria-label={q.label}>
        {q.options.map((o, k) => {
          const on = multi ? (value || []).includes(o.value) : value === o.value
          return (
            <button key={o.value} type="button" data-option="1" role={multi ? 'checkbox' : 'radio'} aria-checked={on}
              onClick={() => onPick(o.value)}
              className={`group flex items-center gap-3 w-full min-h-[52px] px-3 py-2.5 rounded-[14px] border text-left text-[15px] sm:text-base font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue/60 ${
                on ? 'border-blue bg-blue/15 text-white' : 'border-white/15 bg-white/[0.03] text-tx hover:border-white/30 hover:bg-white/[0.06]'}`}>
              <span className={`shrink-0 w-7 h-7 rounded-lg border font-mono text-xs flex items-center justify-center ${on ? 'border-blue bg-blue text-white' : 'border-white/20 text-tx2'}`}>
                {on ? <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12 5 5 9-10" /></svg> : LETTERS[k]}
              </span>
              <span className="min-w-0 break-words">{o.label}</span>
            </button>
          )
        })}
      </div>
    )
  }
  if (q.type === 'consent') {
    return (
      <label htmlFor={id} className={`flex items-start gap-3 rounded-[14px] border p-3.5 cursor-pointer transition-colors ${value ? 'border-blue/60 bg-blue/10' : 'border-white/15 bg-white/[0.03] hover:border-white/30'}`}>
        <input id={id} type="checkbox" checked={Boolean(value)} onChange={e => onChange(e.target.checked)}
               className="mt-0.5 w-5 h-5 shrink-0 accent-[#2E44FF]" />
        <span className="text-sm text-tx leading-relaxed">{q.label}{q.required && <span className="text-blue-l" aria-hidden="true"> *</span>}</span>
      </label>
    )
  }
  if (q.type === 'textarea') {
    return <textarea id={id} className={`${inputCls} min-h-[110px] resize-y text-base sm:text-lg`} value={value || ''} placeholder={q.placeholder || (tu ? 'Ta réponse…' : 'Votre réponse…')}
                     onChange={e => onChange(e.target.value)} maxLength={4000} />
  }
  const types = { email: 'email', phone: 'tel', url: 'url', number: 'text', date: 'date' }
  const modes = { email: 'email', phone: 'tel', url: 'url', number: 'numeric' }
  const auto = { email: 'email', phone: 'tel', url: 'url' }
  return (
    <input id={id} type={types[q.type] || 'text'} inputMode={modes[q.type]} autoComplete={auto[q.type] || 'off'}
      className={`${inputCls} ${q.type === 'date' ? '[color-scheme:dark] max-w-[260px]' : ''}`}
      value={value ?? ''} maxLength={q.type === 'text' ? 500 : 300}
      placeholder={q.placeholder || { email: 'nom@exemple.fr', phone: '06 00 00 00 00', url: 'exemple.fr', number: 'Ex. 12 000' }[q.type] || (tu ? 'Ta réponse…' : 'Votre réponse…')}
      onChange={e => onChange(e.target.value)} />
  )
}

function EndScreen({ form, preview, onRestart }) {
  return (
    <div className="py-6 sm:py-10 text-center space-y-5 animate-[fadeUp_.3s_ease-out]">
      <style>{KEYFRAMES}</style>
      <span className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-green/15 text-green">
        <svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12 5 5 9-10" /></svg>
      </span>
      <div className="space-y-2">
        <h2 className="text-2xl sm:text-[28px] font-extrabold text-white tracking-tight">{form.tutoiement ? 'Merci, c’est envoyé !' : 'Merci, c’est envoyé.'}</h2>
        <p className="text-[15px] text-tx2 max-w-md mx-auto leading-relaxed">{form.fin}</p>
      </div>
      {form.rendez_vous && (
        <div className="space-y-2 pt-1">
          <p className="text-sm text-tx3">{form.tutoiement ? 'Tu préfères fixer un moment tout de suite ?' : 'Vous préférez fixer un moment tout de suite ?'}</p>
          <a href={form.rendez_vous} target="_blank" rel="noreferrer noopener" className="btn-white min-h-[48px] sm:min-h-[44px]">Choisir un créneau</a>
        </div>
      )}
      {onRestart && <button type="button" className="btn-ghost btn-sm" onClick={onRestart}>Revoir l’aperçu</button>}
      {preview && <p className="text-xs text-tx3">Aperçu : rien n’a été envoyé.</p>}
    </div>
  )
}
