// Vue « Boîte mail » de l'inbox : tous les emails reçus par les boîtes connectées, quel que soit leur type,
// et les emails envoyés. Le lecteur et ses actions sont dans MailReader.jsx.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { MAIL_CATEGORIES, mailboxApi } from '../../lib/mailbox-api'
import { Alert, Spinner, fmtDate, fmtInt, useDebounced, useOnChanged } from '../ui'
import { AccountSelect, ViewSwitch, useMailSummary } from './common'
import InboxShell, { Avatar, Pill, Pills, SearchBar, Tabs, mailDate } from './Shell'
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

  const listBody = error ? (
    <div className="p-3"><Alert tone="error">
      Impossible de charger les emails : {error}{' '}
      <button type="button" className="font-bold underline underline-offset-2" onClick={load}>Réessayer</button>
    </Alert></div>
  ) : !list ? (
    <div className="py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement des emails…</div>
  ) : list.length === 0 ? (
    <Empty folder={folder} filtered={filtered} hasAccounts={accounts.length > 0}
      onReset={() => { setSearch(''); update({ cat: '', nonlu: '', mq: '', boite: '' }) }} />
  ) : (
    <ul className={`card lg:bg-transparent lg:border-0 lg:rounded-none divide-y divide-white/[0.06] overflow-hidden transition-opacity ${loading ? 'opacity-60' : ''}`}>
      {list.map(m => <Row key={keyOf(m)} m={m} multi={multi} active={keyOf(m) === selected} onOpen={() => select(m)} />)}
      {total > list.length && (
        <li className="p-3">
          <button type="button" className="btn-ghost w-full" onClick={() => setLimit(l => l + PER_PAGE)} disabled={loading}>
            {loading ? <Spinner /> : null} Charger plus ({fmtInt(total - list.length)} restants)
          </button>
        </li>
      )}
      <li className="hidden lg:block px-4 py-3 text-xs text-tx3">
        Raccourcis : <Kbd>j</Kbd> <Kbd>k</Kbd> naviguer · <Kbd>r</Kbd> répondre · <Kbd>e</Kbd> archiver · <Kbd>u</Kbd> non lu
      </li>
    </ul>
  )

  return (
    <InboxShell
      switcher={<ViewSwitch unread={summary.unread_nouveau} />}
      search={<SearchBar value={search} onChange={setSearch} label="Rechercher un email"
        placeholder="Rechercher dans les emails : expéditeur, objet, mot…" />}
      counts={counts && <>{fmtInt(counts.unread)} non lu{counts.unread > 1 ? 's' : ''} · {fmtInt(counts.inbox)} reçu{counts.inbox > 1 ? 's' : ''}</>}
      listHeader={<>
        <Tabs label="Dossier" value={folder}
          onChange={v => update({ dossier: v, m: '', cat: v === 'envoyes' ? '' : category, nonlu: '' })}
          items={FOLDERS.map(([v, label, key]) => ({ value: v, label, count: folderCount(key) != null ? fmtInt(folderCount(key)) : null }))} />
        {(folder !== 'envoyes' || multi) && (
          <Pills label="Filtres">
            {folder === '' && (
              <Pill active={unread} onClick={() => update({ nonlu: unread ? '' : '1', m: '' })}
                count={counts?.unread != null ? fmtInt(counts.unread) : null}>Non lus</Pill>
            )}
            {folder !== 'envoyes' && <>
              <Pill active={!category} onClick={() => update({ cat: '', m: '' })}>Tous</Pill>
              {Object.entries(MAIL_CATEGORIES).map(([c, meta]) => {
                const n = counts?.categories?.[c]
                return (
                  <Pill key={c} active={category === c} onClick={() => update({ cat: category === c ? '' : c, m: '' })}
                    dot={folder === '' && n?.unread > 0} count={folder === '' && n?.total != null ? fmtInt(n.total) : null}>
                    {meta.label}
                  </Pill>
                )
              })}
            </>}
            {multi && <AccountSelect accounts={accounts} value={account} onChange={v => update({ boite: v, m: '' })} className="!h-8 !py-0 !text-xs !w-auto max-w-[14rem]" />}
          </Pills>
        )}
      </>}
      list={listBody}
      open={Boolean(selected)}
      reader={<MailReader key={selected} id={selected} multi={multi} onClose={() => select(null)} onChanged={load} onNext={() => move(1)} />}
      placeholder={(
        <div className="space-y-2 max-w-sm">
          <MailIcon />
          <p className="text-base font-bold text-white">Aucun email ouvert</p>
          <p className="text-sm text-tx2">
            Clique sur un email à gauche pour le lire ici. Tous les emails reçus sont dans la boîte, même ceux qui ne viennent pas
            d’un prospect : nouveaux contacts, réponses automatiques, rejets et notifications.
          </p>
        </div>
      )}
    />
  )
}

const MailIcon = () => (
  <svg className="mx-auto mb-2 text-tx3" width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <rect x="3" y="5" width="18" height="14" rx="2" /><path d="m3 7 9 6 9-6" />
  </svg>
)

const Kbd = ({ children }) => <kbd className="font-mono text-[11px] px-1.5 py-0.5 rounded border border-white/15 bg-white/5 text-tx2">{children}</kbd>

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
        className={`w-full text-left pl-3 pr-4 py-2.5 flex gap-3 transition-colors min-w-0
          ${active ? 'bg-blue/15 shadow-[inset_3px_0_0_#2E44FF]' : unread ? 'bg-white/[0.035] hover:bg-white/[0.06]' : 'hover:bg-white/[0.04]'}`}
      >
        <span className="relative mt-0.5"><Avatar name={sent ? m.to_email : who} size={34} />
          {unread && <span className="absolute -left-1 -top-0.5 w-2.5 h-2.5 rounded-full bg-blue ring-2 ring-s1" aria-label="Non lu" />}
        </span>
        <span className="min-w-0 flex-1 flex flex-col gap-0.5">
          <span className="flex items-baseline gap-2 min-w-0">
            <span className={`truncate text-[14px] ${unread ? 'font-extrabold text-white' : 'font-semibold text-tx2'}`}>{who}</span>
            {m.attachments > 0 && <span className="shrink-0 text-tx3" title={`${m.attachments} pièce${m.attachments > 1 ? 's' : ''} jointe${m.attachments > 1 ? 's' : ''}`}><ClipIcon /></span>}
            <time className={`ml-auto shrink-0 text-[12px] tabular-nums ${unread ? 'text-white font-bold' : 'text-tx3'}`} dateTime={m.at} title={fmtDate(m.at, true)}>
              {mailDate(m.at)}
            </time>
          </span>
          <span className="truncate text-[13px]">
            <span className={unread ? 'font-bold text-white' : 'text-tx'}>{m.subject || '(sans objet)'}</span>
            {m.preview && <span className="text-tx3"> — {m.preview}</span>}
          </span>
          {(cat || st || m.prospect || (multi && m.boxes?.length > 0)) && (
            <span className="flex items-center gap-1.5 min-w-0 mt-0.5 overflow-hidden">
              {cat && <span className={`badge !text-[10px] !py-0 ${cat.cls}`}>{cat.one}</span>}
              {st && <span className={`badge !text-[10px] !py-0 ${st.cls}`}>{st.label}</span>}
              {m.prospect && <span className="badge !text-[10px] !py-0 bg-white/5 text-tx2 max-w-[10rem] truncate">{m.prospect.name}</span>}
              {multi && m.boxes?.length > 0 && (
                <span className="text-[11px] text-tx3 truncate min-w-0" title={m.boxes.join(', ')}>{sent ? 'depuis' : 'sur'} {m.boxes.join(' · ')}</span>
              )}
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
      <div className="card lg:bg-transparent lg:border-0 py-12 px-5 text-center space-y-4">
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
    <div className="card lg:bg-transparent lg:border-0 py-12 px-5 text-center space-y-4">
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
