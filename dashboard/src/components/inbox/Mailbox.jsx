// Vue « Boîte mail » de l'inbox : tous les emails reçus par les boîtes connectées, quel que soit leur type,
// et les emails envoyés. Le lecteur et ses actions sont dans MailReader.jsx.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { MAIL_CATEGORIES, mailboxApi } from '../../lib/mailbox-api'
import { Alert, Page, PageHeader, Spinner, fmtDate, fmtInt, timeAgo, useDebounced, useOnChanged } from '../ui'
import { AccountSelect, ViewSwitch, useMailSummary } from './common'
import MailReader from './MailReader'

const PER_PAGE = 50
const FOLDERS = [['', 'Reçus', 'inbox'], ['envoyes', 'Envoyés', 'sent'], ['archives', 'Archivés', 'archived']]
const API_FOLDER = { '': 'inbox', envoyes: 'sent', archives: 'archived' }
const SEND_STATE = {
  queued:  { label: 'En file', cls: 'bg-blue/15 text-blue-t' },
  sent:    { label: 'Envoyé', cls: 'bg-white/8 text-tx2' },
  bounced: { label: 'Rejeté', cls: 'bg-amber/15 text-amber' },
  failed:  { label: 'Erreur', cls: 'bg-red/15 text-red' },
}
const ID = /^(s:)?[0-9a-f-]{36}$/i
const typing = (el) => el && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))
const keyOf = (m) => (m.type === 'sent' ? `s:${m.id}` : m.id)

export default function Mailbox() {
  const [params, setParams] = useSearchParams()
  const folder = API_FOLDER[params.get('dossier') || ''] ? (params.get('dossier') || '') : ''
  const category = folder !== 'envoyes' && MAIL_CATEGORIES[params.get('cat')] ? params.get('cat') : ''
  const unread = folder === '' && params.get('nonlu') === '1'
  const account = /^[0-9a-f-]{36}$/i.test(params.get('boite') || '') ? params.get('boite') : ''
  const selected = ID.test(params.get('m') || '') ? params.get('m') : ''
  const [search, setSearch] = useState(params.get('mq') || '')
  const q = useDebounced(search.trim(), 300)
  const summary = useMailSummary()

  const [list, setList] = useState(null)
  const [total, setTotal] = useState(0)
  const [counts, setCounts] = useState(null)
  const [accounts, setAccounts] = useState([])
  const [limit, setLimit] = useState(PER_PAGE)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const lastRequest = useRef(0)

  const update = useCallback((changes) => {
    setParams(prev => {
      const next = new URLSearchParams(prev)
      for (const [k, v] of Object.entries(changes)) { if (v) next.set(k, v); else next.delete(k) }
      return next
    }, { replace: true })
  }, [setParams])

  useEffect(() => { if ((params.get('mq') || '') !== q) update({ mq: q }) }, [q])   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { setLimit(PER_PAGE) }, [folder, category, unread, account, q])

  const load = useCallback(() => {
    const request = ++lastRequest.current
    setLoading(true)
    mailboxApi.list({ folder: API_FOLDER[folder], category, unread, q, account, limit })
      .then(d => {
        if (request !== lastRequest.current) return
        setList(d.data); setTotal(d.total); setCounts(d.counts); setAccounts(d.accounts || []); setError('')
      })
      .catch(e => request === lastRequest.current && setError(e.message))
      .finally(() => request === lastRequest.current && setLoading(false))
  }, [folder, category, unread, q, account, limit])

  useEffect(() => { load() }, [load])
  useOnChanged(load)

  const select = (m) => update({ m: m ? keyOf(m) : '' })
  const move = useCallback((step) => {
    if (!list?.length) return
    const i = list.findIndex(m => keyOf(m) === selected)
    const next = list[Math.max(0, Math.min(list.length - 1, i < 0 ? 0 : i + step))]
    if (next) {
      update({ m: keyOf(next) })
      document.getElementById(`mail-${next.id}`)?.scrollIntoView({ block: 'nearest' })
    }
  }, [list, selected, update])

  // Raccourcis (ordinateur) : j / k pour naviguer ; r, e et u sont gérés par le lecteur.
  useEffect(() => {
    const onKey = (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(document.activeElement) || document.querySelector('[aria-modal="true"]')) return
      if (e.key === 'j') { e.preventDefault(); move(1) }
      if (e.key === 'k') { e.preventDefault(); move(-1) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [move])

  const multi = accounts.length > 1
  const filtered = Boolean(category || unread || q || account)
  const folderCount = (key) => counts ? counts[key === 'inbox' ? 'inbox' : key] : null

  return (
    <Page width="max-w-[1400px]">
      <PageHeader
        eyebrow="Échanges"
        title="Inbox"
        right={counts && (
          <span className="font-mono text-sm text-tx3 tabular-nums">
            {fmtInt(counts.unread)} non lu{counts.unread > 1 ? 's' : ''} · {fmtInt(counts.inbox)} reçu{counts.inbox > 1 ? 's' : ''}
          </span>
        )}
      >
        <ViewSwitch unread={summary.unread_nouveau} />
      </PageHeader>

      <div className="lg:grid lg:grid-cols-[minmax(320px,440px)_minmax(0,1fr)] lg:gap-5 lg:h-[calc(100vh-15rem)] lg:min-h-[600px]">
        {/* ── Liste ── */}
        <section aria-label="Emails" className="space-y-3 min-w-0 lg:flex lg:flex-col lg:min-h-0 lg:space-y-0 lg:gap-3">
          <div className="seg flex w-full [&>button]:flex-1" role="group" aria-label="Dossier">
            {FOLDERS.map(([v, label, key]) => (
              <button key={v} type="button" aria-pressed={folder === v} onClick={() => update({ dossier: v, m: '', cat: v === 'envoyes' ? '' : category, nonlu: '' })}>
                {label}
                {folderCount(key) != null && <span className="ml-1.5 font-mono text-[11px] tabular-nums opacity-70">{fmtInt(folderCount(key))}</span>}
              </button>
            ))}
          </div>

          {folder !== 'envoyes' && (
            <div className="flex gap-2 overflow-x-auto pb-1 -mx-4 px-4 sm:mx-0 sm:px-0 sm:flex-wrap" role="group" aria-label="Catégorie">
              <Chip active={!category} onClick={() => update({ cat: '', m: '' })} label="Tous" />
              {Object.entries(MAIL_CATEGORIES).map(([c, meta]) => {
                const n = counts?.categories?.[c]
                return (
                  <Chip key={c} active={category === c} onClick={() => update({ cat: c, m: '' })} label={meta.label}
                    count={folder === '' ? n?.total : null} unread={folder === '' ? n?.unread : 0} />
                )
              })}
            </div>
          )}

          <div className={`grid gap-2 ${multi ? 'grid-cols-1 sm:grid-cols-[minmax(0,1fr)_minmax(0,14rem)] lg:grid-cols-1' : ''}`}>
            <input
              type="search" className="input w-full" placeholder="Rechercher un expéditeur, un objet, un mot…"
              value={search} onChange={e => setSearch(e.target.value)} aria-label="Rechercher un email"
            />
            <AccountSelect accounts={accounts} value={account} onChange={v => update({ boite: v, m: '' })} />
          </div>
          {folder === '' && (
            <label className="flex items-center gap-2 text-sm text-tx2 w-fit cursor-pointer select-none min-h-[32px]">
              <input type="checkbox" className="accent-blue w-4 h-4" checked={unread} onChange={e => update({ nonlu: e.target.checked ? '1' : '', m: '' })} />
              Non lus seulement
            </label>
          )}

          {error ? (
            <Alert tone="error">
              Impossible de charger les emails : {error}{' '}
              <button type="button" className="font-bold underline underline-offset-2" onClick={load}>Réessayer</button>
            </Alert>
          ) : !list ? (
            <div className="card py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement des emails…</div>
          ) : list.length === 0 ? (
            <Empty folder={folder} filtered={filtered} hasAccounts={accounts.length > 0}
              onReset={() => { setSearch(''); update({ cat: '', nonlu: '', mq: '', boite: '' }) }} />
          ) : (
            <>
              <ul className={`card divide-y divide-white/8 overflow-hidden lg:flex-1 lg:min-h-0 lg:overflow-y-auto transition-opacity ${loading ? 'opacity-60' : ''}`}>
                {list.map(m => <Row key={keyOf(m)} m={m} multi={multi} active={keyOf(m) === selected} onOpen={() => select(m)} />)}
                {total > list.length && (
                  <li className="p-3">
                    <button type="button" className="btn-ghost w-full" onClick={() => setLimit(l => l + PER_PAGE)} disabled={loading}>
                      {loading ? <Spinner /> : null} Charger plus ({fmtInt(total - list.length)} restants)
                    </button>
                  </li>
                )}
              </ul>
              <p className="hidden lg:block text-xs text-tx3 shrink-0">
                Raccourcis : <Kbd>j</Kbd> <Kbd>k</Kbd> naviguer · <Kbd>r</Kbd> répondre · <Kbd>e</Kbd> archiver · <Kbd>u</Kbd> non lu
              </p>
            </>
          )}
        </section>

        {/* ── Lecteur ── */}
        {selected ? (
          <MailReader key={selected} id={selected} multi={multi} onClose={() => select(null)} onChanged={load} onNext={() => move(1)} />
        ) : (
          <div className="hidden lg:flex card h-full items-center justify-center text-center px-8">
            <div className="space-y-2 max-w-sm">
              <p className="text-base font-bold text-white">Choisis un email</p>
              <p className="text-sm text-tx2">
                Tous les emails reçus sont ici, même ceux qui ne viennent pas d’un prospect : nouveaux contacts, réponses automatiques,
                rejets et notifications.
              </p>
            </div>
          </div>
        )}
      </div>
    </Page>
  )
}

const Kbd = ({ children }) => <kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded border border-white/15 bg-white/5 text-tx2">{children}</kbd>

function Chip({ active, onClick, label, count, unread }) {
  return (
    <button
      type="button" aria-pressed={active} onClick={onClick}
      className={`relative shrink-0 inline-flex items-center gap-1.5 min-h-[40px] sm:min-h-[34px] px-3 rounded-full border text-[13px] font-bold transition-colors
        ${active ? 'bg-white border-white text-bg' : 'border-white/10 text-tx2 hover:text-white hover:border-white/25'}`}
    >
      {unread > 0 && <span className="w-2 h-2 rounded-full bg-blue" aria-hidden="true" />}
      {label}
      {count != null && <span className="font-mono text-xs font-medium tabular-nums opacity-70">{fmtInt(count)}</span>}
      {unread > 0 && <span className="sr-only">, dont {unread} non lus</span>}
    </button>
  )
}

function Row({ m, multi, active, onOpen }) {
  const sent = m.type === 'sent'
  const unread = !sent && !m.read
  const cat = MAIL_CATEGORIES[m.category]
  const st = sent ? SEND_STATE[m.status] : null
  const who = sent ? `À ${m.to_email || '—'}` : (m.from_name || m.from_email || 'Expéditeur inconnu')
  return (
    <li id={`mail-${m.id}`}>
      <button
        type="button" onClick={onOpen} aria-current={active ? 'true' : undefined}
        className={`w-full text-left px-4 py-3 flex flex-col gap-1 transition-colors min-w-0
          ${active ? 'bg-blue/12 shadow-[inset_3px_0_0_#2E44FF]' : 'hover:bg-white/[0.03]'}`}
      >
        <span className="flex items-center gap-2 min-w-0">
          {unread && <span className="w-2 h-2 rounded-full bg-blue shrink-0" aria-label="Non lu" />}
          <span className={`truncate text-[15px] ${unread ? 'font-extrabold text-white' : 'font-semibold text-tx'}`}>{who}</span>
          <time className="ml-auto font-mono text-[11px] text-tx3 tabular-nums shrink-0" dateTime={m.at} title={fmtDate(m.at, true)}>
            {timeAgo(m.at)}
          </time>
        </span>
        <span className={`truncate text-[13px] ${unread ? 'font-bold text-white' : 'text-tx'}`}>{m.subject || '(sans objet)'}</span>
        {m.preview && <span className="text-[13px] text-tx3 line-clamp-1 break-words">{m.preview}</span>}
        <span className="flex flex-wrap items-center gap-1.5 mt-0.5 min-w-0">
          {cat && <span className={`badge ${cat.cls}`}>{cat.one}</span>}
          {st && <span className={`badge ${st.cls}`}>{st.label}</span>}
          {m.prospect && <span className="badge bg-white/5 text-tx2 max-w-[12rem] truncate">{m.prospect.name}</span>}
          {m.attachments > 0 && (
            <span className="badge bg-white/5 text-tx3" title={`${m.attachments} pièce${m.attachments > 1 ? 's' : ''} jointe${m.attachments > 1 ? 's' : ''}`}>
              <ClipIcon /> {m.attachments}
            </span>
          )}
          {multi && m.boxes?.length > 0 && (
            <span className="text-[11px] text-tx3 truncate min-w-0" title={m.boxes.join(', ')}>
              {sent ? 'depuis' : 'sur'} {m.boxes.join(' · ')}
            </span>
          )}
        </span>
      </button>
    </li>
  )
}

function Empty({ folder, filtered, hasAccounts, onReset }) {
  if (filtered) {
    return (
      <div className="card py-12 px-5 text-center space-y-4">
        <p className="text-sm text-tx2">Aucun email ne correspond à ces filtres.</p>
        <button type="button" className="btn-ghost" onClick={onReset}>Effacer les filtres</button>
      </div>
    )
  }
  const text = folder === 'envoyes' ? 'Aucun email envoyé pour l’instant.'
    : folder === 'archives' ? 'Aucun email archivé.'
    : hasAccounts ? 'Aucun email reçu pour l’instant. Le robot relève les boîtes toutes les quelques minutes ; au premier relevé, il reprend les 30 derniers jours.'
    : 'Aucune boîte mail n’est connectée : connecte-en une dans Réglages pour voir ses emails ici.'
  return (
    <div className="card py-12 px-5 text-center space-y-4">
      <p className="text-sm text-tx2 max-w-md mx-auto">{text}</p>
      {!hasAccounts && folder === '' && <Link to="/settings#mail" className="btn-blue">Connecter une boîte</Link>}
    </div>
  )
}

const ClipIcon = () => (
  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
  </svg>
)
