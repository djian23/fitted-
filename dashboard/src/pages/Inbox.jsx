import { forwardRef, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import { useProspect } from '../components/prospect-context'
import {
  Alert, Modal, SENTIMENT, SentimentBadge, Spinner, StatusBadge, fmtDate, fmtInt, statusLabel,
  useDebounced, useOnChanged,
} from '../components/ui'
import { conversationsApi as conv } from '../lib/conversations-api'
import { statusesOf } from '../lib/domains'
import { quickReplies } from '../lib/quick-replies'
import Mailbox from '../components/inbox/Mailbox'
import { AccountSelect, ViewSwitch, useMailSummary } from '../components/inbox/common'
import InboxShell, { Avatar, SearchBar, Tabs, mailDate } from '../components/inbox/Shell'

const PER_PAGE = 50

const STATES = [
  ['', 'Toutes'], ['to_handle', 'À traiter', 'bg-blue'], ['waiting', 'En attente'], ['scheduled', 'Relance prévue'],
  ['snoozed', 'Reportées'], ['done', 'Terminées'],
]
const CHANNELS = { email: 'Email', linkedin: 'LinkedIn', instagram_dm: 'DM Instagram', tiktok_dm: 'DM TikTok', whatsapp: 'WhatsApp', form: 'Formulaire' }
const KINDS = { brand: 'Marques', creator: 'Créateurs' }
const SENTIMENTS = { positive: 'Positif', neutral: 'Neutre', negative: 'Négatif', auto: 'Automatique', bounce: 'Rejet', none: 'Sans réponse' }

const SEND_STATE = {
  queued:  { label: 'En file', cls: 'bg-blue/15 text-blue-t' },
  sent:    { label: 'Envoyé', cls: 'bg-white/8 text-tx2' },
  bounced: { label: 'Rejeté', cls: 'bg-amber/15 text-amber' },
  failed:  { label: 'Erreur', cls: 'bg-red/15 text-red' },
}
const LOST_REASONS = ['Pas de budget', 'Travaille déjà avec une agence', 'Pas intéressé', 'Pas le bon moment', 'Hors cible']

const shortDate = (iso) => (iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '')
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const plusDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return isoDay(d) }
const plusMonths = (n) => { const d = new Date(); d.setMonth(d.getMonth() + n); return isoDay(d) }
const keyOf = (c) => `${c.kind}:${c.id}`

function stateBadge(c) {
  switch (c.state) {
    case 'to_handle': return { label: 'À traiter', cls: 'bg-blue/20 text-blue-t' }
    case 'waiting':   return { label: 'En attente', cls: 'bg-white/8 text-tx2' }
    case 'scheduled': return { label: `Relance prévue le ${shortDate(c.next?.at)}`, cls: 'bg-amber/15 text-amber' }
    case 'snoozed':   return { label: `Reportée jusqu’au ${shortDate(c.snoozed_until)}`, cls: 'bg-white/8 text-tx2' }
    default: {
      const why = c.unsubscribed ? 'désinscrit' : c.status === 'lost' ? 'perdu' : c.status === 'registered' ? 'inscrit' : 'signé'
      return { label: `Terminée · ${why}`, cls: c.status === 'lost' || c.unsubscribed ? 'bg-red/10 text-red' : 'bg-green/15 text-green' }
    }
  }
}

const typing = (el) => el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))

// Deux vues : « Conversations » (une par prospect) et « Boîte mail » (tous les emails reçus) : /inbox?vue=mail
export default function Inbox() {
  const [params] = useSearchParams()
  return params.get('vue') === 'mail' ? <Mailbox /> : <Conversations />
}

function Conversations() {
  const [params, setParams] = useSearchParams()
  const legacy = params.get('tone') === 'to_handle' ? 'to_handle' : ''      // ancien lien de la Vue d'ensemble
  const f = {
    state: STATES.some(([s]) => s && s === params.get('state')) ? params.get('state') : legacy,
    channel: CHANNELS[params.get('channel')] ? params.get('channel') : '',
    kind: KINDS[params.get('kind')] ? params.get('kind') : '',
    sentiment: SENTIMENTS[params.get('sentiment')] ? params.get('sentiment') : '',
  }
  const account = /^[0-9a-f-]{36}$/i.test(params.get('boite') || '') ? params.get('boite') : ''     // filtre « Boîte »
  const mail = useMailSummary()
  const selected = /^(brand|creator):[0-9a-f-]{36}$/i.test(params.get('c') || '') ? params.get('c') : ''
  const [search, setSearch] = useState(params.get('q') || '')
  const q = useDebounced(search.trim(), 300)

  const [list, setList] = useState(null)
  const [total, setTotal] = useState(0)
  const [counts, setCounts] = useState(null)
  const [limit, setLimit] = useState(PER_PAGE)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const lastRequest = useRef(0)

  const update = useCallback((changes) => {
    setParams(prev => {
      const next = new URLSearchParams(prev)
      next.delete('tone')
      for (const [k, v] of Object.entries(changes)) { if (v) next.set(k, v); else next.delete(k) }
      return next
    }, { replace: true })
  }, [setParams])

  useEffect(() => { if ((params.get('q') || '') !== q) update({ q }) }, [q])   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setLimit(PER_PAGE) }, [f.state, f.channel, f.kind, f.sentiment, q, account])

  const load = useCallback(() => {
    const request = ++lastRequest.current
    setLoading(true)
    conv.list({ ...f, q, limit, account })
      .then(d => {
        if (request !== lastRequest.current) return
        setList(d.data); setTotal(d.total); setCounts(d.counts); setError('')
      })
      .catch(e => request === lastRequest.current && setError(e.message))
      .finally(() => request === lastRequest.current && setLoading(false))
  }, [f.state, f.channel, f.kind, f.sentiment, q, limit, account])   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { load() }, [load])
  useOnChanged(load)

  const select = (c) => update({ c: c ? keyOf(c) : '' })
  const move = useCallback((step) => {
    if (!list?.length) return
    const i = list.findIndex(c => keyOf(c) === selected)
    const next = list[Math.max(0, Math.min(list.length - 1, i < 0 ? 0 : i + step))]
    if (next) {
      update({ c: keyOf(next) })
      document.getElementById(`conv-${next.id}`)?.scrollIntoView({ block: 'nearest' })
    }
  }, [list, selected, update])

  // Raccourcis clavier (ordinateur) : j / k pour naviguer ; r et e sont gérés par le fil ouvert.
  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(document.activeElement) || document.querySelector('[aria-modal="true"]')) return
      if (e.key === 'j') { e.preventDefault(); move(1) }
      if (e.key === 'k') { e.preventDefault(); move(-1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [move])

  const filtered = Boolean(f.state || f.channel || f.kind || f.sentiment || q || account)
  const [kind, id] = selected ? selected.split(':') : []
  const [showFilters, setShowFilters] = useState(Boolean(f.channel || f.kind || f.sentiment || account))

  const nFilters = [f.channel, f.kind, f.sentiment, account].filter(Boolean).length
  const listBody = error ? (
    <div className="p-3"><Alert tone="error">
      Impossible de charger les conversations : {error}{' '}
      <button type="button" className="font-bold underline underline-offset-2" onClick={load}>Réessayer</button>
    </Alert></div>
  ) : !list ? (
    <div className="py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement des conversations…</div>
  ) : list.length === 0 ? (
    <Empty filtered={filtered} onReset={() => { setSearch(''); update({ state: '', channel: '', kind: '', sentiment: '', q: '', boite: '' }) }} />
  ) : (
    <ul className={`card lg:bg-transparent lg:border-0 lg:rounded-none divide-y divide-white/[0.06] overflow-hidden transition-opacity ${loading ? 'opacity-60' : ''}`}>
      {list.map(c => <Row key={keyOf(c)} c={c} active={keyOf(c) === selected} onOpen={() => select(c)} />)}
      {total > list.length && (
        <li className="p-3">
          <button type="button" className="btn-ghost w-full" onClick={() => setLimit(l => l + PER_PAGE)} disabled={loading}>
            {loading ? <Spinner /> : null} Charger plus ({fmtInt(total - list.length)} restantes)
          </button>
        </li>
      )}
      <li className="hidden lg:block px-4 py-3 text-xs text-tx3">
        Raccourcis : <Kbd>j</Kbd> <Kbd>k</Kbd> naviguer · <Kbd>r</Kbd> répondre · <Kbd>e</Kbd> traité
      </li>
    </ul>
  )

  return (
    <InboxShell
      switcher={<ViewSwitch unread={mail.unread_nouveau} />}
      search={<SearchBar value={search} onChange={setSearch} label="Rechercher une conversation"
        placeholder="Rechercher un nom, un email, un message…" />}
      counts={counts && <>{fmtInt(counts.state.to_handle)} à traiter · {fmtInt(counts.state.all)} conversation{counts.state.all > 1 ? 's' : ''}</>}
      listHeader={<>
        <Tabs label="État des conversations" value={f.state} onChange={v => update({ state: v })}
          items={STATES.map(([s, label, dot]) => ({ value: s, label, dot, count: counts ? fmtInt(counts.state[s || 'all'] || 0) : null }))} />
        <div className="lg:px-3 lg:py-2 space-y-2">
          <button type="button" onClick={() => setShowFilters(v => !v)} aria-expanded={showFilters}
            className={`inline-flex items-center gap-1.5 h-8 px-3 rounded-full border text-xs font-bold transition-colors
              ${nFilters ? 'bg-blue/15 border-blue/40 text-blue-t' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}>
            <FilterIcon /> Filtres{nFilters ? ` · ${nFilters}` : ''}
          </button>
          {showFilters && (
            <div className="grid grid-cols-2 gap-2">
              <FacetSelect label="Canal" all="Tous les canaux" value={f.channel} options={CHANNELS} counts={counts?.channel} onChange={v => update({ channel: v })} />
              <FacetSelect label="Type" all="Marques et créateurs" value={f.kind} options={KINDS} counts={counts?.kind} onChange={v => update({ kind: v })} />
              <FacetSelect label="Ton" all="Tous les tons" value={f.sentiment} options={SENTIMENTS} counts={counts?.sentiment} onChange={v => update({ sentiment: v })} />
              <AccountSelect accounts={mail.accounts} value={account} onChange={v => update({ boite: v })} />
            </div>
          )}
        </div>
      </>}
      list={listBody}
      open={Boolean(selected)}
      reader={<Thread key={selected} kind={kind} id={id} onClose={() => select(null)} onChanged={load} onNext={() => move(1)} />}
      placeholder={(
        <div className="space-y-2 max-w-sm">
          <ChatIcon />
          <p className="text-base font-bold text-white">Aucune conversation ouverte</p>
          <p className="text-sm text-tx2">Clique sur une conversation à gauche : tous les échanges avec le prospect s’affichent ici (emails, DM, WhatsApp, notes, formulaires et contrats).</p>
        </div>
      )}
    />
  )
}

const FilterIcon = () => (
  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true"><path d="M4 6h16M7 12h10M10 18h4" /></svg>
)
const ChatIcon = () => (
  <svg className="mx-auto mb-2 text-tx3" width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z" />
  </svg>
)

const Kbd = ({ children }) => <kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded border border-white/15 bg-white/5 text-tx2">{children}</kbd>

function FacetSelect({ label, all, value, options, counts, onChange, className = '' }) {
  return (
    <select className={`select w-full min-w-0 ${className}`} value={value} onChange={e => onChange(e.target.value)} aria-label={label}>
      <option value="">{all}</option>
      {Object.entries(options).map(([v, l]) => (
        <option key={v} value={v}>{l}{counts ? ` (${counts[v] || 0})` : ''}</option>
      ))}
    </select>
  )
}

function Row({ c, active, onOpen }) {
  const badge = stateBadge(c)
  const inbound = c.last?.direction === 'inbound'
  const todo = c.state === 'to_handle'
  return (
    <li id={`conv-${c.id}`}>
      <button
        type="button" onClick={onOpen} aria-current={active ? 'true' : undefined}
        className={`w-full text-left pl-3 pr-4 py-2.5 flex gap-3 transition-colors min-w-0
          ${active ? 'bg-blue/15 shadow-[inset_3px_0_0_#2E44FF]' : todo ? 'bg-white/[0.035] hover:bg-white/[0.06]' : 'hover:bg-white/[0.04]'}`}
      >
        <span className="relative mt-0.5"><Avatar name={c.name} size={34} />
          {todo && <span className="absolute -left-1 -top-0.5 w-2.5 h-2.5 rounded-full bg-blue ring-2 ring-s1" aria-label="À traiter" />}
        </span>
        <span className="min-w-0 flex-1 flex flex-col gap-0.5">
          <span className="flex items-baseline gap-2 min-w-0">
            <span className={`truncate text-[14px] ${todo ? 'font-extrabold text-white' : 'font-semibold text-tx2'}`}>{c.name}</span>
            <span className="text-[11px] text-tx3 shrink-0">{c.kind === 'brand' ? 'Marque' : 'Créateur'}</span>
            <time className={`ml-auto shrink-0 text-[12px] tabular-nums ${todo ? 'text-white font-bold' : 'text-tx3'}`} dateTime={c.last?.at} title={fmtDate(c.last?.at, true)}>
              {mailDate(c.last?.at)}
            </time>
          </span>
          <span className={`truncate text-[13px] ${todo ? 'text-tx' : 'text-tx3'}`}>
            {!inbound && <span className="text-tx3">Vous : </span>}{c.last?.subject && c.last?.preview ? <><span className={todo ? 'font-bold text-white' : 'text-tx'}>{c.last.subject}</span> — {c.last.preview}</> : (c.last?.preview || c.last?.subject || '—')}
          </span>
          <span className="flex items-center gap-1.5 min-w-0 mt-0.5 overflow-hidden [&>*]:shrink-0">
            <span className={`badge !text-[10px] !py-0 ${badge.cls}`}>{badge.label}</span>
            {c.channels.map(ch => <span key={ch} className="badge !text-[10px] !py-0 bg-white/5 text-tx3">{CHANNELS[ch] || ch}</span>)}
            <SentimentBadge sentiment={c.sentiment} />
          </span>
        </span>
      </button>
    </li>
  )
}

function Empty({ filtered, onReset }) {
  if (filtered) {
    return (
      <div className="card py-12 px-5 text-center space-y-4">
        <p className="text-sm text-tx2">Aucune conversation ne correspond à ces filtres.</p>
        <button type="button" className="btn-ghost" onClick={onReset}>Effacer les filtres</button>
      </div>
    )
  }
  return (
    <div className="card py-12 px-5 text-center space-y-4">
      <p className="text-base font-bold text-white">Aucune conversation pour l’instant</p>
      <p className="text-sm text-tx2 max-w-md mx-auto">
        Dès que tu écris à un prospect ou qu’il te contacte, l’échange apparaît ici, avec ses réponses, ses relances et tes notes.
      </p>
      <div className="flex flex-col sm:flex-row justify-center gap-2">
        <Link to="/prospects" className="btn-blue">Choisir des prospects</Link>
        <Link to="/sequences" className="btn-ghost">Voir les séquences</Link>
      </div>
    </div>
  )
}

/* ───────── Fil d'une conversation ───────── */

function Thread({ kind, id, onClose, onChanged, onNext }) {
  const { open } = useProspect()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [flash, setFlash] = useState(null)
  const [busy, setBusy] = useState('')
  const [lostOpen, setLostOpen] = useState(false)
  const scroller = useRef(null)
  const composerRef = useRef(null)

  const load = useCallback(() => {
    conv.get(kind, id).then(d => { setData(d); setError('') }).catch(e => setError(e.message))
  }, [kind, id])
  useEffect(() => { load() }, [load])
  useOnChanged(load)

  // Mobile : le fil s'ouvre en plein écran, la page derrière ne défile plus.
  useEffect(() => {
    if (window.matchMedia('(min-width: 1024px)').matches) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [])

  useEffect(() => {
    const el = scroller.current
    if (el && data) el.scrollTop = el.scrollHeight
  }, [data?.items?.length])   // eslint-disable-line react-hooks/exhaustive-deps

  async function act(name, fn, ok) {
    setBusy(name); setFlash(null)
    try {
      await fn()
      if (ok) setFlash({ tone: 'success', text: ok })
      notifyChanged(); onChanged(); load()
      return true
    } catch (e) {
      setFlash({ tone: 'error', text: e.message })
      return false
    } finally {
      setBusy('')
    }
  }

  const c = data?.conversation
  const handled = () => act('handled', () => conv.handled(kind, id, true), 'Conversation marquée comme traitée.')

  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(document.activeElement) || document.querySelector('[aria-modal="true"]')) return
      if (e.key === 'r' && data?.reply?.channel) { e.preventDefault(); composerRef.current?.focus() }
      if (e.key === 'e' && c?.state === 'to_handle') { e.preventDefault(); handled().then(ok => ok && onNext()) }
      if (e.key === 'Escape' && !window.matchMedia('(min-width: 1024px)').matches) onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  return (
    <section
      aria-label={c ? `Conversation avec ${c.name}` : 'Conversation'}
      className="fixed inset-0 z-40 bg-bg flex flex-col lg:z-auto lg:inset-auto lg:bg-transparent lg:static lg:h-full lg:min-h-0 lg:overflow-hidden"
    >
      {/* En-tête */}
      <header className="shrink-0 border-b border-white/8 bg-s1 lg:bg-transparent px-3 sm:px-6 py-3 lg:py-4 space-y-2.5">
        <div className="flex items-start gap-3 min-w-0">
          <button type="button" onClick={onClose} className="lg:hidden p-2 -ml-1 text-tx2 hover:text-white shrink-0" aria-label="Retour aux conversations">
            <BackIcon />
          </button>
          <div className="min-w-0 flex-1">
            {c ? (
              <>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-w-0">
                  <button type="button" onClick={() => open(kind, id)} className="text-left text-xl sm:text-2xl font-bold text-white tracking-tight hover:text-blue-t hover:underline underline-offset-2 break-words min-w-0"
                    title="Ouvrir la fiche">
                    {c.name}
                  </button>
                  <span className="chip !py-0.5">{kind === 'brand' ? 'Marque' : 'Créateur'}</span>
                  <StatusBadge status={c.status} />
                  <span className={`badge ${stateBadge(c).cls}`}>{stateBadge(c).label}</span>
                </div>
                <SequenceLine data={data} />
              </>
            ) : <p className="text-lg font-bold text-tx2 py-1">{error ? 'Conversation' : 'Chargement…'}</p>}
          </div>
        </div>
        {c && <Actions kind={kind} id={id} data={data} busy={busy} act={act} onHandled={handled} onLost={() => setLostOpen(true)} />}
      </header>

      {/* Échanges */}
      <div ref={scroller} className="flex-1 overflow-y-auto overscroll-contain px-3 sm:px-6 lg:px-8 py-4 lg:py-5 space-y-3">
        {error ? (
          <Alert tone="error">Impossible de charger la conversation : {error}</Alert>
        ) : !data ? (
          <div className="py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement du fil…</div>
        ) : data.items.length === 0 ? (
          <p className="py-14 text-center text-sm text-tx3">Aucun échange avec ce prospect pour l’instant.</p>
        ) : (
          <Items items={data.items} name={c.name} onClassified={() => { notifyChanged(); onChanged(); load() }} />
        )}
      </div>

      {flash && <div className="shrink-0 px-3 sm:px-5 pt-3"><Alert tone={flash.tone}>{flash.text}</Alert></div>}
      {data && <Composer ref={composerRef} kind={kind} id={id} data={data} onSent={(text) => { setFlash({ tone: 'success', text }); notifyChanged(); onChanged(); load() }} />}

      {lostOpen && c && (
        <LostModal name={c.name} onClose={() => setLostOpen(false)}
          onConfirm={(motif) => act('lost', () => conv.lost(kind, id, motif), `${c.name} : marqué perdu, relances arrêtées.`).then(ok => ok && setLostOpen(false))} />
      )}
    </section>
  )
}

function SequenceLine({ data }) {
  const active = data.sequences.find(s => s.status === 'active' && s.active)
  const next = data.conversation.next
  const parts = []
  if (active) {
    const label = active.current_step + 1 <= 1 ? 'Premier message' : `Relance ${active.current_step}`
    parts.push(<span key="s">Séquence « {active.nom} »{active.next_send_at ? ` · ${label} prévue le ${fmtDate(active.next_send_at, true)}` : ''}</span>)
  } else {
    parts.push(<span key="s">Aucune séquence en cours</span>)
  }
  if (next?.kind === 'task') parts.push(<span key="t">Tâche le {shortDate(next.at)} : {next.title}</span>)
  return <p className="mt-1 text-xs text-tx3 flex flex-col sm:flex-row sm:flex-wrap sm:gap-x-3 gap-y-0.5 break-words">{parts}</p>
}

function Actions({ kind, id, data, busy, act, onHandled, onLost }) {
  const c = data.conversation
  const [menu, setMenu] = useState(false)
  const [custom, setCustom] = useState('')
  const menuRef = useRef(null)
  const hasActive = data.sequences.some(s => s.status === 'active')
  const options = statusesOf(kind).includes(c.status) ? statusesOf(kind) : [c.status, ...statusesOf(kind)]

  useEffect(() => {
    if (!menu) return
    const close = (e) => { if (!menuRef.current?.contains(e.target)) setMenu(false) }
    const esc = (e) => e.key === 'Escape' && setMenu(false)
    document.addEventListener('mousedown', close); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', close); document.removeEventListener('keydown', esc) }
  }, [menu])

  const snooze = (until, label) => {
    setMenu(false)
    act('snooze', () => conv.snooze(kind, id, until), until ? `Conversation reportée ${label}.` : 'Conversation sortie du report.')
  }

  return (
    <div className="flex items-center gap-2 overflow-x-auto -mx-3 px-3 pb-0.5 sm:mx-0 sm:px-0 sm:flex-wrap sm:overflow-visible [&>*]:shrink-0">
      {c.state === 'to_handle' ? (
        <button type="button" className="btn-blue btn-sm" onClick={onHandled} disabled={!!busy} aria-keyshortcuts="e"
          title="Retire la conversation de « À traiter » sans répondre (raccourci : e)">
          {busy === 'handled' ? <Spinner /> : <CheckIcon />} Traité
        </button>
      ) : c.count > 0 && c.state !== 'done' && (
        <button type="button" className="btn-ghost btn-sm" disabled={!!busy}
          onClick={() => act('handled', () => conv.handled(kind, id, false), 'Conversation remise à traiter.')}>
          Remettre à traiter
        </button>
      )}

      <div className="relative" ref={menuRef}>
        <button type="button" className="btn-ghost btn-sm" aria-haspopup="menu" aria-expanded={menu} onClick={() => setMenu(v => !v)} disabled={!!busy}>
          {busy === 'snooze' ? <Spinner /> : <ClockIcon />} Reporter
        </button>
        {menu && (
          <div role="menu" className="fixed inset-x-3 top-40 z-50 sm:absolute sm:inset-x-auto sm:left-0 sm:top-full sm:mt-1.5 sm:z-20 sm:w-60 card !bg-s2 p-1.5 shadow-2xl">
            {[['3 jours', plusDays(3)], ['1 semaine', plusDays(7)], ['1 mois', plusMonths(1)]].map(([label, d]) => (
              <button key={label} type="button" role="menuitem" onClick={() => snooze(d, `de ${label}`)}
                className="w-full flex justify-between gap-3 px-3 py-2.5 rounded-[10px] text-sm text-tx hover:bg-white/5">
                <span>{label}</span><span className="text-tx3 text-xs font-mono">{shortDate(d)}</span>
              </button>
            ))}
            <form className="flex gap-1.5 p-1.5 border-t border-white/8 mt-1" onSubmit={e => { e.preventDefault(); custom && snooze(custom, `jusqu’au ${shortDate(custom)}`) }}>
              <input type="date" className="input !py-1.5 !text-sm min-w-0 flex-1" min={plusDays(1)} value={custom}
                onChange={e => setCustom(e.target.value)} aria-label="Reporter jusqu’à une date" />
              <button type="submit" className="btn-blue btn-sm" disabled={!custom}>OK</button>
            </form>
            {c.snoozed_until && (
              <button type="button" role="menuitem" onClick={() => snooze(null)} className="w-full text-left px-3 py-2.5 rounded-[10px] text-sm text-tx2 hover:bg-white/5">
                Annuler le report
              </button>
            )}
          </div>
        )}
      </div>

      {hasActive && (
        <button type="button" className="btn-ghost btn-sm" disabled={!!busy}
          onClick={() => act('stop', () => conv.stopSequence(kind, id), 'Séquence arrêtée : plus aucune relance automatique.')}>
          {busy === 'stop' ? <Spinner /> : null} Arrêter la séquence
        </button>
      )}

      <select className="select !py-1.5 !text-sm w-auto max-w-[11rem]" value={c.status} aria-label="Changer le statut"
        disabled={!!busy}
        onChange={e => {
          const s = e.target.value
          if (s === 'lost') return onLost()
          act('status', () => api.updateProspect(kind, id, { status: s }), `Statut : ${statusLabel(s)}.`)
        }}>
        {options.map(s => <option key={s} value={s}>{statusLabel(s)}</option>)}
      </select>

      {c.status !== 'lost' && (
        <button type="button" className="btn-ghost btn-sm !text-red" onClick={onLost} disabled={!!busy}>Marquer perdu</button>
      )}
    </div>
  )
}

function LostModal({ name, onClose, onConfirm }) {
  const [motif, setMotif] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e?.preventDefault()
    if (!motif.trim()) return
    setBusy(true)
    await onConfirm(motif.trim())
    setBusy(false)
  }
  return (
    <Modal title={`Marquer ${name} comme perdu`} onClose={onClose} footer={<>
      <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
      <button type="button" className="btn-danger" onClick={submit} disabled={!motif.trim() || busy}>{busy ? <Spinner /> : null} Marquer perdu</button>
    </>}>
      <form onSubmit={submit} className="space-y-3">
        <label className="label block" htmlFor="lost-motif">Motif</label>
        <input id="lost-motif" className="input w-full" value={motif} onChange={e => setMotif(e.target.value)} maxLength={300} autoFocus
          placeholder="Ex. : budget déjà engagé cette année" />
        <div className="flex flex-wrap gap-1.5">
          {LOST_REASONS.map(r => (
            <button key={r} type="button" className={`chip ${motif === r ? '!border-white/40 !text-white' : ''}`} onClick={() => setMotif(r)}>{r}</button>
          ))}
        </div>
        <p className="text-xs text-tx3">Les relances automatiques sont arrêtées et la conversation passe dans « Terminées ».</p>
      </form>
    </Modal>
  )
}

/* ───────── Éléments du fil ───────── */

function dayLabel(iso) {
  const d = new Date(iso), today = new Date()
  const diff = Math.round((new Date(today.toDateString()) - new Date(d.toDateString())) / 86_400_000)
  if (diff === 0) return 'Aujourd’hui'
  if (diff === 1) return 'Hier'
  return d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', ...(d.getFullYear() !== today.getFullYear() ? { year: 'numeric' } : {}) })
}

function Items({ items, name, onClassified }) {
  let day = '', subject = ''
  return items.map(it => {
    const label = dayLabel(it.at)
    const sep = label !== day
    day = label
    let showSubject = false
    if (it.type === 'message' && it.subject) {
      const bare = it.subject.replace(/^((re|tr|fwd?)\s*:\s*)+/i, '').replace(/^réponse automatique\s*:\s*/i, '').trim()
      showSubject = bare !== subject
      subject = bare
    }
    return (
      <div key={`${it.type}-${it.id}`} className="space-y-3">
        {sep && <p className="text-center text-[11px] font-bold uppercase tracking-wider text-tx3 pt-2 first-letter:uppercase">{label}</p>}
        {it.type === 'message' ? <Bubble m={it} name={name} showSubject={showSubject} onClassified={onClassified} />
          : it.type === 'form' ? <FormCard f={it} />
          : ['note', 'call', 'whatsapp'].includes(it.type) ? <NoteCard n={it} />
          : <EventLine e={it} />}
      </div>
    )
  })
}

function Bubble({ m, name, showSubject, onClassified }) {
  const out = m.direction === 'outbound'
  const [quote, setQuote] = useState(false)
  const [footer, setFooter] = useState(false)
  const st = out ? SEND_STATE[m.status] : null
  const time = new Date(m.at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
  return (
    <div className={`flex ${out ? 'justify-end' : 'justify-start'}`}>
      <article className={`max-w-[92%] sm:max-w-[80%] min-w-0 rounded-2xl px-4 py-3 border ${out
        ? 'bg-blue/12 border-blue/30 rounded-br-md' : 'bg-s2 border-white/10 rounded-bl-md'}
        ${!out && m.sentiment === 'positive' ? '!border-green/40' : ''}`}>
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] text-tx3 mb-1.5">
          <span className="font-bold text-tx2">{out ? 'Vous' : name}</span>
          <span>{CHANNELS[m.channel] || m.channel}</span>
          {m.channel === 'email' && m.mailbox && <span className="break-all">{out ? 'depuis' : 'sur'} {m.mailbox}</span>}
          {m.variant === 'invitation' && <span className="badge bg-blue/15 text-blue-t !text-[10px]">Invitation</span>}
          {m.step_label && <span className="badge bg-white/5 text-tx2 !text-[10px]">{m.step_label}</span>}
          <time className="font-mono tabular-nums" dateTime={m.at} title={fmtDate(m.at, true)}>{time}</time>
          {st && <span className={`badge !text-[10px] ${st.cls}`}>{st.label}</span>}
          {!out && <SentimentBadge sentiment={m.sentiment} />}
        </p>
        {showSubject && <p className="text-sm font-bold text-white break-words mb-1">{m.subject}</p>}
        <p className="text-sm text-tx whitespace-pre-wrap break-words">{m.body || (m.quoted ? '' : '—')}</p>
        {m.quoted && (
          <>
            <button type="button" className="link text-xs font-semibold mt-2" aria-expanded={quote} onClick={() => setQuote(v => !v)}>
              {quote ? 'Masquer le message cité' : 'Afficher le message cité'}
            </button>
            {quote && <p className="mt-2 pl-3 border-l-2 border-white/15 text-xs text-tx3 whitespace-pre-wrap break-words">{m.quoted}</p>}
          </>
        )}
        {m.footer && (
          <>
            <button type="button" className="block link text-xs font-semibold mt-2" aria-expanded={footer} onClick={() => setFooter(v => !v)}>
              {footer ? 'Masquer la mention de bas de message' : 'Afficher la mention de bas de message'}
            </button>
            {footer && <p className="mt-2 text-xs text-tx3 whitespace-pre-wrap break-words">{m.footer}</p>}
          </>
        )}
        {out && m.error && (m.status === 'failed' || m.status === 'bounced') && (
          <p className="mt-2 text-xs text-red">{m.status === 'bounced' ? 'Adresse refusée' : 'L’envoi a échoué'} : {m.error}</p>
        )}
        {!out && m.channel !== 'form' && <Classify m={m} onClassified={onClassified} />}
      </article>
    </div>
  )
}

// Reclasser une réponse reçue : met aussi le statut du prospect à jour (comme avant dans Messages).
function Classify({ m, onClassified }) {
  const [busy, setBusy] = useState(false)
  return (
    <label className="mt-2 flex items-center gap-2 text-[11px] text-tx3">
      Classement
      <select className="bg-transparent border border-white/10 rounded-md px-1.5 py-0.5 text-[11px] text-tx2" value={m.sentiment || ''} disabled={busy}
        onChange={async e => {
          setBusy(true)
          try { await api.setSentiment(m.id, e.target.value); onClassified() } finally { setBusy(false) }
        }}>
        {!m.sentiment && <option value="">—</option>}
        {['positive', 'neutral', 'negative', 'auto'].map(s => <option key={s} value={s}>{SENTIMENT[s].label}</option>)}
      </select>
    </label>
  )
}

const NOTE_LABEL = { note: 'Note', call: 'Appel', whatsapp: 'WhatsApp' }

function NoteCard({ n }) {
  return (
    <div className="mx-auto max-w-[92%] sm:max-w-[80%] rounded-2xl border border-amber/25 bg-amber/[0.06] px-4 py-3">
      <p className="text-[11px] text-amber font-bold mb-1">
        {NOTE_LABEL[n.type]} · <time className="font-mono font-normal text-tx3" dateTime={n.at}>{fmtDate(n.at, true)}</time>
      </p>
      <p className="text-sm text-tx whitespace-pre-wrap break-words">{n.body}</p>
    </div>
  )
}

function FormCard({ f }) {
  return (
    <div className="flex justify-start">
      <article className="max-w-[92%] sm:max-w-[80%] min-w-0 rounded-2xl border border-white/10 bg-s2 px-4 py-3">
        <p className="flex flex-wrap items-center gap-2 text-[11px] text-tx3 mb-2">
          <span className="font-bold text-tx2">Formulaire rempli</span>
          <span>{f.title}</span>
          {f.hot && <span className="badge bg-green/15 text-green !text-[10px]">Lead chaud</span>}
          {f.score != null && <span className="font-mono">score {f.score}</span>}
        </p>
        {f.answers?.length ? (
          <dl className="space-y-1.5">
            {f.answers.map((a, i) => (
              <div key={i} className="text-sm min-w-0">
                <dt className="text-[11px] text-tx3">{a.label}</dt>
                <dd className="text-tx break-words">{a.text}</dd>
              </div>
            ))}
          </dl>
        ) : <p className="text-sm text-tx2">Réponses disponibles dans la fiche.</p>}
      </article>
    </div>
  )
}

function EventLine({ e }) {
  return (
    <p className="text-center text-xs text-tx3 px-4 break-words">
      {e.type === 'contract' && <span className="badge bg-blue/15 text-blue-t !text-[10px] mr-1.5">Contrat</span>}
      {e.body} · <time className="font-mono" dateTime={e.at}>{new Date(e.at).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}</time>
    </p>
  )
}

/* ───────── Réponse ───────── */


const Composer = forwardRef(function Composer({ kind, id, data, onSent }, ref) {
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [ai, setAi] = useState({ busy: false, note: '' })
  const poll = useRef(null)
  const replies = useMemo(() => quickReplies(kind, data.prospect, data.suggested_reply), [kind, data.prospect, data.suggested_reply])
  const reply = data.reply
  const lastChannel = data.conversation.last?.channel
  const options = reply.options || []
  const [channel, setChannel] = useState(reply.channel)
  useEffect(() => { setChannel(reply.channel) }, [reply.channel, id])
  const chat = options.find(o => o.channel === channel && o.channel !== 'email')
  useEffect(() => () => clearTimeout(poll.current), [])
  // Réponse repliée sous le fil (comme Gmail) : « Répondre », une réponse rapide ou la touche r l'ouvre.
  const [open, setOpen] = useState(false)
  const area = useRef(null)
  const openWith = (value) => {
    if (value != null) setText(value)
    setOpen(true)
    setTimeout(() => area.current?.focus(), 0)
  }
  useImperativeHandle(ref, () => ({ focus: () => openWith() }), [])   // eslint-disable-line react-hooks/exhaustive-deps

  if (!reply.channel) {
    // Pas d'email : les réponses rapides restent utiles, copiées pour un DM ou un WhatsApp envoyé à la main.
    return (
      <div className="shrink-0 border-t border-white/8 bg-s1 px-3 sm:px-5 py-3 space-y-2">
        <p className="text-sm text-tx2">{reply.reason}</p>
        <div className="flex gap-1.5 overflow-x-auto pb-0.5 -mx-3 px-3 sm:mx-0 sm:px-0 sm:flex-wrap" role="group" aria-label="Copier une réponse rapide">
          {replies.map(r => (
            <button key={r.id} type="button" onClick={async () => { await navigator.clipboard?.writeText(r.text); setAi({ busy: false, note: `« ${r.label} » copiée : colle-la dans ton DM ou ton WhatsApp.` }) }}
              className={`shrink-0 min-h-[36px] sm:min-h-[30px] px-3 rounded-full border text-xs font-bold
                ${r.suggested ? 'border-blue/60 bg-blue/15 text-blue-t' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}>
              Copier : {r.label}
            </button>
          ))}
        </div>
        {ai.note && <p className="text-[11px] text-tx2">{ai.note}</p>}
      </div>
    )
  }

  async function send() {
    if (!text.trim() || sending) return
    setSending(true); setError('')
    try {
      await conv.reply(kind, id, chat ? { body: text, channel } : { body: text, reply_to: reply.reply_to, subject: reply.subject, channel: 'email' })
      setText(''); setAi({ busy: false, note: '' }); setOpen(false)
      onSent(chat ? `Réponse mise en file d’attente dans le fil ${chat.label} : elle part dans la minute.`
        : 'Réponse mise en file d’attente dans le même fil : elle part dans la minute.')
    } catch (e) {
      setError(e.message)
    } finally {
      setSending(false)
    }
  }

  function apply(s) {
    if (s?.status === 'done' && s.text) {
      openWith(s.text)
      setAi({ busy: false, note: s.demo ? 'Suggestion fictive (mode démo). Relis-la avant d’envoyer.' : 'Brouillon rédigé par l’IA : relis-le et adapte-le avant d’envoyer.' })
      return true
    }
    if (s?.status === 'failed') {
      setAi({ busy: false, note: `La suggestion a échoué : ${s.error || 'réessaie dans un instant.'}` })
      return true
    }
    return false
  }

  async function suggest() {
    setAi({ busy: true, note: '' })
    try {
      const s = await conv.suggest(kind, id)
      if (apply(s)) return
      const started = Date.now()
      const tick = async () => {
        try {
          const r = await conv.suggestion(kind, id)
          if (apply(r)) return
        } catch { /* on réessaie */ }
        if (Date.now() - started > 90_000) setAi({ busy: false, note: 'Le robot n’a pas encore répondu. Réessaie dans un instant.' })
        else poll.current = setTimeout(tick, 2500)
      }
      poll.current = setTimeout(tick, 2000)
    } catch (e) {
      setAi({ busy: false, note: e.message })
    }
  }

  if (!open && !text) {
    const best = replies.find(r => r.suggested)
    return (
      <div className="shrink-0 border-t border-white/8 px-3 sm:px-6 lg:px-8 py-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn-ghost rounded-full min-h-[44px] sm:min-h-0 px-5" onClick={() => openWith()} aria-keyshortcuts="r">
          <ReplyIcon /> Répondre
        </button>
        {best && (
          <button type="button" onClick={() => openWith(best.text)} title="Réponse conseillée d’après le dernier message reçu"
            className="min-h-[44px] sm:min-h-[34px] px-4 rounded-full border border-blue/60 bg-blue/15 text-blue-t text-xs font-bold">
            {best.label}
          </button>
        )}
        <button type="button" onClick={() => { setOpen(true); suggest() }} disabled={!data.ai.available || ai.busy}
          className="min-h-[44px] sm:min-h-[34px] px-4 rounded-full border border-white/10 text-xs font-bold text-tx2 hover:text-white hover:border-white/25 disabled:opacity-50 inline-flex items-center gap-1.5"
          title={data.ai.available ? 'L’IA rédige un brouillon d’après les derniers messages (adresses et numéros retirés)' : data.ai.reason}>
          {ai.busy ? <Spinner size={12} /> : <SparkIcon />} Suggérer une réponse
        </button>
      </div>
    )
  }

  return (
    <div className="shrink-0 border-t border-white/8 bg-s1 px-3 sm:px-5 py-3 space-y-2.5">
      <div className="flex gap-1.5 overflow-x-auto pb-0.5 -mx-3 px-3 sm:mx-0 sm:px-0 sm:flex-wrap" role="group" aria-label="Réponses rapides">
        {replies.map(r => (
          <button key={r.id} type="button" onClick={() => openWith(r.text)}
            className={`shrink-0 min-h-[36px] sm:min-h-[30px] px-3 rounded-full border text-xs font-bold transition-colors
              ${r.suggested ? 'border-blue/60 bg-blue/15 text-blue-t' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}
            title={r.suggested ? 'Réponse conseillée d’après le dernier message reçu' : undefined}>
            {r.label}{r.suggested && <span className="sr-only"> (conseillée)</span>}
          </button>
        ))}
        <button type="button" onClick={suggest} disabled={!data.ai.available || ai.busy}
          className="shrink-0 min-h-[36px] sm:min-h-[30px] px-3 rounded-full border border-white/10 text-xs font-bold text-tx2 hover:text-white hover:border-white/25 disabled:opacity-50 disabled:hover:text-tx2 inline-flex items-center gap-1.5"
          title={data.ai.available ? 'L’IA rédige un brouillon d’après les derniers messages (adresses et numéros retirés)' : data.ai.reason}>
          {ai.busy ? <Spinner size={12} /> : <SparkIcon />} Suggérer une réponse
        </button>
      </div>
      {!data.ai.available && <p className="text-[11px] text-tx3">{data.ai.reason}</p>}
      {ai.note && <p className="text-[11px] text-tx2">{ai.note}</p>}
      {options.length > 1 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[11px] text-tx3">Répondre par</span>
          <div className="seg !p-0.5" role="group" aria-label="Canal de la réponse">
            {options.map(o => (
              <button key={o.channel} type="button" aria-pressed={channel === o.channel} onClick={() => setChannel(o.channel)}
                className="!px-2.5 !py-1 !text-xs">{o.label}</button>
            ))}
          </div>
        </div>
      )}
      {!chat && lastChannel && lastChannel !== 'email' && lastChannel !== 'form' && (
        <p className="text-[11px] text-tx3">Le dernier échange est passé par {CHANNELS[lastChannel]} : la réponse ci-dessous part par email.</p>
      )}
      {chat?.paused && <p className="text-[11px] text-amber">Le compte {chat.label} est en pause : la réponse partira à la reprise.</p>}
      <label htmlFor={`reply-${id}`} className="sr-only">Votre réponse</label>
      <textarea
        id={`reply-${id}`} ref={area} rows={5} value={text} onChange={e => setText(e.target.value)} aria-keyshortcuts="r"
        onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send() } }}
        placeholder={kind === 'brand' ? 'Votre réponse (vous)…' : 'Ta réponse (tu)…'}
        className="input w-full resize-y min-h-[120px] max-h-[45vh] text-[15px] leading-relaxed"
      />
      {error && <p className="text-xs text-red">{error}</p>}
      <div className="flex items-center justify-between gap-3">
        {!text.trim() && <button type="button" className="btn-ghost btn-sm shrink-0" onClick={() => setOpen(false)}>Annuler</button>}
        {chat
          ? <p className="text-[11px] text-tx3 min-w-0 truncate">Dans le fil {chat.label}{chat.account ? ` · depuis ${chat.account}` : ''}</p>
          : <p className="text-[11px] text-tx3 min-w-0 truncate" title={`${reply.subject} · ${reply.to}${reply.from ? ` · depuis ${reply.from}` : ''}`}>
              {reply.subject} · à {reply.to}{reply.from ? ` · depuis ${reply.from}` : ''}
            </p>}
        <button type="button" className="btn-blue btn-sm shrink-0" onClick={send} disabled={!text.trim() || sending} aria-keyshortcuts="Control+Enter">
          {sending ? <Spinner /> : <SendIcon />} Envoyer
        </button>
      </div>
    </div>
  )
})

/* ───────── Icônes ───────── */
const Svg = ({ children, size = 15 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
)
const BackIcon = () => <Svg size={20}><path d="M15 18 9 12l6-6" /></Svg>
const CheckIcon = () => <Svg><path d="M20 6 9 17l-5-5" /></Svg>
const ClockIcon = () => <Svg><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></Svg>
const SendIcon = () => <Svg><path d="m22 2-7 20-4-9-9-4Z" /><path d="M22 2 11 13" /></Svg>
const SparkIcon = () => <Svg size={13}><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6" /></Svg>
const ReplyIcon = () => <Svg><path d="M9 17 4 12l5-5" /><path d="M20 18v-2a4 4 0 0 0-4-4H4" /></Svg>
