import { useState } from 'react'
import { api, notifyChanged } from '../../api'
import { Alert, Field, Modal, Section, Seg, SentimentBadge, fmtDate, timeAgo } from '../ui'
import { Icon, dayLong, dueInfo, inDays, isoDay } from './outils'
import { WhatsAppTaskLink } from './Identite'

/* ───────── Séquences ───────── */
const SEQ_STATUS = {
  active:    { label: 'En cours',  cls: 'bg-blue/15 text-blue-t' },
  completed: { label: 'Terminée',  cls: 'bg-white/8 text-tx2' },
  replied:   { label: 'A répondu', cls: 'bg-green/15 text-green' },
  stopped:   { label: 'Arrêtée',   cls: 'bg-white/5 text-tx3' },
  failed:    { label: 'Échec',     cls: 'bg-red/15 text-red' },
}
const CANAL = { email: 'Email', linkedin: 'LinkedIn', instagram_dm: 'DM Instagram', tiktok_dm: 'DM TikTok', whatsapp: 'WhatsApp' }

function SequenceRow({ s }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  const active = s.status === 'active'
  const st = SEQ_STATUS[s.status] || { label: s.status, cls: 'bg-white/5 text-tx3' }
  const sent = Math.min(s.current_step, s.steps)

  async function stop() {
    setBusy(true); setError('')
    try {
      await api.stopEnrollment(s.id)
      notifyChanged()
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false); setConfirm(false)
    }
  }

  const next = !s.next_send_at ? null
    : new Date(s.next_send_at) <= new Date() ? 'prochain envoi au prochain créneau'
    : `prochain envoi le ${fmtDate(s.next_send_at, true)}`

  return (
    <li className={`py-3 first:pt-0 last:pb-0 border-b border-white/5 last:border-0 ${active ? '' : 'opacity-70'}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-bold text-white break-words">{s.nom}</p>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-xs text-tx3 tabular-nums">
            <span className={`badge ${st.cls}`}>{st.label}</span>
            <span>{CANAL[s.canal] || s.canal}</span>
            <span>{active ? `étape ${Math.min(s.current_step + 1, s.steps)} sur ${s.steps}` : `${sent || 'aucun'} message${sent > 1 ? 's' : ''} envoyé${sent > 1 ? 's' : ''} sur ${s.steps}`}</span>
          </p>
          {active && next && <p className="mt-1 text-xs text-tx2">{next.charAt(0).toUpperCase() + next.slice(1)}</p>}
          {s.last_error && <p className={`mt-1 text-xs break-words ${active ? 'text-amber' : 'text-red'}`}>{active ? 'Dernier essai raté : ' : 'Erreur : '}{s.last_error}</p>}
          {error && <p className="mt-1 text-xs text-red">{error}</p>}
        </div>
        {active && (confirm ? (
          <div className="flex flex-col sm:flex-row gap-1.5 shrink-0">
            <button className="btn-danger btn-sm min-h-[40px] sm:min-h-0" onClick={stop} disabled={busy}>{busy ? 'Arrêt…' : 'Confirmer'}</button>
            <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => setConfirm(false)} disabled={busy}>Annuler</button>
          </div>
        ) : (
          <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 shrink-0" onClick={() => setConfirm(true)}>Arrêter</button>
        ))}
      </div>
      {confirm && <p className="mt-2 text-xs text-tx3">Les prochains messages de cette séquence ne partiront plus. Tu ne pourras pas la relancer pour ce prospect.</p>}
    </li>
  )
}

export function Sequences({ sequences, onEnroll }) {
  const sorted = [...sequences].sort((a, b) => (b.status === 'active') - (a.status === 'active'))
  const actives = sequences.filter(s => s.status === 'active').length
  return (
    <Section
      title={<>Séquences{actives > 0 && <span className="ml-2 font-mono text-xs font-medium text-blue-t tabular-nums">{actives} en cours</span>}</>}
      right={<button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={onEnroll}><Icon name="plus" size={13} />Ajouter</button>}
    >
      {sorted.length === 0
        ? <p className="text-sm text-tx3">Aucune séquence. Ajoute ce prospect à une séquence pour lancer les envois et les relances automatiques.</p>
        : <ul>{sorted.map(s => <SequenceRow key={s.id} s={s} />)}</ul>}
    </Section>
  )
}

/* ───────── Relances ───────── */
function TaskRow({ t }) {
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  const due = dueInfo(t.due_date)

  async function done() {
    setBusy(true); setError('')
    try {
      await api.updateTask(t.id, { done: true })
      notifyChanged()
    } catch (e) {
      setError(e.message); setBusy(false)
    }
  }

  return (
    <li className="border-b border-white/5 last:border-0">
      <label className="flex items-center gap-3 min-h-[44px] py-1.5 cursor-pointer">
        <input type="checkbox" className="appearance-none w-5 h-5 shrink-0 rounded-md border border-white/30 bg-s2 cursor-pointer hover:border-white/60 checked:bg-blue checked:border-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue-l"
          checked={busy} disabled={busy} onChange={done}
          aria-label={`Marquer « ${t.title} » comme fait`} />
        <span className={`min-w-0 flex-1 text-sm break-words ${busy ? 'line-through text-tx3' : 'text-tx'}`}>{t.title}</span>
        <span className={`shrink-0 font-mono text-xs tabular-nums ${due.late ? 'text-red font-bold' : due.today ? 'text-amber' : 'text-tx3'}`}>{due.label}</span>
      </label>
      {t.link && !busy && <div className="pb-2 pl-8"><WhatsAppTaskLink task={t} /></div>}
      {error && <p className="pb-2 text-xs text-red">{error}</p>}
    </li>
  )
}

export function Tasks({ tasks, onPlan }) {
  const late = tasks.filter(t => dueInfo(t.due_date).late).length
  return (
    <Section
      title={<>Relances{late > 0 && <span className="ml-2 font-mono text-xs font-medium text-red tabular-nums">{late} en retard</span>}</>}
      right={<button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={onPlan}><Icon name="plus" size={13} />Planifier</button>}
    >
      {tasks.length === 0
        ? <p className="text-sm text-tx3">Aucune relance prévue. Planifie-en une pour ne pas oublier ce prospect.</p>
        : <ul>{tasks.map(t => <TaskRow key={t.id} t={t} />)}</ul>}
    </Section>
  )
}

const SHORTCUTS = [[1, 'Demain'], [3, 'Dans 3 jours'], [7, 'Dans une semaine']]

export function TaskModal({ kind, id, name, onClose }) {
  const [title, setTitle] = useState(`Relancer ${name}`)
  const [date, setDate]   = useState(inDays(3))
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  const past = date && date < isoDay()

  async function submit(e) {
    e?.preventDefault()
    if (busy || !title.trim() || !date) return
    setBusy(true); setError('')
    try {
      await api.createTask({ kind, prospect_id: id, title: title.trim(), due_date: date })
      notifyChanged()
      onClose()
    } catch (err) {
      setError(err.message); setBusy(false)
    }
  }

  return (
    <Modal
      title="Planifier une relance" onClose={onClose}
      footer={<>
        <button className="btn-ghost" onClick={onClose}>Annuler</button>
        <button className="btn-blue" onClick={submit} disabled={busy || !title.trim() || !date}>{busy ? 'Enregistrement…' : 'Planifier'}</button>
      </>}
    >
      <form onSubmit={submit} className="space-y-4">
        <Field label="Quoi faire">
          <input className="input" value={title} maxLength={200} onChange={e => setTitle(e.target.value)} />
        </Field>
        <div className="space-y-1.5">
          <span className="label">Quand</span>
          <div className="flex flex-wrap gap-2">
            {SHORTCUTS.map(([n, label]) => (
              <button key={n} type="button" aria-pressed={date === inDays(n)} onClick={() => setDate(inDays(n))}
                className={`btn-sm min-h-[40px] rounded-[10px] border font-bold transition-colors ${date === inDays(n) ? 'bg-white border-white text-bg' : 'border-white/20 text-tx hover:border-white/40'}`}>
                {label}
              </button>
            ))}
          </div>
          <input type="date" className="input [color-scheme:dark]" aria-label="Date de la relance" value={date} onChange={e => setDate(e.target.value)} />
          <p className={`text-xs ${past ? 'text-amber' : 'text-tx3'}`}>
            {!date ? 'Choisis une date.' : past ? 'Cette date est déjà passée : la relance sera tout de suite en retard.' : `À faire ${dayLong(date)}.`}
          </p>
        </div>
        {error && <Alert tone="error">{error}</Alert>}
        <button type="submit" hidden />
      </form>
    </Modal>
  )
}

/* ───────── Historique ───────── */
const MSG_STATUS = {
  queued:  { label: 'En file d’envoi', cls: 'bg-amber/15 text-amber' },
  failed:  { label: 'Échec de l’envoi', cls: 'bg-red/15 text-red' },
  bounced: { label: 'Rejeté', cls: 'bg-red/15 text-red' },
}
const ACTIVITY = {
  note:     { icon: 'note',     label: 'Note' },
  status:   { icon: 'status',   label: 'Statut' },
  sequence: { icon: 'sequence', label: 'Séquence' },
  match:    { icon: 'match',    label: 'Matching' },
  system:   { icon: 'dot',      label: 'Info' },
  whatsapp: { icon: 'whatsapp', label: 'WhatsApp' },
  tiktok:   { icon: 'tiktok',   label: 'TikTok' },
}

function Body({ text }) {
  const [open, setOpen] = useState(false)
  const lines = text.split('\n')
  const long = text.length > 240 || lines.length > 4
  const short = long ? lines.slice(0, 4).join('\n').slice(0, 240).trimEnd() + '…' : text
  return (
    <div className="mt-1">
      <p className="text-sm text-tx2 whitespace-pre-wrap break-words">{open ? text : short}</p>
      {long && (
        <button type="button" className="link text-xs font-bold py-1" aria-expanded={open} onClick={() => setOpen(o => !o)}>
          {open ? 'Réduire' : 'Tout lire'}
        </button>
      )}
    </div>
  )
}

function Entry({ t, onReply }) {
  const isMsg = t.kind === 'message'
  const inbound = t.direction === 'inbound'
  const st = isMsg ? MSG_STATUS[t.status] : null
  const channel = CANAL[t.type] || 'Email'
  const act = ACTIVITY[t.type] || ACTIVITY.system

  const tone = !isMsg ? (t.type === 'note' ? 'bg-white/10 text-white' : 'bg-white/5 text-tx3')
    : inbound ? 'bg-green/15 text-green'
    : t.status === 'failed' || t.status === 'bounced' ? 'bg-red/15 text-red'
    : t.status === 'queued' ? 'bg-amber/15 text-amber'
    : 'bg-blue/15 text-blue-t'
  const title = inbound ? `${channel} reçu` : st ? channel : `${channel} envoyé`
  const when = <time className="ml-auto shrink-0 font-mono text-xs text-tx3 tabular-nums" dateTime={t.at} title={fmtDate(t.at, true)}>{timeAgo(t.at)}</time>

  // Changement de statut, séquence, matching… : une simple ligne
  if (!isMsg && t.type !== 'note') {
    return (
      <li className="flex gap-3">
        <span className={`w-7 h-7 rounded-full grid place-items-center shrink-0 ${tone}`}><Icon name={act.icon} size={14} /></span>
        <div className="min-w-0 flex-1 pb-4 flex items-start gap-2 pt-1">
          <p className="min-w-0 text-sm text-tx2 break-words">{t.body}</p>
          {when}
        </div>
      </li>
    )
  }

  return (
    <li className="flex gap-3">
      <span className={`mt-0.5 w-7 h-7 rounded-full grid place-items-center shrink-0 ${tone}`}>
        <Icon name={isMsg ? (inbound ? 'in' : 'out') : act.icon} size={14} />
      </span>
      <div className="min-w-0 flex-1 pb-4">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 min-h-[28px]">
          <span className="text-sm font-bold text-white">{isMsg ? title : act.label}</span>
          {st && <span className={`badge ${st.cls}`}>{st.label}</span>}
          {inbound && <SentimentBadge sentiment={t.sentiment} />}
          {when}
        </div>
        {isMsg ? (
          <div className={`mt-1.5 rounded-xl border px-3 py-2.5 ${inbound ? 'border-green/25 bg-green/[0.06]' : 'border-white/8 bg-s2'}`}>
            {t.subject && <p className="text-sm font-bold text-tx break-words">{t.subject}</p>}
            {t.body && <Body text={t.body} />}
            {t.error && <p className="mt-1.5 text-xs text-red break-words">{t.error}</p>}
            {inbound && onReply && t.type === 'email' && (
              <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 mt-2.5" onClick={() => onReply(t)}>
                <Icon name="mail" size={13} />Répondre
              </button>
            )}
          </div>
        ) : (
          <p className="mt-0.5 text-sm text-tx whitespace-pre-wrap break-words">{t.body}</p>
        )}
      </div>
    </li>
  )
}

function NoteForm({ kind, id }) {
  const [text, setText]   = useState('')
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e?.preventDefault()
    if (!text.trim() || busy) return
    setBusy(true); setError('')
    try {
      await api.addNote(kind, id, text.trim())
      setText('')
      notifyChanged()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2">
      <textarea
        className="input h-[72px] resize-y" maxLength={4000} value={text} aria-label="Ajouter une note"
        placeholder="Ajouter une note : un appel, une info, la suite à donner…"
        onChange={e => setText(e.target.value)}
        onKeyDown={e => (e.metaKey || e.ctrlKey) && e.key === 'Enter' && submit()}
      />
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex justify-end">
        <button type="submit" className="btn-blue btn-sm min-h-[40px] sm:min-h-0" disabled={busy || !text.trim()}>{busy ? 'Ajout…' : 'Ajouter la note'}</button>
      </div>
    </form>
  )
}

export function Timeline({ kind, id, timeline, onReply }) {
  const [filter, setFilter] = useState('all')
  const messages = timeline.filter(t => t.kind === 'message').length
  const notes    = timeline.filter(t => t.kind === 'activity' && t.type === 'note').length
  const shown = timeline.filter(t => filter === 'all' || (filter === 'messages' ? t.kind === 'message' : t.kind === 'activity' && t.type === 'note'))
  return (
    <Section title="Historique" right={timeline.length > 0 && (
      <Seg label="Filtrer l’historique" value={filter} onChange={setFilter}
        options={[['all', 'Tout'], ['messages', `Échanges · ${messages}`], ['notes', `Notes · ${notes}`]]} />
    )}>
      <div className="space-y-5">
        <NoteForm kind={kind} id={id} />
        {timeline.length === 0 ? (
          <p className="text-sm text-tx3">Rien pour l’instant. Les emails envoyés, les réponses et tes notes apparaîtront ici.</p>
        ) : shown.length === 0 ? (
          <p className="text-sm text-tx3">{filter === 'messages' ? 'Aucun message échangé avec ce prospect.' : 'Aucune note sur ce prospect.'}</p>
        ) : (
          <ul>{shown.map(t => <Entry key={`${t.kind}-${t.id}`} t={t} onReply={onReply} />)}</ul>
        )}
        {timeline.length >= 200 && <p className="text-xs text-tx3">Seuls les 200 événements les plus récents sont affichés.</p>}
      </div>
    </Section>
  )
}
