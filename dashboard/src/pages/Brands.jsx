import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Page, PageHeader, Pagination, Notice, StatusBadge, useDebounced } from '../components/ui'

const PER_PAGE = 25

function ScoreDots({ score = 0 }) {
  return (
    <div className="flex gap-1" aria-label={`Score ${score} sur 5`}>
      {[1, 2, 3, 4, 5].map(i => (
        <span key={i} className={`w-2 h-2 rounded-full ${i <= score ? 'bg-blue' : 'bg-white/10'}`} />
      ))}
    </div>
  )
}

function Signals({ b }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {b.a_pub_meta && <Chip label="Meta" color="bg-blue/15 text-blue-t" />}
      {b.est_ecommerce && <Chip label="Shop" color="bg-green/15 text-green" />}
      {b.instagram_handle && <Chip label="IG" color="bg-white/8 text-tx2" />}
    </div>
  )
}

function Chip({ label, color }) {
  return <span className={`badge ${color} text-[10px] px-2 py-0.5`}>{label}</span>
}

const decideur = b => `${b.prenom_decideur || ''} ${b.nom_decideur || ''}`.trim()

export default function Brands() {
  const [params] = useSearchParams()
  const [brands, setBrands]   = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError]     = useState('')
  const [search, setSearch]   = useState('')
  const [status, setStatus]   = useState(params.get('status') || '')
  const [page, setPage]       = useState(1)
  const [total, setTotal]     = useState(0)
  const q = useDebounced(search)

  useEffect(() => {
    setLoading(true)
    setError('')
    api.brands({ search: q, status, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      .then(d => { setBrands(d.data); setTotal(d.total) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [q, status, page])

  const pages = Math.ceil(total / PER_PAGE)

  return (
    <Page>
      <PageHeader
        eyebrow="Prospection"
        title="Marques"
        right={<span className="font-mono text-sm text-tx3 tabular-nums">{total.toLocaleString('fr')} marques</span>}
      />

      <div className="flex flex-col sm:flex-row gap-3">
        <input
          className="input sm:max-w-xs"
          type="search"
          placeholder="Nom ou domaine…"
          value={search}
          onChange={e => { setSearch(e.target.value); setPage(1) }}
        />
        <select className="select sm:w-48" value={status} onChange={e => { setStatus(e.target.value); setPage(1) }}>
          <option value="">Tous les statuts</option>
          <option value="discovered">Découverts</option>
          <option value="qualified">Qualifiés</option>
          <option value="contacted">Contactés</option>
          <option value="replied">Répondus</option>
          <option value="meeting">RDV</option>
          <option value="signed">Signés</option>
        </select>
      </div>

      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : loading ? (
        <Notice>Chargement…</Notice>
      ) : brands.length === 0 ? (
        <Notice>Aucune marque{search || status ? ' pour ces filtres' : ' pour l’instant'}</Notice>
      ) : (
        <>
          {/* Mobile : cartes */}
          <ul className="md:hidden space-y-3">
            {brands.map(b => (
              <li key={b.id} className="card p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="font-bold text-white truncate">{b.nom}</p>
                    {b.domaine && <p className="font-mono text-xs text-tx3 truncate">{b.domaine}</p>}
                  </div>
                  <StatusBadge status={b.status} />
                </div>
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-tx2 truncate">{b.secteur || 'Secteur inconnu'}</span>
                  <ScoreDots score={b.score} />
                </div>
                {(decideur(b) || b.email_decideur || b.email_contact) && (
                  <div className="text-sm border-t border-white/5 pt-3">
                    {decideur(b) && <p className="text-tx">{decideur(b)}</p>}
                    {(b.email_decideur || b.email_contact) && (
                      <a href={`mailto:${b.email_decideur || b.email_contact}`} className="font-mono text-xs text-blue-t break-all">
                        {b.email_decideur || b.email_contact}
                      </a>
                    )}
                  </div>
                )}
                <Signals b={b} />
              </li>
            ))}
          </ul>

          {/* Desktop : tableau */}
          <div className="hidden md:block card overflow-x-auto">
            <table className="w-full min-w-[860px]">
              <thead>
                <tr className="bg-s2">
                  <th className="table-th">Marque</th>
                  <th className="table-th">Secteur</th>
                  <th className="table-th">Score</th>
                  <th className="table-th">Statut</th>
                  <th className="table-th">Décideur</th>
                  <th className="table-th">Signaux</th>
                </tr>
              </thead>
              <tbody>
                {brands.map(b => (
                  <tr key={b.id} className="hover:bg-white/[0.03] transition-colors">
                    <td className="table-td">
                      <p className="font-semibold text-white">{b.nom}</p>
                      {b.domaine && (
                        <a href={`https://${b.domaine}`} target="_blank" rel="noreferrer" className="font-mono text-xs text-tx3 hover:text-blue-t">
                          {b.domaine}
                        </a>
                      )}
                    </td>
                    <td className="table-td">{b.secteur || <span className="text-tx3">—</span>}</td>
                    <td className="table-td"><ScoreDots score={b.score} /></td>
                    <td className="table-td"><StatusBadge status={b.status} /></td>
                    <td className="table-td">
                      {decideur(b) ? <p className="text-tx">{decideur(b)}</p> : null}
                      {(b.email_decideur || b.email_contact)
                        ? <p className="font-mono text-xs text-tx3">{b.email_decideur || b.email_contact}</p>
                        : !decideur(b) && <span className="text-tx3">—</span>}
                    </td>
                    <td className="table-td"><Signals b={b} /></td>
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
