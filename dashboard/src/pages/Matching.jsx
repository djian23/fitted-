import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Page, PageHeader, Seg, useOnChanged } from '../components/ui'
import FindMatch from '../components/matching/FindMatch'
import SavedMatches from '../components/matching/SavedMatches'

/**
 * Matching marque ↔ créateur.
 * L'adresse garde l'état : ?brand_id=… ou ?creator_id=… (point de départ), ?vue=enregistres (suivi).
 */
export default function Matching() {
  const [params, setParams] = useSearchParams()
  const view = params.get('vue') === 'enregistres' ? 'saved' : 'find'
  const brandId = params.get('brand_id'), creatorId = params.get('creator_id')
  const start = brandId ? { kind: 'brand', id: brandId } : creatorId ? { kind: 'creator', id: creatorId } : null

  const [matches, setMatches] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')

  const loadMatches = useCallback(() => {
    api.matches()
      .then(d => { setMatches(d.data); setError('') })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])
  useEffect(() => { loadMatches() }, [loadMatches])
  useOnChanged(loadMatches)

  const update = (patch) => setParams(prev => {
    const next = new URLSearchParams(prev)
    Object.entries(patch).forEach(([k, v]) => (v ? next.set(k, v) : next.delete(k)))
    return next
  })
  const setView  = (v) => { update({ vue: v === 'saved' ? 'enregistres' : null }); window.scrollTo(0, 0) }
  const setStart = (kind, id) => update({ brand_id: kind === 'brand' ? id : null, creator_id: kind === 'creator' ? id : null })

  return (
    <Page width="max-w-5xl">
      <PageHeader eyebrow="Marque ↔ créateur" title="Matching">
        <p className="text-sm text-tx2 mt-1.5 max-w-xl">Trouve le bon créateur pour une marque (ou l’inverse), avec quoi dire à chacun.</p>
      </PageHeader>

      <Seg value={view} onChange={setView} label="Vue" className="max-w-full"
        options={[
          ['find', 'Trouver un match'],
          ['saved', <>Matchs enregistrés <span className="font-mono text-xs tabular-nums opacity-60 ml-1">{loading ? '…' : matches.length}</span></>],
        ]} />

      {view === 'find'
        ? <FindMatch start={start} onStart={setStart} onSeeSaved={() => setView('saved')} />
        : <SavedMatches matches={matches} loading={loading} error={error} reload={loadMatches} onFind={() => setView('find')} />}
    </Page>
  )
}
