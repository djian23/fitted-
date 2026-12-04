import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import Logo from '../components/Logo'
import { Alert, Modal, Spinner } from '../components/ui'
import SignaturePad from '../components/contracts/SignaturePad'
import { DOC_CLS, fmtDateTime } from '../components/contracts/shared'
import { downloadDocument, openDocument, signApi } from '../lib/contracts-api'

/** Page publique de signature : accessible sans compte, avec le lien personnel reçu par email. */
export default function Sign() {
  const { token } = useParams()
  const [data, setData]   = useState(null)
  const [error, setError] = useState(null)       // { status, message }
  const [step, setStep]   = useState(1)          // 1 lire · 2 code · 3 signer · 4 terminé
  const [code, setCode]   = useState('')
  const [declining, setDeclining] = useState(false)

  const load = useCallback(() => {
    signApi.read(token)
      .then(d => { setData(d); setError(null) })
      .catch(e => setError({ status: e.status, message: e.message }))
  }, [token])
  useEffect(load, [load])
  useEffect(() => { window.scrollTo({ top: 0, behavior: 'smooth' }) }, [step])

  let content
  if (error) {
    content = error.status === 404 || !error.status
      ? <StateCard tone="muted" icon="link" title="Lien indisponible" text={error.status ? error.message : `Impossible de charger le document : ${error.message}`}
          action={!error.status && <button className="btn-ghost" onClick={load}>Réessayer</button>} />
      : <StateCard tone="error" icon="alert" title="Une erreur est survenue" text={error.message} />
  } else if (!data) {
    content = <p className="flex items-center justify-center gap-2 text-sm text-tx3 py-24"><Spinner /> Chargement du document…</p>
  } else if (data.state === 'sign' && step < 4) {
    content = (
      <>
        <Stepper step={step} />
        {step === 1 && <ReadStep data={data} onNext={() => setStep(2)} onDecline={() => setDeclining(true)} />}
        {step === 2 && <CodeStep token={token} data={data} code={code} setCode={setCode} onBack={() => setStep(1)}
                         onNext={() => setStep(3)} onLocked={load} />}
        {step === 3 && <SignStep token={token} data={data} code={code} onBack={() => setStep(2)}
                         onDone={(r) => { setData(d => ({ ...d, state: r.state, document: r.document })); setStep(4); load() }}
                         onCodeError={() => { setCode(''); setStep(2) }} onLocked={load} />}
      </>
    )
  } else {
    content = <Outcome token={token} data={data} justSigned={step === 4} onDecline={() => setDeclining(true)} />
  }

  return (
    <div className="min-h-screen bg-bg flex flex-col">
      <header className="sticky top-0 z-30 bg-bg/90 backdrop-blur border-b border-white/8">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 h-14 flex items-center justify-between gap-3">
          <Logo size={24} tag="Signature" />
          {data?.demo && <span className="badge bg-amber/15 text-amber">Démo</span>}
        </div>
      </header>
      <main className="flex-1 w-full max-w-3xl mx-auto px-4 sm:px-6 py-5 sm:py-8 space-y-5">
        {content}
      </main>
      <footer className="max-w-3xl w-full mx-auto px-4 sm:px-6 pb-8 pt-2 space-y-2">
        <p className="text-xs text-tx3 leading-relaxed">
          Signature électronique simple au sens du règlement eIDAS et des articles 1366 et 1367 du Code civil.
          Pour constituer la preuve de votre signature, Fitted enregistre la date et l’heure, votre adresse IP (conservée en interne, elle n’apparaît pas sur le document), votre navigateur,
          le nom saisi, votre signature et l’empreinte du document.
        </p>
        <a href="https://fitted.fr" target="_blank" rel="noreferrer" className="font-mono text-[11px] text-tx3 hover:text-tx2">fitted.fr</a>
      </footer>
      {declining && <DeclineModal token={token} onClose={() => setDeclining(false)}
        onDone={() => { setDeclining(false); load() }} />}
    </div>
  )
}

/* ───────── Étapes ───────── */
const STEPS = ['Lire', 'Code', 'Signer', 'Terminé']

function Stepper({ step }) {
  return (
    <ol className="grid grid-cols-4 gap-1.5" aria-label="Étapes de la signature">
      {STEPS.map((label, i) => {
        const n = i + 1, done = n < step, current = n === step
        return (
          <li key={label} className="min-w-0" aria-current={current ? 'step' : undefined}>
            <span className={`block h-1 rounded-full ${done || current ? 'bg-blue' : 'bg-white/10'}`} />
            <span className={`mt-1.5 flex items-center gap-1.5 text-xs font-bold ${current ? 'text-white' : done ? 'text-blue-l' : 'text-tx3'}`}>
              <span className="font-mono tabular-nums">{n}</span><span className="truncate">{label}</span>
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function Parties({ parties }) {
  return (
    <ul className="flex flex-wrap gap-2">
      {parties.map((p, i) => (
        <li key={i} className={`chip !py-1.5 ${p.signed ? '!border-green/30 !text-green' : ''}`}>
          <span className="text-tx3">{p.role_label}</span>
          <span className="font-semibold text-tx max-w-[180px] truncate">{p.nom}</span>
          {p.signed && <Check size={13} />}
        </li>
      ))}
    </ul>
  )
}

function ReadStep({ data, onNext, onDecline }) {
  const box = useRef(null)
  const [end, setEnd] = useState(false)
  const check = useCallback(() => {
    const el = box.current
    if (el && el.scrollTop + el.clientHeight >= el.scrollHeight - 24) setEnd(true)
  }, [])
  useEffect(() => { check() }, [check])
  const c = data.contract

  return (
    <section className="space-y-4">
      <div className="space-y-2">
        <p className="label">Document à signer</p>
        <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight leading-tight break-words">{c.titre}</h1>
        <p className="text-sm text-tx2">
          Bonjour {data.signer.nom}, lisez le document jusqu’au bout avant de le signer en tant que <b className="text-white">{data.signer.role_label}</b>.
        </p>
        <Parties parties={data.parties} />
      </div>

      <div className="card relative overflow-hidden">
        <div ref={box} onScroll={check} tabIndex={0} aria-label="Texte du contrat"
          className="max-h-[58vh] overflow-y-auto overscroll-contain px-4 sm:px-7 py-5 sm:py-6 focus:outline-none">
          <div className={DOC_CLS} dangerouslySetInnerHTML={{ __html: c.html }} />
          <p className="mt-6 pt-4 border-t border-white/8 font-mono text-[11px] text-tx3 break-all">
            Empreinte SHA-256 du document : {c.sha256}
          </p>
        </div>
        {!end && <div className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-s1 to-transparent" />}
      </div>

      <div className="space-y-2.5">
        <p className="text-xs text-tx3 font-mono">
          Envoyé le {fmtDateTime(c.sent_at)} · à signer avant le {fmtDateTime(c.expires_at)}
        </p>
        {!end && <p className="text-sm text-tx2">Faites défiler le document jusqu’en bas pour continuer.</p>}
        <div className="flex flex-col-reverse sm:flex-row sm:items-center sm:justify-between gap-2">
          <button type="button" className="text-sm text-tx3 hover:text-red underline underline-offset-2 min-h-[44px] sm:text-left" onClick={onDecline}>
            Refuser de signer
          </button>
          <button type="button" className="btn-blue min-h-[48px] sm:min-h-0" disabled={!end} onClick={onNext}>
            J’ai lu le document, continuer
          </button>
        </div>
      </div>
    </section>
  )
}

function CodeStep({ token, data, code, setCode, onBack, onNext, onLocked }) {
  const [sent, setSent]   = useState(data.signer.code_pending ? { email: data.signer.email, sends_left: data.signer.sends_left } : null)
  const [busy, setBusy]   = useState('')
  const [error, setError] = useState('')
  const input = useRef(null)

  async function request() {
    setBusy('send'); setError('')
    try {
      const r = await signApi.sendCode(token)
      setSent(r); setCode('')
      setTimeout(() => input.current?.focus(), 50)
    } catch (e) {
      setError(e.message)
      if (e.status === 423) onLocked()
    } finally { setBusy('') }
  }

  async function verify(e) {
    e?.preventDefault()
    setBusy('verify'); setError('')
    try {
      await signApi.verify(token, code)
      onNext()
    } catch (err) {
      setError(err.message)
      if (err.status === 423) onLocked()
    } finally { setBusy('') }
  }

  return (
    <section className="card p-5 sm:p-7 space-y-5">
      <div className="space-y-1.5">
        <h2 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">Vérifiez votre adresse email</h2>
        <p className="text-sm text-tx2">
          Nous vous envoyons un code à 6 chiffres à <b className="text-white font-mono break-all">{data.signer.email}</b>. Il est valable 10 minutes.
        </p>
      </div>

      {!sent ? (
        <button type="button" className="btn-blue w-full sm:w-auto min-h-[48px] sm:min-h-0" onClick={request} disabled={busy === 'send'}>
          {busy === 'send' ? <><Spinner /> Envoi…</> : 'Recevoir mon code'}
        </button>
      ) : (
        <form onSubmit={verify} className="space-y-4">
          {sent.demo_code && (
            <Alert tone="warn">Code démo : <b className="font-mono tracking-widest">{sent.demo_code}</b> (en démo, aucun email ne part).</Alert>
          )}
          <label className="block space-y-1.5">
            <span className="label">Code reçu par email</span>
            <input
              ref={input} className="input !text-center !text-2xl !font-mono !tracking-[0.5em] !py-3 max-w-[260px]"
              inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]*" maxLength={6} placeholder="••••••"
              value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0, 6))} aria-describedby="code-help"
            />
          </label>
          <p id="code-help" className="text-xs text-tx3">
            Rien reçu ? Regardez dans les courriers indésirables, ou demandez un nouveau code
            {typeof sent.sends_left === 'number' ? ` (encore ${Math.max(0, sent.sends_left)} possible${sent.sends_left > 1 ? 's' : ''} pendant 10 minutes)` : ''}.
          </p>
          <div className="flex flex-col sm:flex-row gap-2">
            <button type="submit" className="btn-blue min-h-[48px] sm:min-h-0" disabled={code.length !== 6 || Boolean(busy)}>
              {busy === 'verify' ? <><Spinner /> Vérification…</> : 'Valider le code'}
            </button>
            <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={request} disabled={Boolean(busy) || sent.sends_left === 0}>
              {busy === 'send' ? 'Envoi…' : 'Recevoir un nouveau code'}
            </button>
          </div>
        </form>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      <button type="button" className="text-sm text-tx3 hover:text-white min-h-[40px]" onClick={onBack}>← Relire le document</button>
    </section>
  )
}

function SignStep({ token, data, code, onBack, onDone, onCodeError, onLocked }) {
  const pad = useRef(null)
  const [nom, setNom]         = useState(data.signer.nom || '')
  const [drawn, setDrawn]     = useState(false)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')

  const missing = [nom.trim().length < 2 && 'votre nom', !drawn && 'votre signature', !consent && 'la case de consentement'].filter(Boolean)

  async function submit() {
    setBusy(true); setError('')
    try {
      const signature = pad.current.toDataURL()
      if (!signature) throw new Error('Signature trop lourde : efface-la et recommence plus simplement.')
      onDone(await signApi.sign(token, { code, nom: nom.trim(), signature, consent }))
    } catch (e) {
      setError(e.message)
      if (e.status === 423) onLocked()
      else if (/code/i.test(e.message) && e.status === 400) setTimeout(onCodeError, 1800)
    } finally { setBusy(false) }
  }

  return (
    <section className="card p-5 sm:p-7 space-y-5">
      <div className="space-y-1.5">
        <h2 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">Signez le document</h2>
        <p className="text-sm text-tx2 break-words">{data.contract.titre}</p>
      </div>
      <label className="block space-y-1.5">
        <span className="label">Votre prénom et nom</span>
        <input className="input" value={nom} onChange={e => setNom(e.target.value)} autoComplete="name" maxLength={120} />
      </label>
      <div className="space-y-1.5">
        <span className="label block">Votre signature</span>
        <SignaturePad ref={pad} onChange={setDrawn} />
      </div>
      <label className="flex items-start gap-3 rounded-[14px] border border-white/10 bg-s2 p-3.5 cursor-pointer">
        <input type="checkbox" className="mt-1 h-5 w-5 shrink-0 accent-[#2E44FF]" checked={consent} onChange={e => setConsent(e.target.checked)} />
        <span className="text-sm text-tx leading-snug">{data.consent}</span>
      </label>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="space-y-2">
        <button type="button" className="btn-blue w-full min-h-[52px] text-base" disabled={missing.length > 0 || busy} onClick={submit}>
          {busy ? <><Spinner /> Signature en cours…</> : 'Signer le document'}
        </button>
        {missing.length > 0 && <p className="text-xs text-tx3 text-center">Pour signer, il manque : {missing.join(', ')}.</p>}
      </div>
      <button type="button" className="text-sm text-tx3 hover:text-white min-h-[40px]" onClick={onBack}>← Retour au code</button>
    </section>
  )
}

/* ───────── Après la signature, et les autres états ───────── */
function Outcome({ token, data, justSigned, onDecline }) {
  const [busy, setBusy]   = useState('')
  const [error, setError] = useState('')
  const [reading, setReading] = useState(false)
  const name = (data.contract.titre || 'contrat').normalize('NFD').replace(/[^\w]+/g, '-').replace(/^-|-$/g, '').toLowerCase().slice(0, 60)

  async function run(what, fn) {
    setBusy(what); setError('')
    try { await fn() } catch (e) { setError(e.message) } finally { setBusy('') }
  }

  const s = data.state
  if (s === 'cancelled') return <StateCard tone="muted" icon="x" title="Document annulé" text="Fitted a annulé ce document : il n’y a plus rien à signer. Pour toute question, réponds à l’email reçu." />
  if (s === 'expired') return <StateCard tone="muted" icon="clock" title="Délai dépassé" text="Le délai pour signer ce document est dépassé. Demandez à l’équipe Fitted de vous envoyer un nouveau document." />
  if (s === 'declined') return <StateCard tone="muted" icon="x" title="Document refusé" text="Ce document a été refusé. L’équipe Fitted a été prévenue et reviendra vers vous si besoin." />
  if (s === 'locked') {
    return <StateCard tone="error" icon="lock" title="Signature bloquée"
      text="Trop de codes incorrects : par sécurité, la signature est bloquée. Demandez à l’équipe Fitted de vous envoyer un nouveau lien."
      action={<button type="button" className="text-sm text-tx3 hover:text-red underline underline-offset-2 min-h-[44px]" onClick={onDecline}>Refuser de signer</button>} />
  }

  const left = data.parties.filter(p => !p.signed).length
  const completed = s === 'completed'
  return (
    <section className="space-y-4">
      <div className="card p-6 sm:p-8 text-center space-y-4">
        <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-green/15 text-green"><Check size={28} /></span>
        <div className="space-y-1.5">
          <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
            {completed ? (justSigned ? 'C’est signé, merci.' : 'Document signé') : 'Votre signature est enregistrée'}
          </h1>
          <p className="text-sm text-tx2 max-w-md mx-auto">
            {completed
              ? 'Toutes les parties ont signé. Gardez une copie du document : il contient le certificat de signature.'
              : `Il manque encore ${left} signature${left > 1 ? 's' : ''}. Vous recevrez le document final par email dès que tout le monde aura signé.`}
          </p>
        </div>
        <div className="flex justify-center"><Parties parties={data.parties} /></div>
        {completed && (
          <div className="flex flex-col sm:flex-row justify-center gap-2 pt-1">
            <button type="button" className="btn-blue min-h-[48px] sm:min-h-0" disabled={Boolean(busy)}
              onClick={() => run('open', () => openDocument(() => signApi.documentHtml(token)))}>
              {busy === 'open' ? <><Spinner /> Ouverture…</> : 'Ouvrir le document signé'}
            </button>
            <button type="button" className="btn-ghost min-h-[48px] sm:min-h-0" disabled={Boolean(busy)}
              onClick={() => run('dl', () => downloadDocument(() => signApi.documentHtml(token), name))}>
              {busy === 'dl' ? 'Téléchargement…' : 'Télécharger'}
            </button>
          </div>
        )}
        {completed && <p className="text-xs text-tx3">Dans le document, « Enregistrer en PDF » vous permet d’en garder une copie en PDF.</p>}
        {error && <Alert tone="error">{error}</Alert>}
      </div>
      {data.contract.html && (
        <div className="card overflow-hidden">
          <button type="button" className="w-full flex items-center justify-between gap-3 px-5 py-4 text-left min-h-[52px]" onClick={() => setReading(r => !r)} aria-expanded={reading}>
            <span className="text-sm font-bold text-white break-words min-w-0">{data.contract.titre}</span>
            <span className="text-xs text-tx3 shrink-0">{reading ? 'Masquer' : 'Relire'}</span>
          </button>
          {reading && (
            <div className="px-4 sm:px-7 pb-6 border-t border-white/8 pt-5">
              <div className={DOC_CLS} dangerouslySetInnerHTML={{ __html: data.contract.html }} />
              <p className="mt-6 font-mono text-[11px] text-tx3 break-all">Empreinte SHA-256 : {data.contract.sha256}</p>
            </div>
          )}
        </div>
      )}
    </section>
  )
}

function DeclineModal({ token, onClose, onDone }) {
  const [motif, setMotif] = useState('')
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  async function submit() {
    setBusy(true); setError('')
    try { await signApi.decline(token, motif.trim()); onDone() } catch (e) { setError(e.message); setBusy(false) }
  }
  return (
    <Modal title="Refuser de signer" onClose={onClose} footer={<>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={onClose} disabled={busy}>Retour</button>
      <button type="button" className="btn-danger min-h-[44px] sm:min-h-0" onClick={submit} disabled={busy || motif.trim().length < 3}>
        {busy ? 'Envoi…' : 'Refuser le document'}
      </button>
    </>}>
      <p className="text-sm text-tx2">Le document ne pourra plus être signé. Dites en quelques mots pourquoi, l’équipe Fitted sera prévenue.</p>
      <label className="block space-y-1.5">
        <span className="label">Motif</span>
        <textarea className="input h-28 resize-y" value={motif} maxLength={1000} onChange={e => setMotif(e.target.value)}
          placeholder="Ex. le montant ne correspond pas à ce qui a été convenu" autoFocus />
      </label>
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

/* ───────── Petits éléments ───────── */
function StateCard({ tone, icon, title, text, action }) {
  const color = tone === 'error' ? 'bg-red/15 text-red' : 'bg-white/8 text-tx2'
  return (
    <section className="card p-6 sm:p-10 text-center space-y-4">
      <span className={`mx-auto flex h-14 w-14 items-center justify-center rounded-full ${color}`}><Glyph name={icon} /></span>
      <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">{title}</h1>
      <p className="text-sm text-tx2 max-w-md mx-auto">{text}</p>
      {action && <div className="flex justify-center">{action}</div>}
    </section>
  )
}

function Check({ size = 16 }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12 5 5 9-10" /></svg>
}

const GLYPHS = {
  link:  <><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" /></>,
  alert: <><path d="M12 9v4M12 17h.01" /><circle cx="12" cy="12" r="9" /></>,
  x:     <path d="M18 6 6 18M6 6l12 12" />,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  lock:  <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
}
function Glyph({ name }) {
  return <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{GLYPHS[name]}</svg>
}
