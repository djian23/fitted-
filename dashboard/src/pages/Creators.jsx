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

function EngagementBar({ rate = 0 }) {
  const pct = Math.min(100, rate * 20) // 5% = 100%
  const color = rate >= 3 ? '#10B981' : rate >= 1.5 ? '#2E44FF' : '#6E7385'
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-white/8 rounded-full overflow-hidden">
        <div className="h-full rounded-full transition-all" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="font-mono text-xs text-tx3">{rate?.toFixed(1)}%</span>
    </div>
  )
}

export default function Creators() {
  const [creators, setCreators] = useState([])
  const [loading,  setLoading]  = useState(true)
  const [error, setError] = useState('')
  const [search,   setSearch]   = useState('')
  const [params] = useSearchParams()
  const [status,   setStatus]   = useState(params.get('status') || '')
  const [page,     setPage]     = useState(1)
  const [total,    setTotal]    = useState(0)
  const PER_PAGE = 25

  const load = useCallback(() => {
    setLoading(true)
    setError('')
    api.creators({ search, status, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setCreators(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [search, status, page])

  useEffect(() => { load() }, [load])

  const pages = Math.ceil(total / PER_PAGE)

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <p className="label mb-1">Prospection</p>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Créateurs</h1>
        </div>
        <span className="font-mono text-sm text-tx3">{total.toLocaleString('fr')} créateurs</span>
      </div>

      <div className="flex gap-3 flex-wrap">
        <input
          className="input max-w-xs"
          placeholder="Rechercher un créateur…"
          value={search}
          onChange={e => { setSearch(e.target.value); setPage(1) }}
        />
        <select className="select w-44" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">Tous les statuts</option>
          <option value="discovered">Découverts</option>
          <option value="qualified">Qualifiés</option>
          <option value="contacted">Contactés</option>
          <option value="replied">Répondus</option>
        </select>
      </div>

      {error && <p className="text-sm text-red">{error}</p>}

      <div className="card overflow-hidden">
        <table className="w-full">
          <thead>
            <tr className="bg-s2">
              <th className="table-th">Handle</th>
              <th className="table-th">Niche</th>
              <th className="table-th">Followers</th>
              <th className="table-th">Engagement</th>
              <th className="table-th">Vues moy.</th>
              <th className="table-th">Partenariats</th>
              <th className="table-th">Statut</th>
              <th className="table-th">Email</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={8} className="table-td text-center text-tx3 py-16">Chargement…</td></tr>
            ) : creators.length === 0 ? (
              <tr><td colSpan={8} className="table-td text-center text-tx3 py-16">Aucun résultat</td></tr>
            ) : creators.map(c => (
              <tr key={c.id} className="hover:bg-white/[0.02] transition-colors">
                <td className="table-td">
                  <a
                    href={`https://instagram.com/${c.instagram_handle}`}
                    target="_blank" rel="noreferrer"
                    className="font-semibold text-white hover:text-blue-t transition-colors"
                  >
                    @{c.instagram_handle}
                  </a>
                </td>
                <td className="table-td text-tx2">{c.niche || '—'}</td>
                <td className="table-td font-mono text-sm">{fmtNum(c.followers)}</td>
                <td className="table-td"><EngagementBar rate={c.engagement_rate} /></td>
                <td className="table-td font-mono text-sm text-tx3">{fmtNum(c.avg_views)}</td>
                <td className="table-td font-mono text-sm">{c.partenariats_count ?? 0}</td>
                <td className="table-td">
                  <span className={`badge ${STATUS_COLORS[c.status] || 'bg-white/5 text-tx3'}`}>
                    {c.status}
                  </span>
                </td>
                <td className="table-td text-xs">
                  {c.email
                    ? <span className="text-green font-mono">{c.email}</span>
                    : <span className="text-tx3">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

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

function fmtNum(n) {
  if (!n) return '—'
  if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M'
  if (n >= 1_000)     return (n / 1_000).toFixed(0) + 'k'
  return String(n)
}
