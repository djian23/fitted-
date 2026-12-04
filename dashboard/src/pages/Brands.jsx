import { useEffect, useState, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'

const STATUS_COLORS = {
  discovered: 'bg-white/5 text-tx2',
  qualified:  'bg-blue/15 text-blue-t',
  contacted:  'bg-amber/15 text-amber',
  replied:    'bg-green/15 text-green',
  converted:  'bg-green/25 text-green',
}

function ScoreDots({ score = 0 }) {
  return (
    <div className="flex gap-1">
      {[1,2,3,4,5].map(i => (
        <span key={i} className={`w-2 h-2 rounded-full ${i <= score ? 'bg-blue' : 'bg-white/10'}`} />
      ))}
    </div>
  )
}

export default function Brands() {
  const [brands,  setBrands]  = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search,  setSearch]  = useState('')
  const [params] = useSearchParams()
  const [status,  setStatus]  = useState(params.get('status') || '')
  const [page,    setPage]    = useState(1)
  const [total,   setTotal]   = useState(0)
  const PER_PAGE = 25

  const load = useCallback(() => {
    setLoading(true)
    setError('')
    api.brands({ search, status, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setBrands(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [search, status, page])

  useEffect(() => { load() }, [load])

  const pages = Math.ceil(total / PER_PAGE)

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <p className="label mb-1">Prospection</p>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Marques</h1>
        </div>
        <span className="font-mono text-sm text-tx3">{total.toLocaleString('fr')} marques</span>
      </div>

      {/* Filters */}
      <div className="flex gap-3 flex-wrap">
        <input
          className="input max-w-xs"
          placeholder="Rechercher une marque..."
          value={search}
          onChange={e => { setSearch(e.target.value); setPage(1) }}
        />
        <select className="select w-44" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">Tous les statuts</option>
          <option value="discovered">Découverts</option>
          <option value="qualified">Qualifiés</option>
          <option value="contacted">Contactés</option>
          <option value="replied">Répondus</option>
          <option value="converted">Convertis</option>
        </select>
      </div>

      {/* Table */}
      {error && <p className="text-sm text-red">{error}</p>}

      <div className="card overflow-hidden">
        <table className="w-full">
          <thead>
            <tr className="bg-s2">
              <th className="table-th">Marque</th>
              <th className="table-th">Domaine</th>
              <th className="table-th">Secteur</th>
              <th className="table-th">Score</th>
              <th className="table-th">Statut</th>
              <th className="table-th">Décideur</th>
              <th className="table-th">Signaux</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={7} className="table-td text-center text-tx3 py-16">Chargement…</td></tr>
            ) : brands.length === 0 ? (
              <tr><td colSpan={7} className="table-td text-center text-tx3 py-16">Aucun résultat</td></tr>
            ) : brands.map(b => (
              <tr key={b.id} className="hover:bg-white/[0.02] transition-colors">
                <td className="table-td font-semibold text-white">{b.nom}</td>
                <td className="table-td font-mono text-xs">{b.domaine}</td>
                <td className="table-td">{b.secteur || '—'}</td>
                <td className="table-td"><ScoreDots score={b.score} /></td>
                <td className="table-td">
                  <span className={`badge ${STATUS_COLORS[b.status] || 'bg-white/5 text-tx3'}`}>
                    {b.status}
                  </span>
                </td>
                <td className="table-td text-xs">
                  {b.prenom_decideur || b.nom_decideur
                    ? `${b.prenom_decideur || ''} ${b.nom_decideur || ''}`.trim()
                    : <span className="text-tx3">—</span>}
                </td>
                <td className="table-td">
                  <div className="flex gap-1.5">
                    {b.a_pub_meta   && <Chip label="Meta" color="bg-blue/15 text-blue-t" />}
                    {b.est_ecommerce && <Chip label="Shop" color="bg-green/15 text-green" />}
                    {b.instagram_handle && <Chip label="IG" color="bg-white/8 text-tx2" />}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {pages > 1 && (
        <div className="flex items-center gap-2 justify-center">
          <button className="btn-ghost py-1.5 px-3 text-xs" onClick={() => setPage(p => Math.max(1, p-1))} disabled={page === 1}>← Préc.</button>
          <span className="font-mono text-xs text-tx3">{page} / {pages}</span>
          <button className="btn-ghost py-1.5 px-3 text-xs" onClick={() => setPage(p => Math.min(pages, p+1))} disabled={page === pages}>Suiv. →</button>
        </div>
      )}
    </div>
  )
}

function Chip({ label, color }) {
  return <span className={`badge ${color} text-[10px] px-2 py-0.5`}>{label}</span>
}
