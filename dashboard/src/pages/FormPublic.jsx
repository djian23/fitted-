import { useCallback, useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import Logo from '../components/Logo'
import { Spinner } from '../components/ui'
import FormRunner from '../components/forms/FormRunner'
import { publicFormApi } from '../lib/forms-api'

/**
 * Page publique d'un formulaire, sans compte :
 * - /f/:token : lien personnel (pré-rempli, suivi ouvert → commencé → envoyé) ;
 * - /f/public/:slug : lien générique pour les leads entrants (site, bio Instagram).
 */
export default function FormPublic() {
  const { token, slug } = useParams()
  const isPublic = Boolean(slug)
  const [data, setData]   = useState(null)
  const [error, setError] = useState(null)       // { status, message }
  const startedRef = useRef(false)

  const load = useCallback(() => {
    setError(null)
    const p = isPublic ? publicFormApi.readPublic(slug) : publicFormApi.read(token)
    p.then(setData).catch(e => setError({ status: e.status, message: e.message }))
  }, [isPublic, slug, token])
  useEffect(load, [load])

  const form = data?.form
  useEffect(() => {
    document.title = form ? `${form.titre} · Fitted` : 'Fitted'
  }, [form])

  const onStart = useCallback(() => {
    if (isPublic || startedRef.current) return
    startedRef.current = true
    publicFormApi.start(token).catch(() => {})
  }, [isPublic, token])

  const onSubmit = useCallback(async (payload) => {
    if (isPublic) return publicFormApi.submitPublic(slug, { ...payload, ticket: data.ticket })
    return publicFormApi.submit(token, payload)
  }, [isPublic, slug, token, data])

  let content
  if (error) {
    content = error.status === 404
      ? <StateCard icon="link" title="Lien indisponible" text="Ce lien n’est pas valide ou n’est plus disponible. Vérifiez qu’il est complet, ou répondez simplement à l’email reçu." />
      : <StateCard icon="alert" tone="error" title="Le formulaire n’a pas pu s’afficher" text={error.message}
                   action={<button type="button" className="btn-ghost min-h-[44px]" onClick={load}>Réessayer</button>} />
  } else if (!data) {
    content = <p className="flex items-center justify-center gap-2 text-sm text-tx3 py-24"><Spinner /> Chargement…</p>
  } else if (data.state === 'done') {
    content = (
      <StateCard icon="check" tone="success" title={form.tutoiement ? 'Déjà répondu, merci !' : 'Déjà répondu, merci.'}
        text={form.tutoiement ? 'Tes réponses sont bien arrivées. On revient vers toi très vite.' : 'Vos réponses sont bien arrivées. Nous revenons vers vous très vite.'}
        action={form.rendez_vous && <a href={form.rendez_vous} target="_blank" rel="noreferrer noopener" className="btn-white min-h-[48px] sm:min-h-[44px]">Choisir un créneau</a>} />
    )
  } else if (data.state === 'expired') {
    content = (
      <StateCard icon="clock" title="Ce lien a expiré"
        text={form.tutoiement ? 'Ce lien personnel n’est plus valable. Tu peux encore nous répondre avec le formulaire ouvert à tous.' : 'Ce lien personnel n’est plus valable. Vous pouvez encore nous répondre avec le formulaire ouvert à tous, ou simplement répondre à l’email reçu.'}
        action={data.public_url && <a href={new URL(data.public_url).pathname} className="btn-blue min-h-[48px] sm:min-h-[44px]">Ouvrir le formulaire</a>} />
    )
  } else {
    content = (
      <>
        <div className="mb-7 sm:mb-9 space-y-2">
          <p className="label">{isPublic ? 'Formulaire' : form.tutoiement ? 'Pour toi' : 'Pour vous'}</p>
          <h1 className="text-[26px] sm:text-[34px] font-extrabold text-white tracking-tight leading-[1.15]">{form.titre}</h1>
          {form.intro && <p className="text-[15px] sm:text-base text-tx2 leading-relaxed max-w-xl">{form.intro}</p>}
        </div>
        <FormRunner form={form} prefill={data.prefill || {}} onStart={onStart} onSubmit={onSubmit} honeypot={data.honeypot || null} />
      </>
    )
  }

  return (
    <div className="min-h-[100dvh] bg-bg flex flex-col">
      <header className="sticky top-0 z-30 bg-bg/90 backdrop-blur border-b border-white/8">
        <div className="max-w-2xl mx-auto px-5 sm:px-6 h-14 flex items-center justify-between gap-3">
          <a href="https://fitted.fr" target="_blank" rel="noreferrer" aria-label="fitted.fr"><Logo size={24} tag={null} /></a>
          {data?.demo && <span className="badge bg-amber/15 text-amber">Démo</span>}
        </div>
      </header>
      <main className="flex-1 w-full max-w-2xl mx-auto px-5 sm:px-6 py-7 sm:py-12">
        {content}
      </main>
      <footer className="max-w-2xl w-full mx-auto px-5 sm:px-6 pb-8 pt-2 space-y-2">
        {form && (
          <p className="text-xs text-tx3 leading-relaxed">
            <span className="text-tx2 font-semibold">{form.tutoiement ? 'Tes données. ' : 'Vos données. '}</span>{form.rgpd.text}
          </p>
        )}
        <p className="text-xs text-tx3">
          Micro-influenceurs vérifiés, de 5 000 à 100 000 abonnés · <a href="https://fitted.fr" target="_blank" rel="noreferrer" className="font-mono text-tx2 hover:text-white">fitted.fr</a>
        </p>
      </footer>
    </div>
  )
}

const GLYPHS = {
  link:  <><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71" /><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71" /></>,
  alert: <><path d="M12 9v4M12 17h.01" /><circle cx="12" cy="12" r="9" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  check: <path d="m5 12 5 5 9-10" />,
}

function StateCard({ icon, tone, title, text, action }) {
  const color = tone === 'error' ? 'bg-red/15 text-red' : tone === 'success' ? 'bg-green/15 text-green' : 'bg-white/8 text-tx2'
  return (
    <section className="card p-7 sm:p-10 text-center space-y-4">
      <span className={`mx-auto flex h-14 w-14 items-center justify-center rounded-full ${color}`}>
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{GLYPHS[icon]}</svg>
      </span>
      <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">{title}</h1>
      <p className="text-sm text-tx2 max-w-md mx-auto leading-relaxed">{text}</p>
      {action && <div className="flex justify-center pt-1">{action}</div>}
    </section>
  )
}
