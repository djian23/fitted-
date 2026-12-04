import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { useProspect } from '../components/prospect-context'
import { errText } from '../components/settings/common'
import { Alert, CopyButton, Page, Spinner, fmtDate, fmtInt, timeAgo } from '../components/ui'
import { LevelBadge, SOURCE, contextRows, fmtDuration, fmtTime } from '../components/logs/common'
import { logsApi } from '../lib/logs-api'

/**
 * Détail d'une erreur du journal : en clair (ce qui s'est passé, conséquence, que faire), chiffres et graphique des
 * 14 derniers jours, où dans le code, réponse du service externe, contexte, ce que faisait le robot juste avant,
 * chaque occurrence récente (avec sa trace), autres erreurs liées, environnement et rapport complet à copier.
 */
export default function LogDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const [e, setE] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    setE(null); setError('')
    logsApi.get(id).then(setE).catch(err => setError(errText(err)))
  }, [id])

  const back = () => (location.state?.fromList ? navigate(-1) : navigate('/logs'))

  async function toggle() {
    setBusy(true)
    try {
      const r = e.resolved_at ? await logsApi.reopen(id) : await logsApi.resolve(id)
      setE(x => ({ ...x, resolved_at: r.resolved_at }))
      window.dispatchEvent(new Event('fitted:logs'))
    } catch (err) { setError(errText(err)) } finally { setBusy(false) }
  }

  const report = useMemo(() => (e ? buildReport(e) : ''), [e])

  return (
    <Page width="max-w-4xl">
      <div className="flex items-center justify-between gap-2">
        <button type="button" onClick={back} className="btn-ghost btn-sm min-h-[40px] sm:min-h-0">← Journal d’erreurs</button>
        {e && <span className="text-xs text-tx3 truncate">{e.category_label} · {SOURCE[e.source] || e.source}</span>}
      </div>

      {error && <Alert tone="error">{error}</Alert>}
      {!e && !error && <p className="flex items-center gap-2 text-sm text-tx3 py-10 justify-center"><Spinner /> Chargement…</p>}

      {e && <>
        <header className="space-y-3">
          <p className="flex flex-wrap items-center gap-1.5">
            <LevelBadge level={e.level} />
            <span className="chip">{e.category_label}</span>
            {e.count > 1 && <span className="badge bg-white/8 text-tx">× {fmtInt(e.count)}</span>}
            {e.resolved_at
              ? <span className="badge bg-green/15 text-green">Résolue le {fmtDate(e.resolved_at, true)}</span>
              : <span className="badge bg-white/8 text-tx2">Non résolue</span>}
          </p>
          <h1 className="text-lg sm:text-xl font-bold text-white leading-snug break-words">{e.message}</h1>
          {e.subject && <p className="text-sm text-tx2 break-words">Concerne : <span className="text-tx font-semibold">{e.subject}</span></p>}
          <div className="flex flex-col sm:flex-row gap-2">
            <button type="button" className={`${e.resolved_at ? 'btn-ghost' : 'btn-blue'} min-h-[44px] sm:min-h-0`} onClick={toggle} disabled={busy}>
              {busy && <Spinner />}{e.resolved_at ? 'Rouvrir' : 'Marquer comme résolu'}
            </button>
            <CopyButton text={report} label="Copier le rapport complet" className="btn-ghost min-h-[44px] sm:min-h-0" />
          </div>
        </header>

        <Explain e={e} />
        <Facts e={e} />
        <Where e={e} />
        {e.http && <ServiceResponse http={e.http} />}
        <Context e={e} />
        {e.breadcrumbs.length > 0 && <Breadcrumbs items={e.breadcrumbs} at={e.events[0]?.at} />}
        <Occurrences e={e} />
        {e.related.length > 0 && <Related items={e.related} />}
        <Technical e={e} report={report} />
        <Environment env={e.env} />
      </>}
    </Page>
  )
}

/* ───────── En clair ───────── */

function Explain({ e }) {
  const x = e.explain
  return (
    <section className="rounded-xl border border-blue/30 bg-blue/10 p-4 sm:p-5 space-y-3" aria-label="En clair">
      <Block title="Ce qui s’est passé">{x.what}</Block>
      <Block title="Conséquence">{x.impact}</Block>
      <Block title="Que faire ?">{x.fix}</Block>
      {x.action && (
        <Link to={x.action.to} className="btn-blue btn-sm min-h-[44px] sm:min-h-0 w-full sm:w-auto">{x.action.label}</Link>
      )}
    </section>
  )
}

function Block({ title, children }) {
  return (
    <div className="space-y-0.5">
      <p className="text-xs font-bold uppercase tracking-wide text-blue-t">{title}</p>
      <p className="text-sm text-tx leading-relaxed">{children}</p>
    </div>
  )
}

/* ───────── Chiffres et graphique ───────── */

function Facts({ e }) {
  const max = Math.max(1, ...e.days.map(d => d.n))
  const total14 = e.days.reduce((a, d) => a + d.n, 0)
  return (
    <section className="card p-4 sm:p-5 space-y-4" aria-label="Fréquence">
      <dl className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-sm">
        <Fact label="Occurrences">{fmtInt(e.count)}</Fact>
        <Fact label="Aujourd’hui">{fmtInt(e.today)}</Fact>
        <Fact label="Première fois" title={fmtTime(e.first_seen, true)}>{fmtDate(e.first_seen, true)}</Fact>
        <Fact label="Dernière fois" title={fmtTime(e.last_seen, true)}>{timeAgo(e.last_seen)}</Fact>
        {e.per_day != null && <Fact label="Rythme moyen">{e.per_day < 1 ? 'moins d’une fois par jour' : `${e.per_day.toLocaleString('fr-FR')} par jour`}</Fact>}
        {e.version && <Fact label="Version actuelle" mono>{e.version}</Fact>}
        {e.first_version && e.first_version !== e.version && <Fact label="Apparue avec la version" mono>{e.first_version}</Fact>}
        {e.resolved_at && <Fact label="Résolue">{fmtDate(e.resolved_at, true)}</Fact>}
      </dl>
      <div className="space-y-1.5">
        <p className="text-xs text-tx3">14 derniers jours · {fmtInt(total14)} occurrence{total14 > 1 ? 's' : ''}</p>
        <div className="flex items-end gap-1 h-16" role="img" aria-label={`Occurrences par jour sur 14 jours : ${e.days.map(d => d.n).join(', ')}`}>
          {e.days.map(d => (
            <div key={d.day} className="flex-1 h-full flex items-end" title={`${new Date(d.day).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' })} : ${d.n}`}>
              <div className={`w-full rounded-sm ${d.n ? (e.level === 'error' ? 'bg-red/70' : 'bg-amber/70') : 'bg-white/8'}`}
                style={{ height: d.n ? `${Math.max(10, (d.n / max) * 100)}%` : '3px' }} />
            </div>
          ))}
        </div>
        <div className="flex justify-between text-[11px] text-tx3">
          <span>{new Date(e.days[0].day).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })}</span>
          <span>aujourd’hui</span>
        </div>
      </div>
    </section>
  )
}

function Fact({ label, children, mono, title }) {
  return (
    <div className="card2 px-3 py-2 min-w-0" title={title}>
      <dt className="text-xs text-tx3">{label}</dt>
      <dd className={`text-tx font-semibold tabular-nums truncate ${mono ? 'font-mono text-[13px]' : ''}`}>{children}</dd>
    </div>
  )
}

/* ───────── Où dans le code ───────── */

function Where({ e }) {
  const app = e.frames.filter(f => f.app)
  const last = app[app.length - 1] || e.frames[e.frames.length - 1]
  const exc = e.exceptions[e.exceptions.length - 1]
  if (!e.location && !last && !e.exc_type) return null
  return (
    <section className="card p-4 sm:p-5 space-y-2.5" aria-label="Où">
      <h2 className="text-sm font-bold text-white">Où ça a cassé</h2>
      {(e.location || last) && (
        <p className="font-mono text-[13px] text-tx break-all">{e.location || `${last.file}:${last.line} · ${last.fn}`}</p>
      )}
      {last?.code && <pre className="rounded-lg bg-bg border border-white/8 px-3 py-2 text-[12px] font-mono text-tx2 whitespace-pre-wrap break-all">{last.code}</pre>}
      {(exc || e.exc_type) && (
        <p className="text-[13px] text-tx2 break-words">
          Type d’erreur : <span className="font-mono text-red">{exc || e.exc_type}</span>
        </p>
      )}
      {e.exceptions.length > 1 && (
        <p className="text-xs text-tx3">Elle en a provoqué une autre : {e.exceptions.slice(0, -1).map(x => x.split(':')[0]).join(', ')} (voir la trace complète).</p>
      )}
    </section>
  )
}

/* ───────── Réponse du service externe ───────── */

function ServiceResponse({ http }) {
  const ok = http.status && http.status < 400
  return (
    <section className="card p-4 sm:p-5 space-y-2.5" aria-label="Réponse du service">
      <h2 className="text-sm font-bold text-white">Réponse du service</h2>
      <p className="flex flex-wrap items-center gap-2 text-sm">
        {http.status != null && <span className={`badge ${ok ? 'bg-green/15 text-green' : 'bg-red/15 text-red'} font-mono`}>{http.status}{http.reason ? ` ${http.reason}` : ''}</span>}
        {http.smtp_code != null && <span className="badge bg-red/15 text-red font-mono">SMTP {http.smtp_code}</span>}
        {http.status == null && http.smtp_code == null && <span className="badge bg-white/8 text-tx2">Pas de réponse (délai dépassé ou connexion coupée)</span>}
        {http.method && <span className="font-mono text-xs text-tx3">{http.method}</span>}
      </p>
      {http.url && <p className="font-mono text-xs text-tx2 break-all">{http.url}</p>}
      {http.body && <pre className="max-h-40 overflow-auto rounded-lg bg-bg border border-white/8 p-3 text-[11px] font-mono text-tx2 whitespace-pre-wrap break-all">{http.body}</pre>}
      <p className="text-xs text-tx3">Ce que le service a répondu au robot, tel quel (clés et jetons masqués).</p>
    </section>
  )
}

/* ───────── Contexte ───────── */

function Context({ e }) {
  const { open } = useProspect()
  const rows = contextRows(e.context)
  if (!e.links.length && !rows.length) return null
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Contexte">
      <h2 className="text-sm font-bold text-white">Contexte <span className="font-normal text-tx3">· dernière occurrence</span></h2>
      {e.links.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {e.links.map((l, i) => l.type === 'prospect'
            ? <button key={i} type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 max-w-full truncate" onClick={() => open(l.kind, l.id)}>{l.label}</button>
            : <Link key={i} to={l.to} className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 max-w-full truncate">{l.label}</Link>)}
        </div>
      )}
      {rows.length > 0 && <KeyValues rows={rows} />}
    </section>
  )
}

function KeyValues({ rows }) {
  return (
    <dl className="card2 divide-y divide-white/5 text-[13px]">
      {rows.map(([k, label, v]) => (
        <div key={k} className="px-3 py-2 flex flex-col sm:flex-row sm:gap-3 min-w-0">
          <dt className="text-tx3 sm:w-48 shrink-0">{label}</dt>
          <dd className="text-tx2 font-mono text-xs break-all min-w-0">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

/* ───────── Juste avant l'erreur ───────── */

function Breadcrumbs({ items, at }) {
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Juste avant">
      <div>
        <h2 className="text-sm font-bold text-white">Juste avant l’erreur</h2>
        <p className="text-xs text-tx3 mt-0.5">Les derniers messages du robot dans la même tâche, du plus ancien au plus récent.</p>
      </div>
      <Trail items={items} at={at} />
    </section>
  )
}

function Trail({ items, at }) {
  return (
    <ol className="relative border-l border-white/10 ml-1.5 space-y-2.5">
      {items.map((b, i) => (
        <li key={i} className="pl-4 relative">
          <span className={`absolute -left-[5px] top-1.5 w-2 h-2 rounded-full ${b.level === 'error' ? 'bg-red' : b.level === 'warning' ? 'bg-amber' : 'bg-white/30'}`} aria-hidden="true" />
          <p className="text-[11px] text-tx3 font-mono">{b.at ? fmtTime(b.at) : ''}{b.logger ? ` · ${b.logger}` : ''}</p>
          <p className="text-[13px] text-tx2 break-words">{b.message}</p>
        </li>
      ))}
      {at && (
        <li className="pl-4 relative">
          <span className="absolute -left-[5px] top-1.5 w-2 h-2 rounded-full bg-red ring-2 ring-red/30" aria-hidden="true" />
          <p className="text-[11px] text-tx3 font-mono">{fmtTime(at)}</p>
          <p className="text-[13px] text-red font-semibold">L’erreur</p>
        </li>
      )}
    </ol>
  )
}

/* ───────── Occurrences récentes ───────── */

function Occurrences({ e }) {
  if (!e.events.length) return null
  const subjects = new Set(e.events.map(x => x.subject).filter(Boolean))
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Occurrences">
      <div>
        <h2 className="text-sm font-bold text-white">Occurrences récentes</h2>
        <p className="text-xs text-tx3 mt-0.5">
          {e.events.length < e.count ? `Les ${e.events.length} dernières sur ${fmtInt(e.count)}` : `${e.events.length} occurrence${e.events.length > 1 ? 's' : ''}`}
          {subjects.size > 1 ? ` · ${subjects.size} fiches, boîtes ou comptes différents touchés` : ''}
        </p>
      </div>
      <ul className="divide-y divide-white/5">
        {e.events.map(ev => <Occurrence key={ev.id} logId={e.id} ev={ev} mainMessage={e.message} />)}
      </ul>
    </section>
  )
}

function Occurrence({ logId, ev, mainMessage }) {
  const [open, setOpen] = useState(false)
  const [trace, setTrace] = useState(null)
  const [error, setError] = useState('')
  const rows = contextRows(ev.context)

  function loadTrace() {
    logsApi.event(logId, ev.id).then(setTrace).catch(err => setError(errText(err)))
  }

  return (
    <li className="py-2">
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
        className="w-full text-left flex flex-col sm:flex-row sm:items-baseline gap-0.5 sm:gap-3 min-w-0 py-1">
        <span className="text-xs text-tx3 font-mono shrink-0 sm:w-36">{fmtTime(ev.at, true)}</span>
        <span className="text-[13px] text-tx break-words min-w-0 flex-1">
          {ev.subject || 'Sans fiche ni compte précis'}
          {ev.message !== mainMessage && <span className="block text-tx3 text-xs mt-0.5">{ev.message}</span>}
        </span>
        <span className="text-xs text-blue-l shrink-0">{open ? 'Masquer' : 'Détail'}</span>
      </button>
      {open && (
        <div className="mt-2 space-y-3 pl-0 sm:pl-[9.75rem]">
          {rows.length > 0 && <KeyValues rows={rows} />}
          {ev.http && (
            <p className="text-xs text-tx2 break-all font-mono">
              Réponse : {ev.http.status ?? (ev.http.smtp_code ? `SMTP ${ev.http.smtp_code}` : 'aucune')} {ev.http.reason || ''} {ev.http.url || ''}
            </p>
          )}
          {ev.breadcrumbs.length > 0 && <Trail items={ev.breadcrumbs} at={ev.at} />}
          {ev.has_detail && !trace && <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={loadTrace}>Voir la trace de cette occurrence</button>}
          {error && <Alert tone="error">{error}</Alert>}
          {trace && <pre className="max-h-60 overflow-auto rounded-lg bg-bg border border-white/8 p-3 text-[11px] leading-relaxed text-tx2 font-mono whitespace-pre-wrap break-all">{trace.detail}</pre>}
          {ev.env?.version && <p className="text-xs text-tx3">Version {ev.env.version}{ev.env.uptime_s != null ? ` · ${ev.env.service === 'api' ? 'API' : 'robot'} démarré depuis ${fmtDuration(ev.env.uptime_s)}` : ''}</p>}
        </div>
      )}
    </li>
  )
}

/* ───────── Erreurs liées ───────── */

function Related({ items }) {
  return (
    <section className="card p-4 sm:p-5 space-y-2" aria-label="Erreurs liées">
      <h2 className="text-sm font-bold text-white">Autres erreurs sur la même fiche, boîte ou compte</h2>
      <ul className="space-y-1.5">
        {items.map(r => (
          <li key={r.id}>
            <Link to={`/logs/${r.id}`} className="card2 block p-3 hover:border-white/20 transition-colors space-y-1">
              <span className="flex flex-wrap items-center gap-1.5"><LevelBadge level={r.level} short /><span className="chip">{r.category_label}</span>
                {r.count > 1 && <span className="badge bg-white/8 text-tx">× {fmtInt(r.count)}</span>}
                <span className="text-xs text-tx3">{timeAgo(r.last_seen)}</span></span>
              <span className="block text-[13px] text-tx break-words line-clamp-2">{r.message}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

/* ───────── Détail technique ───────── */

function Technical({ e, report }) {
  const [libs, setLibs] = useState(false)
  const [raw, setRaw] = useState(false)
  const hidden = e.frames.filter(f => !f.app).length
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Détail technique">
      <div>
        <h2 className="text-sm font-bold text-white">Détail technique</h2>
        <p className="text-xs text-tx3 mt-0.5">Pour la personne qui maintient le CRM. Les secrets sont déjà masqués.</p>
      </div>
      {e.frames.length > 0 ? (
        <>
          <ol className="card2 divide-y divide-white/5">
            {e.frames.map((f, i) => (!f.app && !libs) ? null : (
              <li key={i} className={`px-3 py-2 min-w-0 ${f.app ? '' : 'opacity-60'}`}>
                <p className="font-mono text-xs break-all">
                  <span className={f.app ? 'text-tx' : 'text-tx3'}>{f.file}:{f.line}</span>
                  <span className="text-tx3"> · {f.fn}</span>
                  {!f.app && <span className="text-tx3"> (bibliothèque)</span>}
                </p>
                {f.code && <p className="font-mono text-[11px] text-tx2 break-all mt-0.5">{f.code}</p>}
              </li>
            ))}
          </ol>
          <div className="flex flex-wrap gap-2">
            {hidden > 0 && <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => setLibs(v => !v)}>
              {libs ? 'Masquer les bibliothèques' : `Afficher les ${hidden} ligne${hidden > 1 ? 's' : ''} des bibliothèques`}</button>}
            <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => setRaw(v => !v)}>{raw ? 'Masquer la trace brute' : 'Trace brute'}</button>
          </div>
        </>
      ) : (
        <p className="text-sm text-tx2">{e.detail ? '' : 'Pas de trace technique : le message ci-dessus est tout ce que le robot a écrit.'}</p>
      )}
      {(raw || (e.detail && !e.frames.length)) && (
        <pre className="max-h-80 overflow-auto rounded-lg bg-bg border border-white/8 p-3 text-[11px] leading-relaxed text-tx2 font-mono whitespace-pre-wrap break-all">{e.detail}</pre>
      )}
      <CopyButton text={report} label="Copier le rapport complet" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" />
    </section>
  )
}

/* ───────── Environnement ───────── */

function Environment({ env }) {
  if (!env || !Object.keys(env).length) return null
  const rows = [
    ['Service', env.service === 'worker' ? 'Robot (worker)' : env.service === 'api' ? 'API' : env.service],
    ['Version déployée', env.version], ['Branche', env.branch], ['Déploiement', env.deployment], ['Région', env.region],
    ['Machine', env.host], ['Démarré depuis', env.uptime_s != null ? fmtDuration(env.uptime_s) : null], ['Python', env.python],
  ].filter(([, v]) => v)
  return (
    <section className="card p-4 sm:p-5 space-y-3" aria-label="Environnement">
      <h2 className="text-sm font-bold text-white">Environnement <span className="font-normal text-tx3">· dernière occurrence</span></h2>
      <KeyValues rows={rows.map(([k, v]) => [k, k, v])} />
      {env.uptime_s != null && env.uptime_s < 300 && (
        <p className="text-xs text-amber">Le service venait de redémarrer : l’erreur peut venir d’un nouveau déploiement.</p>
      )}
    </section>
  )
}

/* ───────── Rapport complet (texte à copier) ───────── */

function buildReport(e) {
  const L = []
  const x = e.explain
  L.push(`[${e.level === 'error' ? 'Erreur' : 'Avertissement'}] ${e.category_label} · ${SOURCE[e.source] || e.source}`)
  L.push(e.message)
  if (e.subject) L.push(`Concerne : ${e.subject}`)
  L.push(`Occurrences : ${e.count} (aujourd'hui ${e.today}) · première fois ${fmtTime(e.first_seen, true)} · dernière fois ${fmtTime(e.last_seen, true)}`)
  if (e.version) L.push(`Version : ${e.version}${e.first_version && e.first_version !== e.version ? ` (apparue en ${e.first_version})` : ''}`)
  if (e.location) L.push(`Où : ${e.location}`)
  if (e.exceptions.length) L.push(`Exception : ${e.exceptions[e.exceptions.length - 1]}`)
  L.push('', `Ce qui s'est passé : ${x.what}`, `Conséquence : ${x.impact}`, `Que faire : ${x.fix}`)
  if (e.http) {
    L.push('', `Réponse du service : ${e.http.status ?? (e.http.smtp_code ? `SMTP ${e.http.smtp_code}` : 'aucune')} ${e.http.reason || ''} ${e.http.method || ''} ${e.http.url || ''}`.trim())
    if (e.http.body) L.push(e.http.body)
  }
  const rows = contextRows(e.context)
  if (rows.length) L.push('', 'Contexte :', ...rows.map(([, label, v]) => `  ${label} : ${v}`))
  if (e.breadcrumbs.length) L.push('', 'Juste avant :', ...e.breadcrumbs.map(b => `  ${b.at ? fmtTime(b.at) : ''} [${b.logger}] ${b.message}`))
  if (e.events.length > 1) L.push('', 'Occurrences récentes :', ...e.events.map(ev => `  ${fmtTime(ev.at, true)} · ${ev.subject || '—'}`))
  const env = e.env || {}
  if (Object.keys(env).length) L.push('', `Environnement : ${['service', 'version', 'branch', 'region', 'host'].map(k => env[k]).filter(Boolean).join(' · ')}${env.uptime_s != null ? ` · démarré depuis ${fmtDuration(env.uptime_s)}` : ''}`)
  if (e.detail) L.push('', 'Trace :', e.detail)
  return L.join('\n')
}
