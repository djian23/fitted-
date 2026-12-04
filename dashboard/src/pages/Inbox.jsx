import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import EmailComposer from '../components/EmailComposer'
import { useProspect } from '../components/prospect-context'
import { Alert, Page, PageHeader, Pagination, Seg, SENTIMENT, SentimentBadge, Spinner, fmtDate, fmtInt, timeAgo, useOnChanged } from '../components/ui'

const PER_PAGE = 20

const VIEWS = [['inbound', 'Réponses reçues'], ['outbound', 'Envoyés'], ['all', 'Tous']]
const TONES = [
  ['', 'Toutes'], ['to_handle', 'À traiter', 'bg-blue'], ['positive', 'Positives', 'bg-green'], ['negative', 'Négatives', 'bg-red'],
  ['neutral', 'Neutres'], ['auto', 'Automatiques'], ['bounce', 'Rejets', 'bg-amber'],
]
const CHANNELS = { email: 'Email', instagram_dm: 'DM Instagram' }

// État d'un envoi
// « À traiter » n'est pas un classement : c'est un filtre (positives et neutres sans suite).
const toneQuery = (t) => (t === 'to_handle' ? { to_handle: true } : { sentiment: t })

const SEND_STATE = {
  queued:  { label: 'En file d’attente', cls: 'bg-blue/15 text-blue-t' },
  sent:    { label: 'Envoyé',            cls: 'bg-white/8 text-tx2' },
  failed:  { label: 'Échec',             cls: 'bg-red/15 text-red' },
  bounced: { label: 'Rejeté',            cls: 'bg-amber/15 text-amber' },
}

// Classements qu'on peut choisir à la main (libellé court sur mobile)
const CLASSES = [['positive', 'Positif'], ['negative', 'Négatif'], ['neutral', 'Neutre'], ['auto', 'Automatique', 'Auto']]

const whoOf = (m) => ({
  kind: m.brand_id ? 'brand' : m.creator_id ? 'creator' : null,
  id: m.brand_id || m.creator_id,
  name: m.brand_nom || (m.creator_handle ? `@${m.creator_handle}` : 'Prospect inconnu'),
})

export default function Inbox() {
  const [params, setParams] = useSearchParams()
  const view    = VIEWS.some(([v]) => v === params.get('view')) ? params.get('view') : 'inbound'
  const channel = CHANNELS[params.get('channel')] ? params.get('channel') : ''
  const tone    = view === 'inbound' && (SENTIMENT[params.get('tone')] || params.get('tone') === 'to_handle') ? params.get('tone') : ''
  const page    = Math.max(1, parseInt(params.get('page'), 10) || 1)

  const [messages, setMessages] = useState(null)   // null = premier chargement
  const [total, setTotal]       = useState(0)
  const [counts, setCounts]     = useState({})
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [flash, setFlash]       = useState(null)   // { tone, text }
  const [replyBusy, setReplyBusy] = useState(null)
  const [composer, setComposer] = useState(null)
  const lastRequest = useRef(0)

  // Les filtres vivent dans l'URL ; changer un filtre revient à la première page.
  function update(changes) {
    const next = new URLSearchParams(params)
    if (!('page' in changes)) next.delete('page')
    for (const [k, v] of Object.entries(changes)) {
      if (v && v !== 'inbound' && v !== 1) next.set(k, v); else next.delete(k)
    }
    if (changes.view && changes.view !== 'inbound') next.delete('tone')
    setParams(next, { replace: true })
  }

  const load = useCallback(() => {
    const request = ++lastRequest.current
    setLoading(true)
    api.messages({ direction: view === 'all' ? '' : view, type: channel, ...toneQuery(tone), limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => {
        if (request !== lastRequest.current) return
        setMessages(d.data); setTotal(d.total); setError('')
      })
      .catch(e => request === lastRequest.current && setError(e.message))
      .finally(() => request === lastRequest.current && setLoading(false))
  }, [view, channel, tone, page])

  // Nombre de réponses par ton (sert aussi de mini-statistiques de retours)
  const loadCounts = useCallback(() => {
    Promise.all(TONES.map(([t]) => api.messages({ direction: 'inbound', type: channel, ...toneQuery(t), limit: 1 }).then(d => [t, d.total])))
      .then(rows => setCounts(Object.fromEntries(rows)))
      .catch(() => {})
  }, [channel])

  useEffect(() => { load() }, [load])
  useEffect(() => { loadCounts() }, [loadCounts])
  useOnChanged(load)
  useOnChanged(loadCounts)

  const pages = Math.ceil(total / PER_PAGE)
  // Une page vidée par un reclassement : on revient à la dernière page qui existe.
  useEffect(() => {
    if (!loading && messages && messages.length === 0 && page > 1) update({ page: Math.max(1, pages) })
  }, [loading, messages, page, pages])   // eslint-disable-line react-hooks/exhaustive-deps

  async function classify(m, sentiment) {
    if (m.sentiment === sentiment) return
    setFlash(null)
    lastRequest.current++   // un chargement déjà parti ne doit pas effacer ce changement
    setMessages(list => list.map(x => (x.id === m.id ? { ...x, sentiment } : x)))
    try {
      await api.setSentiment(m.id, sentiment)
      setFlash({ tone: 'success', text: `${whoOf(m).name} : réponse classée « ${SENTIMENT[sentiment].label} ».` })
      notifyChanged()
    } catch (e) {
      setFlash({ tone: 'error', text: `Le classement n’a pas pu être modifié : ${e.message}` })
      load()
    }
  }

  // La liste ne contient pas l'adresse du prospect : on la lit dans sa fiche avant d'ouvrir la fenêtre.
  async function setHandled(m, handled) {
    try {
      await api.setHandled(m.id, handled)
      setFlash({ tone: 'success', text: handled ? `${whoOf(m).name} : réponse marquée comme traitée.` : `${whoOf(m).name} : réponse remise à traiter.` })
      notifyChanged()
    } catch (e) {
      setFlash({ tone: 'error', text: `Impossible de mettre à jour : ${e.message}` })
    }
  }

  async function reply(m) {
    const { kind, id, name } = whoOf(m)
    setReplyBusy(m.id); setFlash(null)
    try {
      const { prospect: p } = await api.prospect(kind, id)
      const to = kind === 'brand' ? (p.email_decideur || p.email_contact) : p.email
      if (!to) {
        setFlash({ tone: 'error', text: `${name} n’a pas d’adresse email. Ajoute-la dans sa fiche pour pouvoir répondre.` })
        return
      }
      const subject = (m.subject || '').trim()
      setComposer({ kind, id, to, name, subject: /^re\s*:/i.test(subject) ? subject : `Re: ${subject}`.trim() })
    } catch (e) {
      setFlash({ tone: 'error', text: e.message })
    } finally {
      setReplyBusy(null)
    }
  }

  const filtered = Boolean(tone || channel)
  const noun = view === 'inbound' ? ['réponse', 'réponses'] : view === 'outbound' ? ['envoi', 'envois'] : ['message', 'messages']

  return (
    <Page width="max-w-4xl">
      <PageHeader
        eyebrow="Échanges"
        title="Messages"
        right={messages && !error && (
          <span className="font-mono text-sm text-tx3 tabular-nums">{fmtInt(total)} {noun[total > 1 ? 1 : 0]}</span>
        )}
      />

      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Seg value={view} onChange={v => update({ view: v })} options={VIEWS} label="Messages à afficher" />
          <select className="select w-full sm:w-48" value={channel} onChange={e => update({ channel: e.target.value })} aria-label="Canal">
            <option value="">Tous les canaux</option>
            {Object.entries(CHANNELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </div>

        {view === 'inbound' && (
          <>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Ton de la réponse">
              {TONES.map(([t, label, dot]) => (
                <button
                  key={t} type="button" aria-pressed={tone === t} onClick={() => update({ tone: t })}
                  className={`inline-flex items-center gap-1.5 min-h-[40px] sm:min-h-[34px] px-3 rounded-full border text-[13px] font-bold transition-colors
                    ${tone === t ? 'bg-white border-white text-bg' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}
                >
                  {dot && <span className={`w-2 h-2 rounded-full ${dot}`} />}
                  {label}
                  {counts[t] != null && <span className="font-mono text-xs font-medium tabular-nums opacity-70">{fmtInt(counts[t])}</span>}
                </button>
              ))}
            </div>
            <p className="text-xs text-tx3 leading-relaxed">
              Changer le classement met aussi le prospect à jour : positif ou neutre → « Répondu », négatif → « Perdu »,
              automatique → rien. Un prospect déjà en RDV ou client ne bouge pas.
            </p>
          </>
        )}
      </div>

      {flash && <Alert tone={flash.tone}>{flash.text}</Alert>}

      {error ? (
        <Alert tone="error">
          Impossible de charger les messages : {error}{' '}
          <button type="button" className="font-bold underline underline-offset-2" onClick={load}>Réessayer</button>
        </Alert>
      ) : !messages ? (
        <div className="card py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement des messages…</div>
      ) : messages.length === 0 ? (
        <Empty view={view} filtered={filtered} onReset={() => update({ tone: '', channel: '' })} />
      ) : (
        <ul className={`space-y-3 transition-opacity ${loading ? 'opacity-60' : ''}`}>
          {messages.map(m => (
            <MessageCard key={m.id} m={m} onClassify={classify} onReply={reply} onHandled={setHandled} replyBusy={replyBusy === m.id} />
          ))}
        </ul>
      )}

      {messages && !error && (
        <Pagination page={page} pages={pages} onChange={p => { update({ page: p }); window.scrollTo(0, 0) }} />
      )}

      {composer && (
        <EmailComposer
          kind={composer.kind} id={composer.id} to={composer.to} name={composer.name} defaultSubject={composer.subject}
          onClose={() => setComposer(null)}
          onSent={() => setFlash({ tone: 'success', text: `Réponse à ${composer.name} mise en file d’attente : elle part dans la minute.` })}
        />
      )}
    </Page>
  )
}

function MessageCard({ m, onClassify, onReply, onHandled, replyBusy }) {
  const { open } = useProspect()
  const [expanded, setExpanded] = useState(false)
  const { kind, id, name } = whoOf(m)
  const inbound  = m.direction === 'inbound'
  const positive = inbound && m.sentiment === 'positive'
  const body     = m.body || ''
  // « Lire tout » apparaît si l'extrait est coupé à l'écran (selon la largeur) ou s'il cache des retours à la ligne.
  const bodyRef = useRef(null)
  const [clipped, setClipped] = useState(false)
  useLayoutEffect(() => {
    const el = bodyRef.current
    if (el && !expanded) setClipped(el.scrollHeight > el.clientHeight + 1)
  }, [body, expanded])
  const long = clipped || body.trim().includes('\n')
  const state    = SEND_STATE[m.status]
  const origin   = m.sequence_nom
    ? `Séquence « ${m.sequence_nom} »${m.step ? ` · étape ${m.step}` : ''}`
    : inbound ? '' : 'Écrit à la main, hors séquence'

  return (
    <li className={`card overflow-hidden ${positive ? '!border-green/40 bg-gradient-to-r from-green/[0.09] to-transparent' : ''}`}>
      <div className={`p-4 sm:p-5 ${positive ? 'border-l-[3px] border-l-green' : ''}`}>
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
          {kind ? (
            <button type="button" onClick={() => open(kind, id)} className="text-left text-base font-extrabold text-white tracking-tight hover:text-blue-t hover:underline underline-offset-2 break-words">
              {name}
            </button>
          ) : <span className="text-base font-bold text-tx2">{name}</span>}
          {kind && <span className="chip !py-0.5">{kind === 'brand' ? 'Marque' : 'Créateur'}</span>}
          {inbound ? <SentimentBadge sentiment={m.sentiment} /> : state && <span className={`badge ${state.cls}`}>{state.label}</span>}
          {inbound && m.to_handle && <span className="badge bg-blue/15 text-blue-t">À traiter</span>}
        </div>

        <p className="mt-1.5 flex items-center justify-between gap-3 font-mono text-xs text-tx3">
          <span className={`flex items-center gap-1.5 ${inbound ? 'text-green' : ''}`}>
            <DirectionIcon inbound={inbound} />
            {inbound ? 'Réponse reçue' : 'Envoyé'} · {CHANNELS[m.type] || m.type}
          </span>
          <time className="tabular-nums whitespace-nowrap" dateTime={m.at} title={fmtDate(m.at, true)}>{timeAgo(m.at)}</time>
        </p>

        {m.subject && <p className="mt-3 text-sm font-bold text-white break-words">{m.subject}</p>}
        <p ref={bodyRef} className={`text-sm text-tx2 break-words ${m.subject ? 'mt-1' : 'mt-3'} ${expanded ? 'whitespace-pre-wrap' : 'line-clamp-2'}`}>{body}</p>
        {long && (
          <button type="button" onClick={() => setExpanded(v => !v)} aria-expanded={expanded} className="link text-sm font-semibold py-1.5 -mb-1.5">
            {expanded ? 'Réduire' : 'Lire tout le message'}
          </button>
        )}

        {!inbound && m.error && (m.status === 'failed' || m.status === 'bounced') && (
          <p className="mt-3 text-sm text-red">
            {m.status === 'bounced' ? 'Adresse refusée' : 'L’envoi a échoué'} : {m.error}
          </p>
        )}
        {origin && <p className="mt-3 text-xs text-tx3">{origin}</p>}

        {inbound && (
          <div className="mt-4 pt-4 border-t border-white/8 flex flex-col sm:flex-row sm:items-center gap-3">
            <div className="flex-1 min-w-0">
              <p className="label !text-[10px] mb-1.5">Classement</p>
              <div className="grid grid-cols-4 sm:flex sm:flex-wrap gap-1.5" role="group" aria-label={`Classer la réponse de ${name}`}>
                {CLASSES.map(([s, label, short]) => {
                  const on = m.sentiment === s
                  return (
                    <button
                      key={s} type="button" aria-pressed={on} onClick={() => onClassify(m, s)}
                      title={s === 'auto' ? 'Réponse automatique : absence, accusé de réception…' : undefined}
                      className={`min-h-[40px] sm:min-h-[32px] px-1 sm:px-3 rounded-[10px] border text-xs font-bold transition-colors
                        ${on ? `${SENTIMENT[s].cls} border-current` : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}
                    >
                      {short ? <><span className="sm:hidden">{short}</span><span className="hidden sm:inline">{label}</span></> : label}
                    </button>
                  )
                })}
              </div>
            </div>
            <div className="flex gap-2 sm:self-end">
              {(m.to_handle || m.handled_at) && (
                <button type="button" className="btn-ghost flex-1 sm:flex-none" onClick={() => onHandled(m, !m.handled_at)}
                  title={m.handled_at ? 'Remettre cette réponse dans « À traiter »' : 'Retire la réponse de « À traiter » sans répondre'}>
                  {m.handled_at ? 'Remettre à traiter' : 'Traité'}
                </button>
              )}
              {m.type === 'email' && kind && (
                <button type="button" className={`${positive ? 'btn-blue' : 'btn-ghost'} flex-1 sm:flex-none`} onClick={() => onReply(m)} disabled={replyBusy}>
                  {replyBusy ? <Spinner /> : <ReplyIcon />} Répondre
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </li>
  )
}

function Empty({ view, filtered, onReset }) {
  if (filtered) {
    return (
      <div className="card py-12 px-5 text-center space-y-4">
        <p className="text-sm text-tx2">Aucun message ne correspond à ces filtres.</p>
        <button type="button" className="btn-ghost" onClick={onReset}>Effacer les filtres</button>
      </div>
    )
  }
  return (
    <div className="card py-12 px-5 text-center space-y-4">
      <p className="text-base font-bold text-white">
        {view === 'inbound' ? 'Aucune réponse pour l’instant' : view === 'outbound' ? 'Aucun envoi pour l’instant' : 'Aucun message pour l’instant'}
      </p>
      <p className="text-sm text-tx2 max-w-md mx-auto">
        {view === 'inbound'
          ? 'Dès qu’un prospect répond à un de tes emails, sa réponse arrive ici, déjà classée : positive, négative, neutre ou automatique.'
          : 'Les emails partent quand tu inscris des prospects à une séquence, ou quand tu écris depuis une fiche prospect.'}
      </p>
      <div className="flex flex-col sm:flex-row justify-center gap-2">
        <Link to="/prospects" className="btn-blue">Choisir des prospects</Link>
        <Link to="/sequences" className="btn-ghost">Voir les séquences</Link>
      </div>
    </div>
  )
}

const DirectionIcon = ({ inbound }) => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {inbound ? <path d="M17 7 7 17M7 8v9h9" /> : <path d="M7 17 17 7M8 7h9v9" />}
  </svg>
)

const ReplyIcon = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M9 14 4 9l5-5" /><path d="M4 9h10a6 6 0 0 1 6 6v4" />
  </svg>
)
