import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyChanged } from '../../api'
import { Alert, Notice, Spinner, timeAgo, fmtDate } from '../ui'
import PitchBlock from './PitchBlock'
import { NameLink, ProfileLine, Reasons, STAGE, STAGES, ScoreRing, StageBadge } from './shared'
import { creatorLabel } from '../../lib/tiktok.js'

/** Étape du match, modifiable d'un geste. */
function StageStepper({ value, onChange, disabled }) {
  const idx = STAGES.findIndex(([v]) => v === value)
  return (
    <div className="flex flex-wrap items-stretch gap-2">
      <div className="flex flex-1 min-w-[250px] p-1 gap-1 rounded-[14px] bg-s2 border border-white/10" role="group" aria-label="Étape du match">
        {STAGES.map(([v, label], i) => (
          <button key={v} type="button" disabled={disabled} aria-pressed={v === value} onClick={() => v !== value && onChange(v)}
            className={`flex-1 min-h-[40px] px-1 rounded-[10px] text-xs sm:text-sm font-bold transition-colors whitespace-nowrap ${
              v === value ? 'bg-white text-bg' : i < idx ? 'bg-blue/15 text-blue-t hover:text-white' : 'text-tx2 hover:text-white'}`}>
            {label}
          </button>
        ))}
      </div>
      <button type="button" disabled={disabled} aria-pressed={value === 'declined'} onClick={() => value !== 'declined' && onChange('declined')}
        className={`min-h-[40px] px-4 rounded-[14px] border text-xs sm:text-sm font-bold transition-colors ${
          value === 'declined' ? 'bg-red/15 border-red/40 text-red' : 'border-white/10 text-tx2 hover:text-red hover:border-red/40'}`}>
        Refusé
      </button>
    </div>
  )
}

function Party({ label, kind, p }) {
  return (
    <div className="min-w-0 flex-1 basis-40">
      <p className="label !text-[11px] mb-0.5">{label}</p>
      <NameLink kind={kind} p={p} className="block text-base sm:text-lg font-extrabold text-white" />
      <ProfileLine kind={kind} p={p} />
    </div>
  )
}

function MatchCard({ match }) {
  const [status, setStatus] = useState(match.status)
  const [note, setNote]     = useState(match.note || '')
  const [savedNote, setSavedNote] = useState(match.note || '')
  const [busy, setBusy]     = useState('')        // 'status' | 'note' | 'delete'
  const [error, setError]   = useState('')

  // La liste se recharge après chaque action : on reprend l'étape et la note enregistrées,
  // sans écraser une note en cours de saisie.
  useEffect(() => { setStatus(match.status) }, [match.status])
  useEffect(() => {
    const next = match.note || ''
    setSavedNote(prev => { setNote(n => (n.trim() === prev ? next : n)); return next })
  }, [match.note])

  async function run(what, action, rollback) {
    setBusy(what); setError('')
    try {
      await action()
      notifyChanged()   // la page recharge les matchs
    } catch (e) {
      rollback?.()
      setError(e.message)
    } finally {
      setBusy('')
    }
  }

  const changeStatus = (next) => {
    const prev = status
    setStatus(next)
    run('status', () => api.updateMatch(match.id, { status: next }), () => setStatus(prev))
  }
  const saveNote = () => run('note', async () => {
    await api.updateMatch(match.id, { note: note.trim() || null })
    setSavedNote(note.trim()); setNote(note.trim())
  })
  const remove = () => {
    if (!window.confirm(`Supprimer le match ${match.brand.nom} ↔ ${creatorLabel(match.creator)} ?`)) return
    run('delete', () => api.deleteMatch(match.id))
  }

  // En haut à droite sur grand écran, en bas de carte sur téléphone.
  const deleteButton = (
    <button type="button" className="btn-danger btn-sm min-h-[40px] sm:min-h-[34px]" onClick={remove} disabled={Boolean(busy)}>
      {busy === 'delete' ? 'Suppression…' : 'Supprimer'}
    </button>
  )
  const contractLink = (
    <Link to={`/contracts?new=1&match_id=${match.id}`} className="btn-ghost btn-sm min-h-[40px] sm:min-h-[34px]">Générer un contrat</Link>
  )

  return (
    <article className={`card p-4 sm:p-5 space-y-4 ${busy === 'delete' ? 'opacity-50' : ''}`}>
      <div className="flex items-start gap-3.5 sm:gap-4">
        <ScoreRing score={match.score} size={52} />
        <div className="min-w-0 flex-1 flex flex-wrap items-center gap-x-4 gap-y-2.5">
          <Party label="Marque" kind="brand" p={match.brand} />
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-tx3 shrink-0 hidden sm:block" aria-hidden="true"><path d="M7 8 3 12l4 4M17 8l4 4-4 4M3 12h18"/></svg>
          <Party label="Créateur" kind="creator" p={match.creator} />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <StageBadge status={status} />
        <span className="font-mono text-xs text-tx3">Enregistré le {fmtDate(match.created_at)} · modifié {timeAgo(match.updated_at)}</span>
        <span className="hidden sm:flex ml-auto gap-2">{contractLink}{deleteButton}</span>
      </div>

      <Reasons items={match.reasons} />

      <div>
        <p className="label mb-2 flex items-center gap-2">Étape {busy === 'status' && <Spinner size={12} />}</p>
        <StageStepper value={status} onChange={changeStatus} disabled={Boolean(busy)} />
      </div>

      <div>
        <label className="flex flex-col gap-1.5">
          <span className="label">Note</span>
          <textarea className="input h-[68px] resize-y" value={note} maxLength={2000} onChange={e => setNote(e.target.value)}
            placeholder="Ajoute une note : budget, dates, ce qui a été dit…" />
        </label>
        {note.trim() !== savedNote && (
          <div className="flex gap-2 mt-2">
            <button type="button" className="btn-blue btn-sm min-h-[40px]" onClick={saveNote} disabled={Boolean(busy)}>{busy === 'note' ? 'Enregistrement…' : 'Enregistrer la note'}</button>
            <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={() => setNote(savedNote)} disabled={Boolean(busy)}>Annuler</button>
          </div>
        )}
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      <PitchBlock brand={match.brand} creator={match.creator} pitch={match.pitch} />
      <div className="sm:hidden flex justify-end gap-2">{contractLink}{deleteButton}</div>
    </article>
  )
}

/** Vue « Matchs enregistrés » : suivi par étape. */
export default function SavedMatches({ matches, loading, error, reload, onFind }) {
  const [stage, setStage] = useState('')
  const count = (s) => matches.filter(m => m.status === s).length
  const filters = [['', 'Tous', matches.length], ...[...STAGES, ['declined', STAGE.declined.label]].map(([v, l]) => [v, l, count(v)])]
  const shown = stage ? matches.filter(m => m.status === stage) : matches

  if (loading && matches.length === 0) return <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement des matchs…</span></Notice>
  if (error && matches.length === 0) {
    return (
      <div className="space-y-3">
        <Alert tone="error">Impossible de charger les matchs : {error}</Alert>
        <button type="button" className="btn-ghost" onClick={reload}>Réessayer</button>
      </div>
    )
  }
  if (matches.length === 0) {
    return (
      <div className="card py-12 px-5 text-center space-y-3">
        <p className="text-base font-bold text-white">Aucun match enregistré</p>
        <p className="text-sm text-tx2 max-w-md mx-auto">Pars d’une marque ou d’un créateur, choisis un profil qui colle, puis enregistre le match pour suivre la mise en relation ici.</p>
        <button type="button" className="btn-blue" onClick={onFind}>Trouver un match</button>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {error && <Alert tone="error">La liste n’a pas pu être mise à jour : {error}</Alert>}
      <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrer par étape">
        {filters.map(([v, label, n]) => (
          <button key={v || 'all'} type="button" aria-pressed={stage === v} onClick={() => setStage(v)}
            className={`min-h-[40px] inline-flex items-center gap-2 px-3.5 rounded-full border text-sm font-bold transition-colors ${
              stage === v ? 'bg-white border-white text-bg' : 'border-white/10 text-tx2 hover:text-white hover:border-white/30'}`}>
            {label}
            <span className={`font-mono text-xs tabular-nums ${stage === v ? 'text-bg/60' : 'text-tx3'}`}>{n}</span>
          </button>
        ))}
      </div>

      {shown.length === 0 ? (
        <Notice>Aucun match à l’étape « {STAGE[stage]?.label} ». Change l’étape d’un match pour le voir ici.</Notice>
      ) : (
        <div className="space-y-4">
          {shown.map(m => <MatchCard key={m.id} match={m} />)}
        </div>
      )}
    </div>
  )
}
