import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Page, PageHeader, Pagination, Notice, StatusBadge, useDebounced, fmtNum } from '../components/ui'

const PER_PAGE = 25

function EngagementBar({ rate }) {
  const r = Number(rate) || 0
  const pct = Math.min(100, r * 20)
  const color = r >= 3 ? '#10B981' : r >= 1.5 ? '#2E44FF' : '#8A8FA1'
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-white/8 rounded-full overflow-hidden">
        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="font-mono text-xs text-tx2 tabular-nums">{r.toFixed(1)}%</span>
    </div>
  )
}

function Handle({ c }) {
  return (
    <a
      href={`https://instagram.com/${c.instagram_handle}`}
      target="_blank" rel="noreferrer"
      className="font-semibold text-white hover:text-blue-t transition-colors truncate"
    >
      @{c.instagram_handle}
    </a>
  )
}

function Stat({ label, value }) {
  return (
    <div className="min-w-0">
      <p className="label text-[10px]">{label}</p>
      <p className="font-mono text-sm text-tx tabular-nums truncate">{value}</p>
    </div>
  )
}

export default function Creators() {
  const [params] = useSearchParams()
  const [creators, setCreators] = useState([])
  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState('')
  const [search, setSearch]     = useState('')
  const [status, setStatus]     = useState(params.get('status') || '')
  const [page, setPage]         = useState(1)
  const [total, setTotal]       = useState(0)
  const q = useDebounced(search)

  useEffect(() => {
    setLoading(true)
    setError('')
    api.creators({ search: q, status, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setCreators(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [q, status, page])

  const pages = Math.ceil(total / PER_PAGE)

  return (
    <Page>
      <PageHeader
        eyebrow="Prospection"
        title="Créateurs"
        right={<span className="font-mono text-sm text-tx3 tabular-nums">{total.toLocaleString('fr')} créateurs</span>}
      />

      <div className="flex flex-col sm:flex-row gap-3">
        <input
          className="input sm:max-w-xs"
          type="search"
          placeholder="Handle ou nom…"
          value={search}
          onChange={e => { setSearch(e.target.value); setPage(1) }}
        />
        <select className="select sm:w-48" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">Tous les statuts</option>
          <option value="discovered">Découverts</option>
          <option value="qualified">Qualifiés</option>
          <option value="contacted">Contactés</option>
          <option value="replied">Répondus</option>
          <option value="registered">Inscrits</option>
        </select>
      </div>

      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : loading ? (
        <Notice>Chargement…</Notice>
      ) : creators.length === 0 ? (
        <Notice>Aucun créateur{search || status ? ' pour ces filtres' : ' pour l’instant'}</Notice>
      ) : (
        <>
          {/* Mobile : cartes */}
          <ul className="md:hidden space-y-3">
            {creators.map(c => (
              <li key={c.id} className="card p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex flex-col">
                    <Handle c={c} />
                    <span className="text-xs text-tx3 truncate">{c.niche || 'Niche inconnue'}</span>
                  </div>
                  <StatusBadge status={c.status} />
                </div>
                <div className="grid grid-cols-3 gap-3">
                  <Stat label="Followers" value={fmtNum(c.followers)} />
                  <Stat label="Vues moy." value={fmtNum(c.avg_views)} />
                  <Stat label="Partenariats" value={c.partenariats_count ?? 0} />
                </div>
                <div className="flex items-center justify-between gap-3 border-t border-white/5 pt-3">
                  <EngagementBar rate={c.engagement_rate} />
                  {c.email && <a href={`mailto:${c.email}`} className="font-mono text-xs text-green truncate">{c.email}</a>}
                </div>
              </li>
            ))}
          </ul>

          {/* Desktop : tableau */}
          <div className="hidden md:block card overflow-x-auto">
            <table className="w-full min-w-[900px]">
              <thead>
                <tr className="bg-s2">
                  <th className="table-th">Créateur</th>
                  <th className="table-th">Followers</th>
                  <th className="table-th">Engagement</th>
                  <th className="table-th">Vues moy.</th>
                  <th className="table-th">Partenariats</th>
                  <th className="table-th">Statut</th>
                  <th className="table-th">Email</th>
                </tr>
              </thead>
              <tbody>
                {creators.map(c => (
                  <tr key={c.id} className="hover:bg-white/[0.03] transition-colors">
                    <td className="table-td">
                      <div className="flex flex-col"><Handle c={c} /><span className="text-xs text-tx3">{c.niche || '—'}</span></div>
                    </td>
                    <td className="table-td font-mono tabular-nums">{fmtNum(c.followers)}</td>
                    <td className="table-td"><EngagementBar rate={c.engagement_rate} /></td>
                    <td className="table-td font-mono tabular-nums">{fmtNum(c.avg_views)}</td>
                    <td className="table-td font-mono tabular-nums">{c.partenariats_count ?? 0}</td>
                    <td className="table-td"><StatusBadge status={c.status} /></td>
                    <td className="table-td text-xs">
                      {c.email ? <span className="text-green font-mono">{c.email}</span> : <span className="text-tx3">—</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <Pagination page={page} pages={pages} onChange={setPage} />
    </Page>
  )
}
