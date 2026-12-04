import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import { useProspect } from '../components/prospect-context'
import { WhatsAppTaskLink } from '../components/prospect/Identite'
import { Alert, DomainChip, Field, Kpi, Modal, Page, PageHeader, Seg, Spinner, StatusBadge, fmtDate, fmtInt, fmtNum, timeAgo, useDebounced, useOnChanged } from '../components/ui'
import { creatorLabel } from '../lib/tiktok.js'

/* ───────── Dates (les échéances sont des jours, sans heure) ───────── */
const pad = (n) => String(n).padStart(2, '0')
const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
const inDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return ymd(d) }
const noon = (day) => new Date(`${day}T12:00:00`)
const daysFromToday = (day) => Math.round((noon(day) - noon(inDays(0))) / 86_400_000)

function dueLabel(day) {
  const n = daysFromToday(day)
  if (n === 0) return 'Aujourd’hui'
  if (n === 1) return 'Demain'
  if (n === -1) return 'Hier · 1 jour de retard'
  if (n < 0) return `${fmtDate(noon(day))} · ${-n} jours de retard`
  return `${noon(day).toLocaleDateString('fr-FR', { weekday: 'short' })} ${fmtDate(noon(day))}`
}

const POSTPONE = [[1, 'Demain'], [3, '+3 jours'], [7, '+1 semaine']]
const TITLE_IDEAS = ['Relancer', 'Appeler', 'Envoyer une proposition', 'Fixer un rendez-vous']

const whoOf = (t) => ({
  kind: t.brand_id ? 'brand' : t.creator_id ? 'creator' : null,
  id: t.brand_id || t.creator_id,
  name: t.brand_nom || (t.creator_handle ? `@${t.creator_handle}` : ''),
})

export default function Tasks() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'done' ? 'done' : 'open'

  const [open, setOpen]       = useState(null)   // relances à faire (null = chargement)
  const [done, setDone]       = useState(null)   // relances terminées
  const [error, setError]     = useState('')
  const [actionError, setActionError] = useState('')
  const [undo, setUndo]       = useState(null)   // dernière relance cochée, pour annuler
  const [creating, setCreating] = useState(false)

  // Un chargement parti avant une action plus récente est ignoré : il effacerait ce qu'on vient d'afficher.
  const version = useRef(0)
  const load = useCallback(() => {
    const mine = ++version.current
    Promise.all([api.tasks(false), api.tasks(true)])
      .then(([a, b]) => { if (mine === version.current) { setOpen(a.data); setDone(b.data); setError('') } })
      .catch(e => mine === version.current && setError(e.message))
  }, [])
  useEffect(() => { load() }, [load])
  useOnChanged(load)

  useEffect(() => {
    if (!undo) return
    const t = setTimeout(() => setUndo(null), 8000)
    return () => clearTimeout(t)
  }, [undo])

  // Chaque action s'affiche tout de suite, puis est confirmée par le serveur (la liste se recharge).
  async function act(optimistic, request) {
    setActionError('')
    version.current++
    optimistic()
    try {
      await request()
      notifyChanged()
    } catch (e) {
      setActionError(e.message)
      load()
    }
  }

  const toggle = (t, isDone) => act(() => {
    if (isDone) {
      setOpen(l => l.filter(x => x.id !== t.id))
      setDone(l => [{ ...t, done_at: new Date().toISOString() }, ...l])
      setUndo(t)
    } else {
      setDone(l => l.filter(x => x.id !== t.id))
      setOpen(l => [...l, { ...t, done_at: null }].sort((a, b) => a.due_date.localeCompare(b.due_date)))
      setUndo(null)
    }
  }, () => api.updateTask(t.id, { done: isDone }))

  const patch = (t, changes) => act(() => {
    const apply = (l) => l.map(x => (x.id === t.id ? { ...x, ...changes } : x))
    setOpen(l => apply(l).sort((a, b) => a.due_date.localeCompare(b.due_date)))
    setDone(apply)
  }, () => api.updateTask(t.id, changes))

  const remove = (t) => {
    if (!window.confirm(`Supprimer la relance « ${t.title} » ?`)) return
    act(() => {
      setOpen(l => l.filter(x => x.id !== t.id))
      setDone(l => l.filter(x => x.id !== t.id))
    }, () => api.deleteTask(t.id))
  }

  const today = inDays(0)
  const late     = (open || []).filter(t => t.due_date < today)
  const dueToday = (open || []).filter(t => t.due_date === today)
  const upcoming = (open || []).filter(t => t.due_date > today)
  const handlers = { onToggle: toggle, onPatch: patch, onRemove: remove }

  return (
    <Page width="max-w-4xl">
      <PageHeader
        eyebrow="Pilotage"
        title="À faire"
        right={<button type="button" className="btn-blue" onClick={() => setCreating(true)}><PlusIcon /> Nouvelle relance</button>}
      />

      <div className="grid grid-cols-3 gap-2 sm:gap-3">
        {/* La couleur est posée sur le chiffre lui-même : le style de base des KPI l'emporte sur la prop tone. */}
        <Kpi label="En retard" value={open && <span className={late.length ? 'text-red' : ''}>{fmtInt(late.length)}</span>} />
        <Kpi label="Aujourd’hui" value={open && <span className={dueToday.length ? 'text-blue-t' : ''}>{fmtInt(dueToday.length)}</span>} />
        <Kpi label="À venir" value={open && fmtInt(upcoming.length)} />
      </div>

      <Seg
        value={tab} label="Relances à afficher"
        onChange={v => setParams(v === 'done' ? { tab: 'done' } : {}, { replace: true })}
        options={[['open', 'À faire'], ['done', 'Terminées']]}
      />

      {actionError && <Alert tone="error">L’action n’a pas pu être enregistrée : {actionError}</Alert>}
      {undo && tab === 'open' && (
        <div className="rounded-xl border border-green/30 bg-green/10 pl-3.5 pr-1.5 py-1 flex items-center justify-between gap-3 text-sm text-green" role="status">
          <span className="min-w-0 truncate">Relance terminée : {undo.title}</span>
          <button type="button" className="shrink-0 px-3 py-2 font-bold underline underline-offset-2 hover:text-white" onClick={() => toggle(undo, false)}>Annuler</button>
        </div>
      )}

      {error && (
        <Alert tone="error">
          Impossible de charger les relances : {error}{' '}
          <button type="button" className="font-bold underline underline-offset-2" onClick={load}>Réessayer</button>
        </Alert>
      )}
      {!open || !done ? (
        !error && <div className="card py-14 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement des relances…</div>
      ) : tab === 'open' ? (
        open.length === 0 ? (
          <div className="card py-12 px-5 text-center space-y-4">
            <p className="text-base font-bold text-white">Rien à faire pour l’instant</p>
            <p className="text-sm text-tx2 max-w-md mx-auto">
              Les relances se créent aussi toutes seules : dès qu’un prospect répond à un de tes emails,
              une relance « Répondre à… » apparaît ici. Tu peux aussi en ajouter une à la main.
            </p>
            <button type="button" className="btn-blue" onClick={() => setCreating(true)}><PlusIcon /> Nouvelle relance</button>
          </div>
        ) : (
          <div className="space-y-5">
            <Group title="En retard" tone="red" tasks={late} {...handlers} />
            <Group title="Aujourd’hui" tone="blue" tasks={dueToday} {...handlers} />
            <Group title="À venir" tasks={upcoming} {...handlers} />
          </div>
        )
      ) : done.length === 0 ? (
        <div className="card py-12 px-5 text-center text-sm text-tx2">
          Aucune relance terminée. Coche une relance dans « À faire » : elle arrivera ici, et tu pourras la rouvrir.
        </div>
      ) : (
        <Group title="Terminées" tasks={done} {...handlers} />
      )}

      {creating && <NewTaskModal onClose={() => setCreating(false)} />}
    </Page>
  )
}

function Group({ title, tone, tasks, ...handlers }) {
  if (tasks.length === 0) return null
  const color = { red: 'text-red', blue: 'text-blue-t' }[tone] || 'text-tx2'
  return (
    <section className={`card overflow-hidden ${tone === 'red' ? '!border-red/30' : ''}`}>
      <h2 className={`flex items-center gap-2 px-4 sm:px-5 py-3 border-b border-white/8 font-mono text-xs uppercase tracking-widest ${color} ${tone === 'red' ? 'bg-red/[0.06]' : ''}`}>
        {title}
        <span className="tabular-nums opacity-70">{fmtInt(tasks.length)}</span>
      </h2>
      <ul className="divide-y divide-white/5">
        {tasks.map(t => <TaskRow key={t.id} t={t} {...handlers} />)}
      </ul>
    </section>
  )
}

function TaskRow({ t, onToggle, onPatch, onRemove }) {
  const { open } = useProspect()
  const { kind, id, name } = whoOf(t)
  const isDone = Boolean(t.done_at)
  const late = !isDone && t.due_date < inDays(0)
  const [panel, setPanel]   = useState('')        // '' | 'postpone' | 'edit'
  const [title, setTitle]   = useState(t.title)
  const [date, setDate]     = useState(t.due_date)

  const saveTitle = (e) => {
    e.preventDefault()
    const clean = title.trim()
    if (clean && clean !== t.title) onPatch(t, { title: clean })
    setPanel('')
  }
  const postpone = (day) => { if (day && day !== t.due_date) onPatch(t, { due_date: day }); setPanel('') }

  return (
    <li className="flex gap-2 sm:gap-3 pl-2 pr-3 sm:pl-3 sm:pr-4 py-2.5">
      <button
        type="button" onClick={() => onToggle(t, !isDone)}
        className="group shrink-0 w-10 h-10 flex items-center justify-center"
        aria-label={isDone ? `Rouvrir : ${t.title}` : `Marquer comme fait : ${t.title}`} title={isDone ? 'Rouvrir' : 'Marquer comme fait'}
      >
        <span className={`w-[22px] h-[22px] rounded-[7px] border-2 flex items-center justify-center transition-colors
          ${isDone ? 'bg-green border-green text-bg' : 'border-white/30 text-transparent group-hover:border-green group-hover:text-green'}`}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5" /></svg>
        </span>
      </button>

      <div className="flex-1 min-w-0 py-1.5">
        <div className="md:flex md:items-start md:gap-4">
          <div className="flex-1 min-w-0">
            {panel === 'edit' ? (
              <form onSubmit={saveTitle} className="flex flex-col sm:flex-row gap-2">
                <input
                  className="input" value={title} maxLength={200} autoFocus aria-label="Titre de la relance"
                  onChange={e => setTitle(e.target.value)} onKeyDown={e => e.key === 'Escape' && setPanel('')}
                />
                <div className="flex gap-2">
                  <button type="submit" className="btn-blue flex-1" disabled={!title.trim()}>Enregistrer</button>
                  <button type="button" className="btn-ghost flex-1" onClick={() => setPanel('')}>Annuler</button>
                </div>
              </form>
            ) : (
              <p className={`text-[15px] font-bold leading-snug break-words ${isDone ? 'text-tx3 line-through' : 'text-white'}`}>{t.title}</p>
            )}
            <p className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-sm">
              <span className="min-w-0">
                {kind ? (
                  <button type="button" onClick={() => open(kind, id)} className="link font-semibold text-left break-words">{name}</button>
                ) : <span className="text-tx3">Sans prospect</span>}
                {kind && <span className="ml-2 text-xs text-tx3">{kind === 'brand' ? 'Marque' : 'Créateur'}</span>}
              </span>
              {isDone
                ? <span className="font-mono text-xs text-tx3 tabular-nums">Terminée {timeAgo(t.done_at)}</span>
                : <span className={`font-mono text-xs tabular-nums ${late ? 'text-red' : 'text-tx2'}`}>{dueLabel(t.due_date)}</span>}
            </p>
            {!isDone && t.link && <div className="mt-2"><WhatsAppTaskLink task={t} /></div>}
          </div>

          {panel !== 'edit' && (
            <div className="flex items-center gap-1 mt-1 md:mt-0 -ml-2 md:ml-0 shrink-0">
              {isDone ? (
                <button type="button" className="btn-ghost btn-sm !py-2.5 md:!py-1.5 ml-2 md:ml-0" onClick={() => onToggle(t, false)}>Rouvrir</button>
              ) : (
                <>
                  <button
                    type="button" aria-expanded={panel === 'postpone'}
                    onClick={() => { setDate(t.due_date); setPanel(p => (p === 'postpone' ? '' : 'postpone')) }}
                    className={`inline-flex items-center gap-1.5 h-10 px-2.5 rounded-xl text-sm font-semibold transition-colors ${panel === 'postpone' ? 'bg-white/8 text-white' : 'text-tx2 hover:text-white hover:bg-white/5'}`}
                  >
                    <ClockIcon /> Reporter
                  </button>
                  <IconButton label="Modifier le titre" onClick={() => { setTitle(t.title); setPanel('edit') }}>
                    <path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
                  </IconButton>
                </>
              )}
              <IconButton label="Supprimer la relance" danger onClick={() => onRemove(t)}>
                <path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3" />
              </IconButton>
            </div>
          )}
        </div>

        {panel === 'postpone' && (
          <div className="mt-2.5 card2 !rounded-xl p-3 space-y-2.5">
            <div className="flex flex-wrap gap-2">
              {POSTPONE.map(([n, label]) => (
                <button key={n} type="button" className="btn-ghost btn-sm !py-2.5 sm:!py-1.5" onClick={() => postpone(inDays(n))}>{label}</button>
              ))}
            </div>
            <form className="flex flex-col sm:flex-row gap-2" onSubmit={e => { e.preventDefault(); postpone(date) }}>
              <input type="date" className="input sm:!w-auto [color-scheme:dark]" value={date} onChange={e => setDate(e.target.value)} aria-label="Date précise" required />
              <button type="submit" className="btn-blue" disabled={!date || date === t.due_date}>Reporter à cette date</button>
            </form>
          </div>
        )}
      </div>
    </li>
  )
}

/* ───────── Nouvelle relance ───────── */
function NewTaskModal({ onClose }) {
  const [title, setTitle]       = useState('')
  const [date, setDate]         = useState(inDays(0))
  const [prospect, setProspect] = useState(null)   // { kind, id, name }
  const [busy, setBusy]         = useState(false)
  const [error, setError]       = useState('')

  const missing = [!title.trim() && 'un titre', !date && 'une date', !prospect && 'un prospect'].filter(Boolean)

  async function submit() {
    setBusy(true); setError('')
    try {
      await api.createTask({ kind: prospect.kind, prospect_id: prospect.id, title: title.trim(), due_date: date })
      notifyChanged()
      onClose()
    } catch (e) {
      setError(e.message)
      setBusy(false)
    }
  }

  return (
    <Modal
      title="Nouvelle relance" onClose={onClose}
      footer={<>
        <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
        <button type="button" className="btn-blue" onClick={submit} disabled={busy || missing.length > 0}>
          {busy ? 'Ajout…' : 'Ajouter la relance'}
        </button>
      </>}
    >
      <Field label="Quoi faire ?">
        <input className="input" value={title} maxLength={200} autoFocus placeholder="Ex. Relancer par téléphone" onChange={e => setTitle(e.target.value)} />
      </Field>
      <div className="flex flex-wrap gap-2 !mt-2">
        {TITLE_IDEAS.map(idea => (
          <button key={idea} type="button" className="chip min-h-[36px] hover:text-white hover:border-white/25" onClick={() => setTitle(idea)}>{idea}</button>
        ))}
      </div>

      <Field label="Pour quand ?">
        <input type="date" className="input [color-scheme:dark]" value={date} onChange={e => setDate(e.target.value)} />
      </Field>
      <div className="flex flex-wrap gap-2 !mt-2">
        {[[0, 'Aujourd’hui'], ...POSTPONE].map(([n, label]) => (
          <button
            key={n} type="button" aria-pressed={date === inDays(n)} onClick={() => setDate(inDays(n))}
            className={`chip min-h-[36px] ${date === inDays(n) ? '!bg-white !border-white !text-bg font-bold' : 'hover:text-white hover:border-white/25'}`}
          >{label}</button>
        ))}
      </div>

      <ProspectPicker value={prospect} onChange={setProspect} />

      {error && <Alert tone="error">{error}</Alert>}
      {missing.length > 0 && <p className="text-xs text-tx3">Pour ajouter la relance, il manque : {missing.join(', ')}.</p>}
    </Modal>
  )
}

/** Choix du prospect concerné : une relance est toujours rattachée à une marque ou à un créateur. */
function ProspectPicker({ value, onChange }) {
  const [kind, setKind]     = useState('brand')
  const [query, setQuery]   = useState('')
  const [result, setResult] = useState(null)   // { data, total }
  const [error, setError]   = useState('')
  const search = useDebounced(query.trim(), 250)

  useEffect(() => {
    if (value) return
    let alive = true
    setResult(null); setError('')
    api.prospects(kind, { search, limit: 6 })
      .then(d => alive && setResult(d))
      .catch(e => alive && setError(e.message))
    return () => { alive = false }
  }, [kind, search, value])

  if (value) {
    return (
      <div className="space-y-1.5">
        <span className="label">Pour qui ?</span>
        <div className="card2 !rounded-xl px-3.5 py-2.5 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="text-sm font-bold text-white truncate">{value.name}</p>
            <p className="text-xs text-tx3">{value.kind === 'brand' ? 'Marque' : 'Créateur'}</p>
          </div>
          <button type="button" className="btn-ghost btn-sm !py-2.5 sm:!py-1.5 shrink-0" onClick={() => onChange(null)}>Changer</button>
        </div>
      </div>
    )
  }

  const name = (p) => (kind === 'brand' ? p.nom : creatorLabel(p))
  return (
    <div className="space-y-2">
      <span className="label block">Pour qui ?</span>
      <div className="flex flex-col sm:flex-row gap-2">
        <Seg value={kind} onChange={setKind} options={[['brand', 'Marque'], ['creator', 'Créateur']]} label="Type de prospect" className="self-start shrink-0" />
        <input
          type="search" className="input" value={query} onChange={e => setQuery(e.target.value)}
          placeholder={kind === 'brand' ? 'Nom, site ou ville de la marque' : 'Compte Instagram ou TikTok, nom ou ville'} aria-label="Chercher un prospect"
        />
      </div>

      {error ? (
        <Alert tone="error">Recherche impossible : {error}</Alert>
      ) : !result ? (
        <p className="flex items-center gap-2 text-sm text-tx3 py-3"><Spinner /> Recherche…</p>
      ) : result.data.length === 0 ? (
        <p className="text-sm text-tx3 py-3">
          {search
            ? `Aucun${kind === 'brand' ? 'e marque' : ' créateur'} ne correspond à « ${search} ». Vérifie l’orthographe ou change de type.`
            : `Aucun${kind === 'brand' ? 'e marque' : ' créateur'} dans le CRM pour l’instant. Lance d’abord une recherche.`}
        </p>
      ) : (
        <>
          <ul className="card2 !rounded-xl divide-y divide-white/5 overflow-hidden">
            {result.data.map(p => (
              <li key={p.id}>
                <button
                  type="button" onClick={() => onChange({ kind, id: p.id, name: name(p) })}
                  className="w-full min-h-[48px] px-3.5 py-2 flex items-center justify-between gap-3 text-left hover:bg-white/5 transition-colors"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-bold text-white truncate">{name(p)}</span>
                    <span className="block text-xs text-tx3 truncate">
                      {(kind === 'brand'
                        ? [p.domaine, p.ville]
                        : [p.nom, p.followers != null && `${fmtNum(p.followers)} abonnés`, p.ville]
                      ).filter(Boolean).join(' · ') || '—'}
                    </span>
                  </span>
                  <span className="flex items-center gap-2 shrink-0">
                    <span className="hidden sm:inline-flex"><DomainChip slug={kind === 'brand' ? p.secteur : p.niche} /></span>
                    <StatusBadge status={p.status} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <p className="text-xs text-tx3">
            {result.total > result.data.length
              ? `${result.data.length} sur ${fmtInt(result.total)} : tape quelques lettres pour trouver le bon.`
              : search ? '' : 'Tape quelques lettres pour chercher.'}
          </p>
        </>
      )}
    </div>
  )
}

/* ───────── Icônes ───────── */
function IconButton({ label, danger, onClick, children }) {
  return (
    <button
      type="button" onClick={onClick} aria-label={label} title={label}
      className={`w-10 h-10 flex items-center justify-center rounded-xl text-tx2 transition-colors ${danger ? 'hover:text-red hover:bg-red/10' : 'hover:text-white hover:bg-white/5'}`}
    >
      <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
    </button>
  )
}

const ClockIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" />
  </svg>
)

const PlusIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
)
