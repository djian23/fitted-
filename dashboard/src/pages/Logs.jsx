import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProspect } from '../components/prospect-context'
import { StatePill, errText } from '../components/settings/common'
import { Alert, CopyButton, Modal, Notice, Page, PageHeader, Pagination, Seg, Spinner, fmtDate, fmtInt, timeAgo, useDebounced } from '../components/ui'
import { logsApi } from '../lib/logs-api'

/**
 * Journal d'erreurs : état du robot, alertes en cours (pauses, tâches et envois en échec), puis les erreurs et
 * avertissements du robot et de l'API, regroupés (une ligne par erreur, avec son nombre d'occurrences).
 * Un clic ouvre le détail : contexte, détail technique et « Que faire ? ».
 */
const PERIODS = [['24h', '24 h'], ['7j', '7 j'], ['30j', '30 j']]
const STATUSES = [['open', 'Non résolues'], ['resolved', 'Résolues'], ['all', 'Toutes']]
const LEVEL = {
  error:   { label: 'Erreur', cls: 'bg-red/15 text-red', dot: 'bg-red' },
  warning: { label: 'Avertissement', short: 'Avert.', cls: 'bg-amber/15 text-amber', dot: 'bg-amber' },
}
const SOURCE = { robot: 'Robot', api: 'API' }
const LIMIT = 25

export default function Logs() {
  const [period, setPeriod]     = useState('7j')
  const [level, setLevel]       = useState('')
  const [category, setCategory] = useState('')
  const [source, setSource]     = useState('')
  const [status, setStatus]     = useState('open')
  const [q, setQ]               = useState('')
  const [page, setPage]         = useState(1)
  const [list, setList]         = useState(null)
  const [error, setError]       = useState('')
  const [openId, setOpenId]     = useState(null)
  const [flash, setFlash]       = useState('')
  const query = useDebounced(q.trim(), 300)
  const filters = { period, level, category, source, status, q: query }

  const load = useCallback(() => {
    logsApi.list({ period, level, category, source, status, q: query, page, limit: LIMIT })
      .then(r => { setList(r); setError('') })
      .catch(e => setError(errText(e)))
  }, [period, level, category, source, status, query, page])
  useEffect(load, [load])
  useEffect(() => { setPage(1) }, [period, level, category, source, status, query])

  async function resolveAll() {
    const n = list?.total || 0
    if (!window.confirm(`Marquer ${n > 1 ? `les ${n} entrées affichées` : 'cette entrée'} comme résolue${n > 1 ? 's' : ''} ? Elles réapparaîtront si l’erreur revient.`)) return
    try {
      const r = await logsApi.resolveAll({ period, level: level || null, category: category || null, source: source || null, q: query || null })
      setFlash(`${r.resolved} entrée${r.resolved > 1 ? 's' : ''} marquée${r.resolved > 1 ? 's' : ''} comme résolue${r.resolved > 1 ? 's' : ''}.`)
      load(); window.dispatchEvent(new Event('fitted:logs'))
    } catch (e) { setError(errText(e)) }
  }

  async function exportCsv() {
    try { await logsApi.exportCsv(filters) } catch (e) { setError(errText(e)) }
  }

  const counts = list?.counts || {}
  const cats = list?.categories || {}
  const catTotal = Object.values(counts.category || {}).reduce((a, b) => a + b, 0)
  const lvl = counts.level || {}
  const src = counts.source || {}

  return (
    <Page width="max-w-5xl">
      <PageHeader eyebrow="Configuration" title="Journal d’erreurs"
        right={<button type="button" className="btn-ghost w-full sm:w-auto min-h-[44px] sm:min-h-0" onClick={exportCsv}>Exporter en CSV</button>}>
        <p className="text-sm text-tx2 mt-1.5 max-w-2xl">Ce qui a mal tourné dans le robot et le CRM, regroupé, avec quoi faire. Les mots de passe et les clés sont masqués.</p>
      </PageHeader>

      <Current />

      <section className="space-y-3" aria-label="Erreurs et avertissements">
        <h2 className="text-sm font-bold text-white">Erreurs et avertissements</h2>
        <div className="card p-3 sm:p-4 space-y-3">
          <div className="flex flex-wrap gap-2">
            <Seg value={period} onChange={setPeriod} options={PERIODS} label="Période" className="flex-auto sm:flex-none [&>button]:flex-1" />
            <Seg value={status} onChange={setStatus} options={STATUSES} label="État" className="flex-auto sm:flex-none [&>button]:flex-1" />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <select className="select" value={level} onChange={e => setLevel(e.target.value)} aria-label="Niveau">
              <option value="">Tous les niveaux ({fmtInt((lvl.error || 0) + (lvl.warning || 0))})</option>
              <option value="error">Erreurs ({fmtInt(lvl.error || 0)})</option>
              <option value="warning">Avertissements ({fmtInt(lvl.warning || 0)})</option>
            </select>
            <select className="select" value={category} onChange={e => setCategory(e.target.value)} aria-label="Catégorie">
              <option value="">Toutes les catégories ({fmtInt(catTotal)})</option>
              {Object.entries(cats).map(([k, label]) => (counts.category?.[k] || category === k) && (
                <option key={k} value={k}>{label} ({fmtInt(counts.category?.[k] || 0)})</option>
              ))}
            </select>
            <select className="select" value={source} onChange={e => setSource(e.target.value)} aria-label="Source">
              <option value="">Robot et API ({fmtInt((src.robot || 0) + (src.api || 0))})</option>
              <option value="robot">Robot ({fmtInt(src.robot || 0)})</option>
              <option value="api">API ({fmtInt(src.api || 0)})</option>
            </select>
          </div>
          <input type="search" className="input" placeholder="Chercher dans les messages (ex. quota, Gmail, LinkedIn)…" value={q}
            onChange={e => setQ(e.target.value)} aria-label="Chercher dans le journal" />
        </div>

        {error && <Alert tone="error">{error}</Alert>}
        {flash && <Alert tone="success">{flash}</Alert>}

        {!list ? (
          <p className="flex items-center justify-center gap-2 text-sm text-tx3 py-10"><Spinner /> Chargement…</p>
        ) : !list.data.length ? (
          <Notice>{status === 'open' ? 'Aucune erreur non résolue sur cette période.' : 'Rien sur cette période.'}</Notice>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-tx3">{fmtInt(list.total)} entrée{list.total > 1 ? 's' : ''} · une ligne par erreur, ses répétitions sont additionnées</p>
              {status === 'open' && <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={resolveAll}>Tout marquer comme résolu</button>}
            </div>
            <ul className="space-y-2">
              {list.data.map(e => <Row key={e.id} e={e} onOpen={() => setOpenId(e.id)} />)}
            </ul>
            <Pagination page={page} pages={list.pages} onChange={setPage} />
          </>
        )}
      </section>

      {openId && <Detail id={openId} onClose={() => setOpenId(null)} onChanged={() => { load(); window.dispatchEvent(new Event('fitted:logs')) }} />}
    </Page>
  )
}

/* ───────── Robot et alertes en cours ───────── */

function Current() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    logsApi.alerts().then(d => { setData(d); setError('') }).catch(e => setError(errText(e)))
  }, [])
  useEffect(() => {
    load()
    const t = setInterval(load, 60_000)
    return () => clearInterval(t)
  }, [load])

  if (error) return <Alert tone="error">Impossible de charger l’état du robot : {error}</Alert>
  if (!data) return <p className="flex items-center gap-2 text-sm text-tx3"><Spinner /> État du robot…</p>
  const w = data.worker
  const job = w.last_job
  return (
    <div className="space-y-3">
      <div className="card p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-5">
        <div className="flex items-center gap-3 min-w-0">
          <span className="label">Robot</span>
          <StatePill tone={w.online ? 'green' : 'red'}>{w.online ? 'En ligne' : 'Hors ligne'}</StatePill>
        </div>
        <div className="text-sm text-tx2 min-w-0 flex-1 space-y-0.5">
          <p>{w.online ? `Dernier signe de vie ${timeAgo(w.seen_at)}.`
            : w.seen_at ? `Hors ligne depuis ${timeAgo(w.seen_at).replace('il y a ', '')} (dernier signe de vie le ${fmtDate(w.seen_at, true)}).`
            : 'Le robot ne s’est encore jamais signalé.'}</p>
          {job && (
            <p className="text-tx3">Dernière tâche : <span className="text-tx2">{job.label}</span>{job.manual ? ' (lancée à la main)' : ''}, {timeAgo(job.at)}
              {job.ok === false && <span className="text-red"> · en échec</span>}</p>
          )}
        </div>
      </div>

      <div className="space-y-2">
        <h2 className="text-sm font-bold text-white">Alertes en cours</h2>
        {!data.alerts.length
          ? <p className="card2 px-4 py-3 text-sm text-tx2">Rien en cours : pas de pause, pas de tâche ni d’envoi en échec.</p>
          : <ul className="space-y-2">{data.alerts.map(a => <AlertRow key={a.key} a={a} />)}</ul>}
      </div>
    </div>
  )
}

function AlertRow({ a }) {
  const { open } = useProspect()
  const [more, setMore] = useState(false)
  const tone = LEVEL[a.level]
  const until = a.until ? `jusqu’au ${fmtDate(a.until, true)}` : a.since ? timeAgo(a.since) : ''
  return (
    <li className={`card2 p-3.5 sm:p-4 border-l-2 ${a.level === 'error' ? '!border-l-red' : '!border-l-amber'}`}>
      <div className="flex flex-col sm:flex-row sm:items-start gap-3">
        <div className="min-w-0 flex-1 space-y-1">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className={`w-2 h-2 rounded-full shrink-0 ${tone.dot}`} aria-hidden="true" />
            <b className="text-sm font-bold text-white break-words">{a.title}</b>
            {until && <span className="text-xs text-tx3">{until}</span>}
          </p>
          <p className="text-[13px] text-tx2 leading-snug break-words">{a.message}</p>
          {a.items.length > 0 && (
            <div>
              <button type="button" className="text-xs font-semibold text-blue-l hover:text-blue-t py-1" onClick={() => setMore(m => !m)} aria-expanded={more}>
                {more ? 'Masquer le détail' : `Voir le détail (${a.items.length})`}
              </button>
              {more && (
                <ul className="mt-1 divide-y divide-white/5 text-[13px]">
                  {a.items.map((it, i) => (
                    <li key={i} className="py-1.5 flex flex-col sm:flex-row sm:items-baseline sm:gap-3 min-w-0">
                      {it.kind && it.id
                        ? <button type="button" className="link text-left font-semibold shrink-0 max-w-full truncate" onClick={() => open(it.kind, it.id)}>{it.label}</button>
                        : it.to ? <Link to={it.to} className="link font-semibold shrink-0">{it.label}</Link>
                        : <span className="font-semibold text-tx shrink-0">{it.label}</span>}
                      <span className="text-tx3 break-words min-w-0 flex-1">{it.error}</span>
                      {it.at && <span className="text-xs text-tx3 shrink-0">{timeAgo(it.at)}</span>}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
        {a.action && <Link to={a.action.to} className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 w-full sm:w-auto shrink-0">{a.action.label}</Link>}
      </div>
    </li>
  )
}

/* ───────── Liste ───────── */

function LevelBadge({ level, short = false }) {
  const l = LEVEL[level] || LEVEL.error
  return <span className={`badge ${l.cls}`}>{short && l.short ? l.short : l.label}</span>
}

function Row({ e, onOpen }) {
  return (
    <li>
      <button type="button" onClick={onOpen}
        className="card2 w-full text-left p-3.5 sm:p-4 hover:border-white/20 transition-colors flex flex-col gap-2 min-w-0">
        <span className="flex flex-wrap items-center gap-1.5">
          <LevelBadge level={e.level} short />
          <span className="chip">{e.category_label}</span>
          {e.count > 1 && <span className="badge bg-white/8 text-tx" title={`${e.count} occurrences`}>× {fmtInt(e.count)}</span>}
          {e.resolved_at && <span className="badge bg-green/15 text-green">Résolue</span>}
        </span>
        <span className="text-sm text-tx break-words line-clamp-2">{e.message}</span>
        <span className="text-xs text-tx3 flex flex-wrap gap-x-3 gap-y-0.5">
          <span>Dernière fois {timeAgo(e.last_seen)}</span>
          {e.count > 1 && <span>Première fois le {fmtDate(e.first_seen, true)}</span>}
          <span>{SOURCE[e.source] || e.source}</span>
        </span>
      </button>
    </li>
  )
}

/* ───────── Détail ───────── */

const CONTEXT_LABELS = {
  prospect_kind: 'Type de fiche', prospect_id: 'Fiche', sequence_id: 'Séquence', prospect_sequence_id: 'Inscription',
  mail_account: 'Boîte mail', mail_account_id: 'Boîte mail (identifiant)', unipile_account: 'Compte Unipile',
  account_name: 'Nom du compte', provider: 'Réseau', channel: 'Canal', job: 'Tâche', search_id: 'Recherche',
  message_id: 'Message', route: 'Route', method: 'Méthode', state: 'État', logger: 'Module', where: 'Emplacement',
  contract_id: 'Contrat', contract_mail_id: 'Email de contrat', unipile_event: 'Événement Unipile', event_kind: 'Type d’événement',
  paused_minutes: 'Pause (minutes)', target: 'Cible', domaine: 'Domaine', demo: 'Mode démo',
}

function Detail({ id, onClose, onChanged }) {
  const { open } = useProspect()
  const [e, setE] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => { logsApi.get(id).then(setE).catch(err => setError(errText(err))) }, [id])

  async function toggle() {
    setBusy(true)
    try {
      const r = e.resolved_at ? await logsApi.reopen(id) : await logsApi.resolve(id)
      setE(x => ({ ...x, resolved_at: r.resolved_at }))
      onChanged()
      if (r.resolved_at) onClose()
    } catch (err) { setError(errText(err)) } finally { setBusy(false) }
  }

  const ctx = e?.context || {}
  const copy = e ? [e.message, '', `Catégorie : ${e.category_label} · ${SOURCE[e.source] || e.source} · ${e.count} fois`,
    `Première fois : ${e.first_seen} · Dernière fois : ${e.last_seen}`, '', `Contexte : ${JSON.stringify(ctx, null, 2)}`,
    ...(e.detail ? ['', e.detail] : [])].join('\n') : ''

  return (
    <Modal title={e ? e.category_label : 'Détail'} onClose={onClose} width="max-w-2xl"
      footer={e && <>
        <button type="button" className="btn-ghost" onClick={onClose}>Fermer</button>
        <button type="button" className={e.resolved_at ? 'btn-ghost' : 'btn-blue'} onClick={toggle} disabled={busy}>
          {busy && <Spinner />}{e.resolved_at ? 'Rouvrir' : 'Marquer comme résolu'}
        </button>
      </>}>
      {error && <Alert tone="error">{error}</Alert>}
      {!e && !error && <p className="flex items-center gap-2 text-sm text-tx3"><Spinner /> Chargement…</p>}
      {e && <>
        <div className="space-y-2">
          <p className="flex flex-wrap items-center gap-1.5">
            <LevelBadge level={e.level} />
            {e.resolved_at && <span className="badge bg-green/15 text-green">Résolue le {fmtDate(e.resolved_at, true)}</span>}
          </p>
          <p className="text-[15px] text-white font-semibold leading-snug break-words">{e.message}</p>
        </div>

        <dl className="grid grid-cols-2 gap-2 text-sm">
          <Fact label="Occurrences">{fmtInt(e.count)}</Fact>
          <Fact label="Source">{SOURCE[e.source] || e.source}</Fact>
          <Fact label="Première fois">{fmtDate(e.first_seen, true)}</Fact>
          <Fact label="Dernière fois">{fmtDate(e.last_seen, true)}</Fact>
        </dl>

        <div className="rounded-xl border border-blue/30 bg-blue/10 p-3.5 space-y-2.5">
          <p className="text-sm font-bold text-white">Que faire ?</p>
          <p className="text-sm text-tx leading-relaxed">{e.advice.text}</p>
          {e.advice.action && (
            <Link to={e.advice.action.to} onClick={onClose} className="btn-blue btn-sm min-h-[40px] sm:min-h-0 w-full sm:w-auto">{e.advice.action.label}</Link>
          )}
        </div>

        {(e.links.length > 0 || Object.keys(ctx).length > 0) && (
          <div className="space-y-2">
            <p className="label">Contexte</p>
            {e.links.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {e.links.map((l, i) => l.type === 'prospect'
                  ? <button key={i} type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 max-w-full truncate" onClick={() => { onClose(); open(l.kind, l.id) }}>{l.label}</button>
                  : <Link key={i} to={l.to} onClick={onClose} className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 max-w-full truncate">{l.label}</Link>)}
              </div>
            )}
            <dl className="card2 divide-y divide-white/5 text-[13px]">
              {Object.entries(ctx).map(([k, v]) => (
                <div key={k} className="px-3 py-2 flex flex-col sm:flex-row sm:gap-3 min-w-0">
                  <dt className="text-tx3 sm:w-40 shrink-0">{CONTEXT_LABELS[k] || k}</dt>
                  <dd className="text-tx2 font-mono text-xs break-all min-w-0">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}

        <details className="group card2 overflow-hidden">
          <summary className="cursor-pointer select-none px-3.5 py-3 text-sm font-semibold text-tx flex items-center justify-between gap-2">
            Détail technique
            <span className="text-xs text-tx3 group-open:hidden">Afficher</span>
            <span className="text-xs text-tx3 hidden group-open:inline">Masquer</span>
          </summary>
          <div className="px-3.5 pb-3.5 space-y-2">
            <pre className="max-h-72 overflow-auto rounded-lg bg-bg border border-white/8 p-3 text-[11px] leading-relaxed text-tx2 font-mono whitespace-pre-wrap break-all">
              {e.detail || 'Pas de trace technique : le message ci-dessus est tout ce que le robot a écrit.'}
            </pre>
            <div className="flex flex-wrap items-center gap-2">
              <CopyButton text={copy} label="Copier le détail" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" />
              <span className="text-xs text-tx3">À transmettre tel quel à la personne qui maintient le CRM : les secrets sont déjà masqués.</span>
            </div>
          </div>
        </details>
      </>}
    </Modal>
  )
}

function Fact({ label, children }) {
  return (
    <div className="card2 px-3 py-2 min-w-0">
      <dt className="text-xs text-tx3">{label}</dt>
      <dd className="text-tx font-semibold tabular-nums truncate">{children}</dd>
    </div>
  )
}
