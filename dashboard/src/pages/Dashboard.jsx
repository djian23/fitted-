import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import DealsKpis from '../components/Deals'
import FunnelChart from '../components/FunnelChart'
import FormAlerts from '../components/forms/FormAlerts'
import ActivityChart from '../components/charts/ActivityChart'
import SourcesChart from '../components/charts/SourcesChart'
import { C, TOOL_ORDER, toolColor } from '../components/charts/ChartKit'
import { Alert, Kpi, Page, PageHeader, Section, Seg, fmtInt, fmtPct, timeAgo, useOnChanged } from '../components/ui'
import { SOURCES, domainLabel } from '../lib/domains'

// Périodes calendaires (heure de Paris) : la flèche « ‹ » remonte d'une période, « › » revient vers aujourd'hui.
const PERIODS = [['day', 'Jour'], ['week', 'Semaine'], ['month', 'Mois'], ['year', 'Année']]
const UNIT = { day: 'heure', week: 'jour', month: 'jour', year: 'mois' }
const PREV = { day: 'la veille', week: 'la semaine d’avant', month: 'le mois d’avant', year: 'l’année d’avant' }
const CURRENT = { day: 'Aujourd’hui', week: 'Cette semaine', month: 'Ce mois-ci', year: 'Cette année' }

function periodStart(kind, offset) {
  const d = new Date()
  d.setHours(0, 0, 0, 0)
  if (kind === 'day') d.setDate(d.getDate() - offset)
  if (kind === 'week') d.setDate(d.getDate() - ((d.getDay() + 6) % 7) - 7 * offset)
  if (kind === 'month') { d.setDate(1); d.setMonth(d.getMonth() - offset) }
  if (kind === 'year') { d.setMonth(0, 1); d.setFullYear(d.getFullYear() - offset) }
  return d
}

/** « Cette semaine », « Hier », « Du 23 nov. au 29 nov. », « octobre 2026 »… */
function periodLabel(kind, offset) {
  if (offset === 0) return CURRENT[kind]
  if (kind === 'day' && offset === 1) return 'Hier'
  const start = periodStart(kind, offset)
  const short = (d) => d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })
  if (kind === 'day') return start.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
  if (kind === 'week') {
    const end = new Date(start); end.setDate(end.getDate() + 6)
    return `Du ${short(start)} au ${short(end)}${end.getFullYear() !== new Date().getFullYear() ? ` ${end.getFullYear()}` : ''}`
  }
  if (kind === 'month') return start.toLocaleDateString('fr-FR', { month: 'long', year: 'numeric' })
  return String(start.getFullYear())
}

function PeriodPicker({ value, onChange }) {
  const { kind, offset } = value
  const btn = 'h-9 w-9 shrink-0 inline-flex items-center justify-center rounded-full border border-white/10 text-tx2 hover:text-white hover:border-white/30 disabled:opacity-30 disabled:hover:text-tx2'
  const chevron = (d) => <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Seg value={kind} onChange={(k) => onChange({ kind: k, offset: 0 })} options={PERIODS} label="Découpage des statistiques" />
      <div className="flex items-center gap-1.5">
        <button type="button" className={btn} onClick={() => onChange({ kind, offset: offset + 1 })} aria-label="Période précédente">{chevron('M15 6l-6 6 6 6')}</button>
        <span className="text-sm font-semibold text-white min-w-[132px] text-center first-letter:uppercase" aria-live="polite">{periodLabel(kind, offset)}</span>
        <button type="button" className={btn} onClick={() => onChange({ kind, offset: offset - 1 })} disabled={offset === 0} aria-label="Période suivante">{chevron('M9 6l6 6-6 6')}</button>
      </div>
    </div>
  )
}

const pct = (n, base) => (base ? Math.round((n / base) * 1000) / 10 : 0)
const plural = (n, one, many) => `${fmtInt(n)} ${n > 1 ? many : one}`

/* ───────── Chargement d'un bloc ───────── */

// Le navigateur ne donne qu'un message en anglais quand le serveur ne répond pas.
const readable = (e) => (!e?.message || e instanceof TypeError ? 'le serveur ne répond pas. Vérifie ta connexion.' : e.message)

// Garde l'affichage précédent pendant qu'une nouvelle période se charge (pas de saut d'écran).
function useLoad(fn, deps) {
  const [state, setState] = useState({ data: null, loading: true, error: '' })
  const last = useRef(0)
  const load = useCallback(() => {
    const n = ++last.current
    setState(s => ({ ...s, loading: true, error: '' }))
    fn()
      .then(data => n === last.current && setState({ data, loading: false, error: '' }))
      .catch(e => n === last.current && setState(s => ({ ...s, loading: false, error: readable(e) })))
  }, deps) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load() }, [load])
  return { ...state, reload: load }
}

function Skeleton({ className = 'h-40' }) {
  return (
    <div className={`rounded-[14px] bg-white/[0.04] animate-pulse ${className}`} role="status" aria-label="Chargement…">
      <span className="sr-only">Chargement…</span>
    </div>
  )
}

/** Contenu d'un bloc : erreur lisible avec « Réessayer », squelette au premier chargement, sinon le contenu. */
function Block({ source, what, skeleton = 'h-40', children }) {
  if (source.error) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex-1 min-w-[220px]"><Alert tone="error">Impossible de charger {what} : {source.error}</Alert></div>
        <button className="btn-ghost btn-sm min-h-[40px]" onClick={source.reload}>Réessayer</button>
      </div>
    )
  }
  if (!source.data) return <Skeleton className={skeleton} />
  return <div className={`transition-opacity ${source.loading ? 'opacity-50' : ''}`} aria-busy={source.loading}>{children(source.data)}</div>
}

function Empty({ children }) {
  return <div className="rounded-[14px] border border-dashed border-white/10 px-4 py-8 text-center text-sm text-tx2">{children}</div>
}

const PeriodChip = ({ children }) => <span className="chip font-mono">{children}</span>

const Arrow = () => (
  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>
)

/* ───────── Aujourd'hui ───────── */

function Tile({ to, label, value, sub, tone, children }) {
  const color = { green: 'text-green', amber: 'text-amber' }[tone] || 'text-white'
  const body = (
    <>
      <span className="flex items-start justify-between gap-2">{label}{to && <span className="text-tx3 group-hover:text-white mt-0.5"><Arrow /></span>}</span>
      <b className={color}>{value}</b>
      {children}
      {sub && <span className="!text-xs !text-tx3">{sub}</span>}
    </>
  )
  return to
    ? <Link to={to} className="kpi group transition-colors hover:border-white/25 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue">{body}</Link>
    : <div className="kpi">{body}</div>
}

function Today({ stats, limit }) {
  const sent = stats.sent_today
  const full = limit != null && sent >= limit
  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
      <Tile to="/tasks" label="Relances à faire" value={fmtInt(stats.tasks_due)} tone={stats.tasks_due ? 'amber' : undefined}
            sub={stats.tasks_due ? 'Pour aujourd’hui ou en retard' : 'Rien en attente'} />
      <Tile to="/inbox?tone=to_handle" label="Réponses à traiter" value={fmtInt(stats.to_handle ?? stats.unread_positive)} tone={stats.to_handle ? 'green' : undefined}
            sub={stats.unread_positive ? `Dont ${fmtInt(stats.unread_positive)} positive${stats.unread_positive > 1 ? 's' : ''}, sans suite` : 'Positives et neutres sans suite'} />
      <Tile label="Emails envoyés aujourd’hui" tone={full ? 'amber' : undefined}
            value={<>{fmtInt(sent)}{limit != null && <span className="text-base font-bold text-tx3"> / {fmtInt(limit)}</span>}</>}
            sub={limit == null ? null : full ? 'Limite du jour atteinte' : `Limite : ${fmtInt(limit)} par jour`}>
        {limit != null && (
          <span className="block h-1.5 rounded-full bg-blue/20 my-1 overflow-hidden" role="img" aria-label={`${sent} emails envoyés sur ${limit} autorisés aujourd’hui`}>
            <span className={`block h-full rounded-full ${full ? 'bg-amber' : 'bg-blue'}`} style={{ width: `${Math.min(100, pct(sent, limit))}%` }} />
          </span>
        )}
      </Tile>
      <Tile to="/matching" label="Matchs en cours" value={fmtInt(stats.matches)} sub="Marque ↔ créateur" />
    </div>
  )
}

/* ───────── Mise en route ───────── */

function setupItems(s) {
  const items = []
  if (!s.mail?.connected) {
    items.push({ key: 'mail', title: 'Connecte ta boîte mail', text: 'Sans elle, aucun email ne part et les réponses n’arrivent pas ici.' })
  }
  const missing = SOURCES.filter(src => src.key && !s.integrations?.[src.key]).map(src => src.label)
  if (missing.length) {
    items.push({ key: 'tools', title: 'Ajoute les clés des outils de recherche', text: `Il manque : ${missing.join(', ')}. Sans clé, l’outil ne trouve aucun prospect.` })
  }
  if (!s.worker?.online) {
    items.push({
      key: 'worker', title: 'Le robot est hors ligne',
      text: `C’est lui qui lance les recherches et envoie les emails. ${s.worker?.seen_at ? `Vu pour la dernière fois ${timeAgo(s.worker.seen_at)}.` : 'Il ne s’est encore jamais connecté.'}`,
    })
  }
  return items
}

function Setup({ settings }) {
  const items = setupItems(settings)
  if (!items.length) return null
  return (
    <Section title="Mise en route" right={<span className="chip font-mono !border-amber/30 !text-amber">{plural(items.length, 'point à régler', 'points à régler')}</span>}>
      <ul className="divide-y divide-white/8 -my-3">
        {items.map(i => (
          <li key={i.key} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
            <span className="w-2 h-2 rounded-full bg-amber shrink-0" aria-hidden="true" />
            <div className="flex-1 min-w-[200px]">
              <p className="text-sm font-bold text-white">{i.title}</p>
              <p className="text-[13px] text-tx2 leading-snug">{i.text}</p>
            </div>
            <Link to="/settings" className="btn-ghost btn-sm min-h-[40px] ml-6 sm:ml-0">Ouvrir les réglages</Link>
          </li>
        ))}
      </ul>
    </Section>
  )
}

/* ───────── Retours sur les emails ───────── */

function ReplyBar({ email }) {
  const { contacted, positive, neutral, negative, replied } = email
  const parts = [
    { key: 'positive', label: 'Positives',    n: positive, color: C.green },
    { key: 'neutral',  label: 'Neutres',      n: neutral,  color: C.gray },
    { key: 'negative', label: 'Négatives',    n: negative, color: C.red },
    { key: 'none',     label: 'Sans réponse', n: Math.max(0, contacted - replied), color: 'rgba(255,255,255,0.10)' },
  ]
  // La barre représente tous les prospects contactés (les réponses peuvent, rarement, dépasser ce total).
  const whole = Math.max(contacted, replied, 1)
  const summary = parts.map(p => `${p.label} : ${p.n} (${fmtPct(pct(p.n, contacted))})`).join(', ')
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 mb-2.5">
        <h3 className="text-[13px] font-bold text-white">Ce qu’ont répondu les prospects contactés</h3>
        <span className="text-xs text-tx3">Chaque prospect compte une fois, avec sa dernière réponse</span>
      </div>
      <div className="flex gap-[2px] h-3.5" role="img" aria-label={`Sur ${contacted} prospects contactés. ${summary}`}>
        {parts.filter(p => p.n > 0).map(p => (
          <span key={p.key} className="h-full rounded-[4px] min-w-[4px]" title={`${p.label} : ${p.n}`}
                style={{ width: `${(p.n / whole) * 100}%`, background: p.color }} />
        ))}
      </div>
      <ul className="grid grid-cols-2 lg:grid-cols-4 gap-x-4 gap-y-3 mt-3.5">
        {parts.map(p => (
          <li key={p.key} className="min-w-0">
            <p className="flex items-center gap-2 text-[13px] text-tx2">
              <span className="w-2.5 h-2.5 rounded-[3px] shrink-0" style={{ background: p.color }} />{p.label}
            </p>
            <b className="block mt-0.5 font-mono text-xl font-bold text-white tabular-nums leading-tight">{fmtInt(p.n)}</b>
            <p className="text-xs text-tx3 leading-snug">
              <span className="font-mono text-tx2 tabular-nums">{fmtPct(pct(p.n, contacted))}</span> des contactés
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}

function Emails({ stats, period, mailConnected }) {
  const e = stats.email
  const p = stats.previous_email
  const activity = stats.activity
  const hasActivity = activity.some(d => d.sent || d.replies)
  const before = (n, text) => (p ? `${text} · ${fmtInt(n)} ${PREV[period.kind]}` : text)

  if (!e.sent && !e.replied) {
    return (
      <Empty>
        {mailConnected === false
          ? <>Aucun email envoyé. <Link to="/settings" className="link">Connecte ta boîte mail</Link>, puis inscris des prospects à une séquence.</>
          : <>Aucun email envoyé sur cette période. <Link to="/sequences" className="link">Lance une séquence</Link> pour contacter tes prospects.</>}
      </Empty>
    )
  }
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Emails envoyés" value={fmtInt(e.sent)} sub={before(p?.sent, 'Relances comprises')} />
        <Kpi label="Prospects contactés" value={fmtInt(e.contacted)} sub={before(p?.contacted, 'Ont reçu au moins un email')} />
        <Kpi label="Taux de réponse" value={fmtPct(e.reply_rate)} tone="blue"
             sub={`${plural(e.replied, 'a répondu', 'ont répondu')} sur ${plural(e.contacted, 'contacté', 'contactés')}`} />
        <Kpi label="Rejets" value={fmtInt(e.bounced)} tone={e.bounced ? 'amber' : undefined}
             sub={`${fmtPct(e.bounce_rate)} des emails envoyés · adresse invalide`} />
      </div>

      <ReplyBar email={e} />

      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 mb-3">
          <h3 className="text-[13px] font-bold text-white">Envoyés et réponses par {UNIT[period.kind]}</h3>
          <span className="text-xs text-tx3 first-letter:uppercase">{periodLabel(period.kind, period.offset)}</span>
        </div>
        {hasActivity
          ? <ActivityChart data={activity} unit={UNIT[period.kind]} />
          : <Empty>Aucun envoi ni réponse sur cette période.</Empty>}
      </div>
    </div>
  )
}

/* ───────── Entonnoirs ───────── */

function Funnels({ stats, pipeline, chip }) {
  // « qualified » de l'API = seulement ceux qui sont encore à cette étape : on y ajoute ceux qui l'ont dépassée.
  const steps = (f, won, e = '', meeting) => [
    { key: 'total',     label: `Découvert${e}s`, count: f.total },
    { key: 'qualified', label: `Qualifié${e}s`,  count: f.qualified + f.contacted },
    { key: 'contacted', label: `Contacté${e}s`,  count: f.contacted },
    { key: 'replied',   label: 'Ont répondu',    count: f.replied },
    ...(meeting == null ? [] : [{ key: 'meeting', label: 'RDV', count: meeting }]),
    { key: 'won', label: won, count: f.won },
  ]
  // RDV : donné par l'API pour les prospects de la période (le pipeline sert de secours avec une ancienne API)
  const stage = (s) => pipeline?.find(p => p.stage === s)?.count
  const meeting = stats.brands.meeting ?? (pipeline ? (stage('meeting') || 0) + (stage('signed') || 0) : null)
  const blocks = [
    { kind: 'brand', title: 'Marques', f: stats.brands, steps: steps(stats.brands, 'Signées', 'e', meeting),
      empty: 'Aucune marque pour l’instant.', wonLabel: 'signée', wonLabels: 'signées',
      contacted: ['contactée', 'contactées'], lost: ['perdue', 'perdues'] },
    { kind: 'creator', title: 'Créateurs', f: stats.creators, steps: steps(stats.creators, 'Inscrits'),
      empty: 'Aucun créateur pour l’instant.', wonLabel: 'inscrit', wonLabels: 'inscrits',
      contacted: ['contacté', 'contactés'], lost: ['perdu', 'perdus'] },
  ]
  return (
    <div className="grid lg:grid-cols-2 gap-5 sm:gap-6">
      {blocks.map(b => (
        <Section key={b.kind} title={`Entonnoir ${b.title.toLowerCase()}`}
                 right={<span className="flex items-center gap-3"><PeriodChip>{chip}</PeriodChip>
                   <Link to={`/prospects?type=${b.kind}`} className="link text-xs inline-flex items-center min-h-[40px] -my-2.5">Voir la liste</Link></span>}>
          {b.f.total ? (
            <>
              <FunnelChart steps={b.steps} />
              <p className="text-xs text-tx2 mt-2">
                Prospects trouvés sur la période, et jusqu’où ils sont allés depuis.{' '}
                {plural(b.f.won, b.wonLabel, b.wonLabels)} sur {plural(b.f.contacted, ...b.contacted)}, soit {fmtPct(pct(b.f.won, b.f.contacted))}
                {b.f.lost > 0 && <> · {plural(b.f.lost, ...b.lost)}</>}
              </p>
            </>
          ) : (
            <Empty>{b.empty} <Link to="/search" className="link">Lance une recherche</Link> pour remplir l’entonnoir.</Empty>
          )}
        </Section>
      ))}
    </div>
  )
}

/* ───────── Recherche de prospects ───────── */

// Les outils inconnus de la palette sont regroupés dans « Autres ».
function chartData(src) {
  const known = (k) => TOOL_ORDER.includes(k)
  const rows = src.daily.map(d => {
    const row = { date: d.date, total: d.total }
    Object.entries(d).forEach(([k, v]) => {
      if (k === 'date' || k === 'total') return
      const key = known(k) ? k : 'autres'
      row[key] = (row[key] || 0) + v
    })
    return row
  })
  const used = (k) => rows.some(r => r[k])
  const tools = TOOL_ORDER.filter(used).map(k => ({ key: k, label: src.labels?.[k] || k, color: toolColor(k) }))
  if (used('autres')) tools.push({ key: 'autres', label: 'Autres', color: C.other })
  return { rows, tools }
}

const TOOL_COLS = [
  ['today', 'Aujourd’hui', 'Auj.'], ['week', '7 jours', '7 j'], ['month', '30 jours', '30 j'], ['total', 'Total', 'Total'],
  ['qualified', 'Qualifiés', 'Qualifiés'], ['with_email', 'Avec email', 'Avec email'],
  ['contacted', 'Contactés', 'Contactés'], ['replied', 'Ont répondu', 'Réponses'],
]
const SHARE_COLS = ['qualified', 'with_email', 'contacted', 'replied'] // affichés avec leur part du total

function ToolName({ tool, label }) {
  return (
    <span className="inline-flex items-center gap-2 min-w-0">
      <span className="w-2.5 h-2.5 rounded-[3px] shrink-0" style={{ background: tool ? toolColor(tool) : 'transparent', boxShadow: tool ? 'none' : 'inset 0 0 0 1.5px #A3A7B4' }} />
      <span className="truncate">{label}</span>
    </span>
  )
}

function ToolsTable({ src }) {
  const rows = [...src.tools, { ...src.global, tool: '', label: 'Tous les outils', isGlobal: true }]
  const share = (r, k) => (SHARE_COLS.includes(k) && r.total ? fmtPct(Math.round(pct(r[k], r.total))) : null)
  return (
    <>
      {/* Grand écran : tableau */}
      <div className="hidden xl:block">
        <table className="w-full">
          <thead>
            <tr>
              <th className="table-th !px-3">Outil</th>
              {TOOL_COLS.map(([k, l]) => <th key={k} className="table-th !px-3 !text-right">{l}</th>)}
            </tr>
          </thead>
          <tbody>
            {rows.map(r => (
              <tr key={r.tool || 'global'} className={r.isGlobal ? 'bg-white/[0.03]' : ''}>
                <td className={`table-td !px-3 ${r.isGlobal ? 'font-bold text-white !border-b-0 rounded-l-xl' : 'text-tx'}`}><ToolName tool={r.tool} label={r.label} /></td>
                {TOOL_COLS.map(([k], i) => (
                  <td key={k} className={`table-td !px-3 text-right font-mono tabular-nums whitespace-nowrap ${r.isGlobal ? 'font-bold !border-b-0' : ''} ${r.isGlobal && i === TOOL_COLS.length - 1 ? 'rounded-r-xl' : ''}`}>
                    <span className={r[k] ? 'text-white' : 'text-tx3'}>{fmtInt(r[k])}</span>
                    {SHARE_COLS.includes(k) && <span className="inline-block w-12 text-xs font-normal text-tx3">{share(r, k) || ''}</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Mobile et tablette : une carte par outil */}
      <ul className="grid sm:grid-cols-2 gap-3 xl:hidden">
        {[...rows].sort((a, b) => Boolean(b.isGlobal) - Boolean(a.isGlobal)).map(r => (
          <li key={r.tool || 'global'} className={`card2 p-3.5 ${r.isGlobal ? '!border-white/20' : ''}`}>
            <p className="text-sm font-bold text-white mb-2.5"><ToolName tool={r.tool} label={r.label} /></p>
            <dl className="grid grid-cols-4 gap-x-2 gap-y-2.5">
              {TOOL_COLS.map(([k, , short]) => (
                <div key={k} className="min-w-0">
                  <dt className="text-[11px] text-tx3 leading-tight truncate">{short}</dt>
                  <dd className="font-mono text-sm tabular-nums leading-snug">
                    <span className={r[k] ? 'text-white font-bold' : 'text-tx3'}>{fmtInt(r[k])}</span>
                    {share(r, k) && <span className="block text-[11px] text-tx3">{share(r, k)}</span>}
                  </dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
      <p className="text-xs text-tx3 mt-3">
        Total : depuis le début. Qualifiés, avec email, contactés et ont répondu : nombre et part du total de l’outil.
      </p>
    </>
  )
}

function Sources({ src, period }) {
  const found = src.daily.reduce((n, d) => n + d.total, 0)
  const { rows, tools } = chartData(src)
  const unit = UNIT[period.kind]
  const g = src.global
  if (!g.total) {
    return <Empty>Aucun prospect trouvé pour l’instant. <Link to="/search" className="link">Lance une recherche</Link> pour voir ici ce que ramène chaque outil.</Empty>
  }
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="Trouvés sur la période" value={fmtInt(found)} tone="blue"
             sub={<span className="first-letter:uppercase inline-block">{periodLabel(period.kind, period.offset)}</span>} />
        <Kpi label="Aujourd’hui" value={fmtInt(g.today)} sub="Tous outils confondus" />
        <Kpi label="7 derniers jours" value={fmtInt(g.week)} sub="Tous outils confondus" />
        <Kpi label="30 derniers jours" value={fmtInt(g.month)} sub="Tous outils confondus" />
      </div>

      <div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 mb-3">
          <h3 className="text-[13px] font-bold text-white">Prospects trouvés par {unit} et par outil</h3>
          <span className="text-xs text-tx3 first-letter:uppercase">{periodLabel(period.kind, period.offset)}</span>
        </div>
        {found
          ? <SourcesChart data={rows} tools={tools} unit={unit} />
          : <Empty>Aucun prospect trouvé sur cette période. <Link to="/search" className="link">Lance une recherche</Link>.</Empty>}
      </div>

      <div>
        <h3 className="text-[13px] font-bold text-white mb-3">Ce que ramène chaque outil</h3>
        <ToolsTable src={src} />
      </div>
    </div>
  )
}

/* ───────── Par domaine, par séquence ───────── */

const Num = ({ n, tone }) => {
  const color = !n ? 'text-tx3' : { green: 'text-green', red: 'text-red' }[tone] || 'text-white'
  return <span className={`font-mono text-sm tabular-nums text-right ${color}`}>{typeof n === 'number' ? fmtInt(n) : n}</span>
}
const Head = ({ children, left }) => <span className={`label !text-[10px] ${left ? '' : 'text-right'}`}>{children}</span>

function Domains({ rows }) {
  if (!rows.length) {
    return <Empty>Aucun prospect classé par domaine. <Link to="/search" className="link">Lance une recherche</Link> par domaine pour comparer.</Empty>
  }
  const grid = 'grid grid-cols-[minmax(0,1fr)_62px_62px_52px] sm:grid-cols-[minmax(0,1fr)_84px_84px_84px] gap-x-2 items-center'
  return (
    <div>
      <div className={`${grid} pb-2 border-b border-white/8`}>
        <Head left>Domaine</Head><Head>Contactés</Head><Head>Réponses</Head><Head>Gagnés</Head>
      </div>
      <ul className="divide-y divide-white/5">
        {rows.map(d => (
          <li key={d.domaine} className={`${grid} py-2.5`}>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-white leading-snug">{domainLabel(d.domaine)}</p>
              <p className="text-xs text-tx3 leading-snug">{plural(d.brands, 'marque', 'marques')} · {plural(d.creators, 'créateur', 'créateurs')}</p>
            </div>
            <Num n={d.contacted} /><Num n={d.replied} /><Num n={d.won} tone="green" />
          </li>
        ))}
      </ul>
      <p className="text-xs text-tx3 mt-3">Gagnés : marques signées et créateurs inscrits.</p>
    </div>
  )
}

function Sequences({ rows }) {
  if (!rows.length) {
    return <Empty>Aucune séquence n’a envoyé de message sur cette période. <Link to="/sequences" className="link">Ouvre les séquences</Link> pour en lancer une.</Empty>
  }
  const cols = [['Envoyés', s => <Num n={s.sent} />], ['Réponse', s => <Num n={fmtPct(s.reply_rate)} />],
                ['Positifs', s => <Num n={s.positive} tone="green" />], ['Négatifs', s => <Num n={s.negative} tone="red" />]]
  const grid = 'sm:grid sm:grid-cols-[minmax(0,1fr)_60px_64px_60px_60px] sm:gap-x-2 sm:items-center'
  return (
    <div>
      <div className={`hidden ${grid} pb-2 border-b border-white/8`}>
        <Head left>Séquence</Head>{cols.map(([l]) => <Head key={l}>{l}</Head>)}
      </div>
      <ul className="divide-y divide-white/5 -mt-2.5 sm:mt-0">
        {rows.map(s => (
          <li key={s.id} className={`${grid} py-2.5`}>
            <div className="min-w-0">
              <Link to="/sequences" className="link text-sm font-semibold block leading-snug py-1 sm:py-0">{s.nom}</Link>
              <p className="text-xs text-tx3">
                {CHANNELS.find(c => c.key === s.canal)?.label || 'Email'} · {s.target_type === 'creator' ? 'Créateurs' : 'Marques'} · {plural(s.contacted, 'contacté', 'contactés')}{s.active ? '' : ' · en pause'}
              </p>
            </div>
            {/* Mobile : les quatre chiffres sous le nom, chacun avec son libellé */}
            <dl className="grid grid-cols-4 gap-2 mt-2 sm:contents">
              {cols.map(([l, render]) => (
                <div key={l} className="flex flex-col sm:contents">
                  <dt className="text-[11px] text-tx3 sm:hidden">{l}</dt>
                  <dd className="flex sm:justify-end">{render(s)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
      <p className="text-xs text-tx3 mt-3">Taux de réponse : prospects ayant répondu sur prospects contactés par la séquence.</p>
    </div>
  )
}

/* ───────── Par canal ───────── */

// Canaux de prospection, dans l'ordre d'affichage. « manual » : envoyés à la main depuis l'appli, puis notés ici.
const CHANNELS = [
  { key: 'email', label: 'Email', color: C.blue, unit: ['email', 'emails'] },
  { key: 'linkedin', label: 'LinkedIn', color: C.cyan, unit: ['message', 'messages'] },
  { key: 'instagram_dm', label: 'Instagram', color: C.blueL, unit: ['DM', 'DM'] },
  { key: 'tiktok_dm', label: 'TikTok', color: C.pink, unit: ['DM', 'DM'], manual: true },
  { key: 'whatsapp', label: 'WhatsApp', color: C.green, unit: ['message', 'messages'], manual: true },
]

function Channels({ rows }) {
  const by = Object.fromEntries((rows || []).map(r => [r.channel, r]))
  const list = CHANNELS.map(c => ({ ...c, ...(by[c.key] || { sent: 0, contacted: 0, replied: 0, positive: 0, reply_rate: 0 }) }))
  const max = Math.max(1, ...list.map(c => c.sent))
  if (!list.some(c => c.sent || c.replied)) {
    return <Empty>Aucun message envoyé sur cette période, tous canaux confondus. <Link to="/sequences" className="link">Lance une séquence</Link> pour contacter tes prospects.</Empty>
  }
  const cols = [['Envoyés', c => <Num n={c.sent} />], ['Contactés', c => <Num n={c.contacted} />],
                ['Réponse', c => <Num n={fmtPct(c.reply_rate)} />], ['Positifs', c => <Num n={c.positive} tone="green" />]]
  const grid = 'sm:grid sm:grid-cols-[minmax(0,1fr)_64px_72px_64px_60px] sm:gap-x-2 sm:items-center'
  return (
    <div>
      <div className={`hidden ${grid} pb-2 border-b border-white/8`}>
        <Head left>Canal</Head>{cols.map(([l]) => <Head key={l}>{l}</Head>)}
      </div>
      <ul className="divide-y divide-white/5 -mt-2.5 sm:mt-0">
        {list.map(c => (
          <li key={c.key} className={`${grid} py-2.5`}>
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-sm font-semibold text-white">
                <span className="w-2.5 h-2.5 rounded-[3px] shrink-0" style={{ background: c.color }} aria-hidden="true" />{c.label}
                {c.manual && <span className="text-[11px] font-normal text-tx3">à la main</span>}
              </p>
              <span className="block h-1.5 rounded-full bg-white/5 mt-1.5 overflow-hidden sm:mr-4" aria-hidden="true">
                <span className="block h-full rounded-full" style={{ width: `${(c.sent / max) * 100}%`, background: c.color }} />
              </span>
            </div>
            <dl className="grid grid-cols-4 gap-2 mt-2 sm:contents">
              {cols.map(([l, render]) => (
                <div key={l} className="flex flex-col sm:contents">
                  <dt className="text-[11px] text-tx3 sm:hidden">{l}</dt>
                  <dd className="flex sm:justify-end">{render(c)}</dd>
                </div>
              ))}
            </dl>
          </li>
        ))}
      </ul>
      <p className="text-xs text-tx3 mt-3">Taux de réponse : prospects ayant répondu sur ce canal, sur prospects contactés par ce canal. TikTok et WhatsApp : messages envoyés depuis l’appli, puis notés dans le CRM.</p>
    </div>
  )
}

/* ───────── Page ───────── */

export default function Dashboard() {
  const [period, setPeriod] = useState({ kind: 'week', offset: 0 })
  const query = { period: period.kind, offset: period.offset }
  const stats = useLoad(() => api.stats(query), [period.kind, period.offset])
  const sources = useLoad(() => api.sourceStats(query), [period.kind, period.offset])
  const settings = useLoad(() => api.settings(), [])
  // Sert seulement à l'étape « RDV » de l'entonnoir marques : sans lui, l'étape n'est pas affichée.
  const pipeline = useLoad(() => api.pipeline('brand').catch(() => null), [])

  const reloadAll = useCallback(() => { stats.reload(); sources.reload(); pipeline.reload() }, [stats.reload, sources.reload, pipeline.reload])
  useOnChanged(reloadAll)

  const mail = settings.data?.mail
  const chip = periodLabel(period.kind, period.offset)

  return (
    <Page>
      <PageHeader title="Vue d’ensemble"
                  right={<PeriodPicker value={period} onChange={setPeriod} />}>
        <p className="text-sm text-tx2 mt-1">Tes envois, tes retours et ce que ramène la recherche de prospects.</p>
      </PageHeader>

      <section aria-label="Aujourd’hui" className="space-y-3">
        <h2 className="label">Aujourd’hui</h2>
        <Block source={stats} what="les chiffres du jour" skeleton="h-[108px]">
          {s => <Today stats={s} limit={mail?.daily_limit} />}
        </Block>
        <FormAlerts />
      </section>

      <section aria-label="Affaires" className="space-y-3">
        <h2 className="label">Affaires avec les marques</h2>
        <Block source={stats} what="les affaires" skeleton="h-[108px]">
          {s => <DealsKpis deals={s.deals} period={chip} />}
        </Block>
      </section>

      {settings.error
        ? <Block source={settings} what="l’état des réglages" />
        : settings.data && <Setup settings={settings.data} />}

      <Section title="Retours sur les emails" right={<PeriodChip>{chip}</PeriodChip>}>
        <Block source={stats} what="les retours sur les emails" skeleton="h-96">
          {s => <Emails stats={s} period={period} mailConnected={mail?.connected} />}
        </Block>
      </Section>

      <Section title="Par canal" right={<PeriodChip>{chip}</PeriodChip>}>
        <Block source={stats} what="les canaux" skeleton="h-72">{s => <Channels rows={s.channels} />}</Block>
      </Section>

      {stats.data
        ? <div className={`transition-opacity ${stats.loading ? 'opacity-50' : ''}`}><Funnels stats={stats.data} pipeline={pipeline.data} chip={chip} /></div>
        : <Section title="Entonnoirs marques et créateurs"><Block source={stats} what="les entonnoirs" skeleton="h-56" /></Section>}

      <Section title="Recherche de prospects" right={<PeriodChip>{chip}</PeriodChip>}>
        <Block source={sources} what="la recherche de prospects" skeleton="h-96">
          {src => <Sources src={src} period={period} />}
        </Block>
      </Section>

      <div className="grid xl:grid-cols-2 gap-5 sm:gap-6 items-start">
        <Section title="Par domaine" right={<PeriodChip>{chip}</PeriodChip>}>
          <Block source={stats} what="les domaines" skeleton="h-56">{s => <Domains rows={s.by_domain} />}</Block>
        </Section>
        <Section title="Par séquence" right={<PeriodChip>{chip}</PeriodChip>}>
          <Block source={stats} what="les séquences" skeleton="h-56">{s => <Sequences rows={s.by_sequence} />}</Block>
        </Section>
      </div>
    </Page>
  )
}
