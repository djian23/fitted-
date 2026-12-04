import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyChanged } from '../../api'
import { domainLabel } from '../../lib/domains'
import { Alert, Notice, Spinner, StatusBadge, prospectName, useOnChanged } from '../ui'
import { useProspect } from '../prospect-context'
import PitchBlock from './PitchBlock'
import StartPicker from './StartPicker'
import { KIND_LABEL, NameLink, ProfileFacts, ProfileLine, Reasons, ScoreRing, StageBadge, domainOf, otherKind } from './shared'

/** Enregistrer une suggestion comme match, avec une note facultative. */
function SaveMatch({ row, brandId, creatorId, onSaved, onSeeSaved }) {
  const [editing, setEditing] = useState(false)
  const [note, setNote]       = useState('')
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')

  if (row.match_id) {
    return (
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <span className="text-sm text-tx2">Match enregistré</span>
        <StageBadge status={row.match_status} />
        <button type="button" className="link text-sm ml-auto py-2" onClick={onSeeSaved}>Voir le suivi</button>
      </div>
    )
  }

  async function save() {
    setBusy(true); setError('')
    try {
      const m = await api.createMatch({ brand_id: brandId, creator_id: creatorId, note: note.trim() || null })
      onSaved(row.id, m)
      notifyChanged()   // met à jour le compteur des matchs enregistrés
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!editing) {
    return (
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="text-xs text-tx3">Ce duo te plaît ? Garde-le pour suivre la mise en relation.</p>
        <button type="button" className="btn-blue w-full sm:w-auto" onClick={() => setEditing(true)}>Enregistrer ce match</button>
      </div>
    )
  }
  return (
    <div className="space-y-2.5">
      <label className="flex flex-col gap-1.5">
        <span className="label">Note (facultative)</span>
        <textarea className="input h-20 resize-y" value={note} maxLength={2000} autoFocus onChange={e => setNote(e.target.value)}
          placeholder="Ex. : à proposer pour la collection de printemps" />
      </label>
      {error && <Alert tone="error">Le match n’a pas été enregistré : {error}</Alert>}
      <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
        <button type="button" className="btn-ghost" onClick={() => { setEditing(false); setError('') }} disabled={busy}>Annuler</button>
        <button type="button" className="btn-blue" onClick={save} disabled={busy}>{busy ? 'Enregistrement…' : 'Enregistrer ce match'}</button>
      </div>
    </div>
  )
}

function SuggestionCard({ rank, kind, row, base, baseKind, defaultOpen, onSaved, onSeeSaved }) {
  const brand   = baseKind === 'brand' ? base : row
  const creator = baseKind === 'brand' ? row : base
  return (
    <article className="card p-4 sm:p-5 space-y-4">
      <div className="flex items-center gap-3.5 sm:gap-4">
        <ScoreRing score={row.match_score} />
        <div className="min-w-0 flex-1">
          <p className="label !text-[11px] mb-0.5">N° {rank} · compatibilité {row.match_score}/100</p>
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <NameLink kind={kind} p={row} className="text-lg font-extrabold text-white" />
            <StatusBadge status={row.status} />
          </div>
          <ProfileLine kind={kind} p={row} />
        </div>
      </div>

      <ProfileFacts kind={kind} p={row} />
      <Reasons items={row.match_reasons} />
      <PitchBlock brand={brand} creator={creator} pitch={row.pitch} defaultOpen={defaultOpen} />
      <div className="pt-1">
        <SaveMatch row={row} brandId={brand.id} creatorId={creator.id} onSaved={onSaved} onSeeSaved={onSeeSaved} />
      </div>
    </article>
  )
}

/** Rappel du point de départ. */
function BaseCard({ kind, base, onChange }) {
  return (
    <section className="card p-4 sm:p-5 space-y-3.5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="label mb-1">Point de départ · {KIND_LABEL[kind]}</p>
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <NameLink kind={kind} p={base} className="text-xl font-extrabold text-white" />
            <StatusBadge status={base.status} />
          </div>
          <ProfileLine kind={kind} p={base} />
        </div>
        <button type="button" className="btn-ghost btn-sm min-h-[40px] shrink-0" onClick={onChange}>Changer</button>
      </div>
      <ProfileFacts kind={kind} p={base} />
    </section>
  )
}

/** Vue « Trouver un match ». start = { kind, id } ou null. */
export default function FindMatch({ start, onStart, onSeeSaved }) {
  const { open } = useProspect()
  const [pickKind, setPickKind] = useState(start?.kind || 'brand')
  const [result, setResult]     = useState(null)   // { base, data }
  const [loading, setLoading]   = useState(false)
  const [error, setError]       = useState('')
  const reqId = useRef(0)
  const startKind = start?.kind, startId = start?.id

  const load = useCallback(async (silent = false) => {
    if (!startId) return
    const id = ++reqId.current
    if (!silent) { setLoading(true); setResult(null) }
    setError('')
    try {
      const d = await api.suggestMatches({ [startKind === 'brand' ? 'brand_id' : 'creator_id']: startId, limit: 30 })
      if (id === reqId.current) setResult(d)
    } catch (e) {
      if (id === reqId.current) { setError(e.message); setResult(null) }
    } finally {
      if (id === reqId.current) setLoading(false)
    }
  }, [startKind, startId])

  useEffect(() => {
    if (startKind) setPickKind(startKind)
    if (startId) load()
    else { reqId.current++; setResult(null); setError(''); setLoading(false) }
  }, [startKind, startId, load])

  // Une fiche modifiée ailleurs (domaine, email…) change les suggestions et les messages.
  const refresh = useCallback(() => { load(true) }, [load])
  useOnChanged(refresh)

  function markSaved(rowId, match) {
    setResult(r => r && { ...r, data: r.data.map(x => (x.id === rowId ? { ...x, match_id: match.id, match_status: match.status } : x)) })
  }

  if (!start) {
    return (
      <div className="space-y-5">
        <section className="card p-4 sm:p-5 space-y-4">
          <div>
            <h2 className="text-base font-bold text-white">D’où veux-tu partir ?</h2>
            <p className="text-sm text-tx2 mt-1">
              Choisis une marque ou un créateur. Tu obtiens les meilleurs profils du même domaine, classés par compatibilité,
              avec le message à envoyer à la marque et au créateur.
            </p>
          </div>
          <StartPicker kind={pickKind} onKind={setPickKind} onPick={onStart} />
        </section>
      </div>
    )
  }

  const kind = otherKind(start.kind)            // type des profils proposés
  const many = kind === 'creator' ? 'créateurs' : 'marques'
  const base = result?.base
  const rows = result?.data || []

  return (
    <div className="space-y-5">
      {loading && <Notice><span className="inline-flex items-center gap-2"><Spinner /> Recherche des meilleurs profils…</span></Notice>}

      {error && (
        <section className="card p-4 sm:p-5 space-y-3">
          <Alert tone="error">{error}</Alert>
          <div className="flex flex-col sm:flex-row gap-2">
            {!/introuvable/i.test(error) && <>
              <button type="button" className="btn-blue" onClick={() => open(start.kind, start.id)}>Ouvrir la fiche</button>
              <button type="button" className="btn-ghost" onClick={() => load()}>Réessayer</button>
            </>}
            <button type="button" className="btn-ghost" onClick={() => onStart(null)}>Choisir un autre point de départ</button>
          </div>
        </section>
      )}

      {base && <BaseCard kind={start.kind} base={base} onChange={() => onStart(null)} />}

      {base && rows.length > 0 && (
        <>
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <h2 className="text-base font-bold text-white">
              <span className="tabular-nums">{rows.length}</span> {rows.length > 1 ? many : many.slice(0, -1)} à proposer à {prospectName(start.kind, base)}
            </h2>
            <p className="text-xs text-tx3">Classés par compatibilité, sur 100</p>
          </div>
          <div className="space-y-4">
            {rows.map((row, i) => (
              <SuggestionCard key={row.id} rank={i + 1} kind={kind} row={row} base={base} baseKind={start.kind}
                defaultOpen={i === 0} onSaved={markSaved} onSeeSaved={onSeeSaved} />
            ))}
          </div>
        </>
      )}

      {base && rows.length === 0 && !loading && (
        <div className="card py-12 px-5 text-center space-y-3">
          <p className="text-base font-bold text-white">
            {kind === 'creator' ? 'Aucun créateur' : 'Aucune marque'} à proposer pour l’instant
          </p>
          <p className="text-sm text-tx2 max-w-md mx-auto">
            Un match se fait dans le même domaine, et tu n’as pas encore de {many} en « {domainLabel(domainOf(start.kind, base))} ».
            Lance une recherche de {many} dans ce domaine, puis reviens ici.
          </p>
          <Link to="/search" className="btn-blue">Lancer une recherche</Link>
        </div>
      )}
    </div>
  )
}
