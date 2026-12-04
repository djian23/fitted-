import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api'
import { domainLabel } from '../../lib/domains'
import { Alert, Seg, Spinner, StatusBadge, prospectName, useDebounced } from '../ui'
import { domainOf } from './shared'

// Clients d'abord, puis les prospects les plus avancés.
const RANK = { signed: 0, registered: 0, meeting: 1, replied: 2, contacted: 3, qualified: 4, discovered: 5, lost: 9 }
const SHOWN = 8

/** Choix du point de départ : une marque ou un créateur, trouvé par son nom. */
export default function StartPicker({ kind, onKind, onPick }) {
  const [query, setQuery]     = useState('')
  const [rows, setRows]       = useState([])
  const [total, setTotal]     = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')
  const search = useDebounced(query.trim(), 300)

  useEffect(() => {
    let alive = true
    setLoading(true); setError('')
    Promise.all([
      api.prospects(kind, { search, scope: 'clients', limit: 5 }),
      api.prospects(kind, { search, limit: 40 }),
    ])
      .then(([clients, all]) => {
        if (!alive) return
        const seen = new Set()
        const merged = [...clients.data, ...all.data].filter(p => !seen.has(p.id) && seen.add(p.id))
        merged.sort((a, b) => (RANK[a.status] ?? 6) - (RANK[b.status] ?? 6))
        setRows(merged.slice(0, SHOWN)); setTotal(all.total)
      })
      .catch(e => alive && setError(e.message))
      .finally(() => alive && setLoading(false))
    return () => { alive = false }
  }, [kind, search])

  const many = kind === 'brand' ? 'marques' : 'créateurs'

  return (
    <div className="space-y-4">
      <div className="flex flex-col sm:flex-row gap-3">
        <Seg value={kind} onChange={(k) => { onKind(k); setQuery('') }} label="Partir d’une marque ou d’un créateur"
          options={[['brand', 'Une marque'], ['creator', 'Un créateur']]} className="self-start shrink-0" />
        <div className="relative flex-1 min-w-0">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="absolute left-3 top-1/2 -translate-y-1/2 text-tx3 pointer-events-none" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
          <input className="input !pl-9" type="search" value={query} onChange={e => setQuery(e.target.value)}
            placeholder={kind === 'brand' ? 'Nom de la marque, site, ville…' : 'Compte Instagram ou TikTok, nom, ville…'}
            aria-label={kind === 'brand' ? 'Chercher une marque' : 'Chercher un créateur'} />
        </div>
      </div>

      {error && <Alert tone="error">Impossible de charger les {many} : {error}</Alert>}

      {!error && (
        <div>
          <p className="label mb-2 flex items-center gap-2">
            {search ? 'Résultats' : 'Clients et prospects les plus avancés'}
            {loading && <Spinner size={12} />}
          </p>
          {rows.length === 0 && !loading ? (
            <p className="text-sm text-tx2 py-6 text-center">
              {search
                ? <>Aucun résultat pour « {search} » parmi les {many}. Vérifie l’orthographe, ou ajoute la fiche depuis <Link className="link" to="/prospects">Prospects</Link>.</>
                : <>Aucun{kind === 'brand' ? 'e marque' : ' créateur'} pour l’instant. <Link className="link" to="/search">Lance une recherche</Link> pour en trouver.</>}
            </p>
          ) : (
            <ul className={`grid sm:grid-cols-2 gap-2 transition-opacity ${loading ? 'opacity-60' : ''}`}>
              {rows.map(p => (
                <li key={p.id} className="min-w-0">
                  <button type="button" onClick={() => onPick(kind, p.id)}
                    className="w-full min-h-[56px] flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-r bg-s2 border border-white/8 text-left hover:border-blue/60 hover:bg-s3 transition-colors">
                    <span className="min-w-0">
                      <span className="block text-sm font-bold text-white truncate">{prospectName(kind, p)}</span>
                      <span className="block text-xs text-tx2 truncate">
                        {[kind === 'creator' ? p.nom : null, domainOf(kind, p) ? domainLabel(domainOf(kind, p)) : 'Domaine à renseigner', p.ville].filter(Boolean).join(' · ')}
                      </span>
                    </span>
                    <StatusBadge status={p.status} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {total > rows.length && rows.length > 0 && (
            <p className="text-xs text-tx3 mt-2.5 tabular-nums">{rows.length} sur {total} {many}. Tape un nom pour trouver les autres.</p>
          )}
        </div>
      )}
    </div>
  )
}
