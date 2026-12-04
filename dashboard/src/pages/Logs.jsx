import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useProspect } from '../components/prospect-context'
import { StatePill, errText } from '../components/settings/common'
import { Alert, Notice, Page, PageHeader, Pagination, Seg, Spinner, fmtDate, fmtInt, timeAgo, useDebounced } from '../components/ui'
import { LEVEL, LevelBadge, SOURCE } from '../components/logs/common'
import { logsApi } from '../lib/logs-api'

/**
 * Journal d'erreurs : état du robot, alertes en cours (pauses, tâches et envois en échec), puis les erreurs et
 * avertissements du robot et de l'API, regroupés (une ligne par erreur, avec son nombre d'occurrences).
 * Un clic ouvre la page de l'erreur (/logs/:id). Les filtres sont dans l'adresse : le retour depuis le détail les garde.
 */
const PERIODS = [['24h', '24 h'], ['7j', '7 j'], ['30j', '30 j']]
const STATUSES = [['open', 'Non résolues'], ['resolved', 'Résolues'], ['all', 'Toutes']]
const LIMIT = 25
const DEFAULTS = { period: '7j', level: '', category: '', source: '', status: 'open', page: '1' }

export default function Logs() {
  const [sp, setSp] = useSearchParams()
  const get = (k) => sp.get(k) ?? DEFAULTS[k]
  const set = (k) => (v) => setSp(prev => {
    const n = new URLSearchParams(prev)
    if (v === DEFAULTS[k] || v === '') n.delete(k); else n.set(k, v)
    if (k !== 'page') n.delete('page')                       // nouveau filtre : retour à la première page
    return n
  }, { replace: true })
  const period = get('period'), level = get('level'), category = get('category'), source = get('source')
  const status = get('status'), page = Number(get('page')) || 1
  const [setPeriod, setLevel, setCategory, setSource, setStatus] = ['period', 'level', 'category', 'source', 'status'].map(set)
  const setPage = (p) => set('page')(String(p))
  const [q, setQ]               = useState(sp.get('q') || '')
  const [list, setList]         = useState(null)
  const [error, setError]       = useState('')
  const [flash, setFlash]       = useState('')
  const query = useDebounced(q.trim(), 300)
  const filters = { period, level, category, source, status, q: query }
  useEffect(() => { if (query !== (sp.get('q') || '')) set('q')(query) }, [query])   // eslint-disable-line react-hooks/exhaustive-deps

  const load = useCallback(() => {
    logsApi.list({ period, level, category, source, status, q: query, page, limit: LIMIT })
      .then(r => { setList(r); setError('') })
      .catch(e => setError(errText(e)))
  }, [period, level, category, source, status, query, page])
  useEffect(load, [load])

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
              {list.data.map(e => <Row key={e.id} e={e} />)}
            </ul>
            <Pagination page={page} pages={list.pages} onChange={setPage} />
          </>
        )}
      </section>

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

function Row({ e }) {
  return (
    <li>
      <Link to={`/logs/${e.id}`} state={{ fromList: true }}
        className="card2 w-full text-left p-3.5 sm:p-4 hover:border-white/20 transition-colors flex flex-col gap-2 min-w-0">
        <span className="flex flex-wrap items-center gap-1.5">
          <LevelBadge level={e.level} short />
          <span className="chip">{e.category_label}</span>
          {e.count > 1 && <span className="badge bg-white/8 text-tx" title={`${e.count} occurrences`}>× {fmtInt(e.count)}</span>}
          {e.today > 0 && e.count > 1 && <span className="badge bg-white/8 text-tx2">{fmtInt(e.today)} aujourd’hui</span>}
          {e.resolved_at && <span className="badge bg-green/15 text-green">Résolue</span>}
        </span>
        <span className="text-sm text-tx break-words line-clamp-2">{e.message}</span>
        {e.subject && <span className="text-[13px] text-tx2 break-words line-clamp-1">{e.subject}</span>}
        <span className="text-xs text-tx3 flex flex-wrap gap-x-3 gap-y-0.5">
          <span>Dernière fois {timeAgo(e.last_seen)}</span>
          {e.count > 1 && <span>Première fois le {fmtDate(e.first_seen, true)}</span>}
          <span>{SOURCE[e.source] || e.source}</span>
          {e.location && <span className="font-mono truncate max-w-full">{e.location}</span>}
        </span>
      </Link>
    </li>
  )
}
