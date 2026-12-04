import { useEffect, useState } from 'react'
import { api } from '../api'
import ProspectTable from '../components/ProspectTable'

const COLUMNS = [
  { key: 'nom',              label: 'Marque' },
  { key: 'secteur',          label: 'Secteur' },
  { key: 'ville',            label: 'Ville' },
  { key: 'email_decideur',   label: 'Email décideur' },
  { key: 'score',            label: 'Score' },
  { key: 'status',           label: 'Statut' },
]

export default function Brands() {
  const [brands, setBrands] = useState([])
  const [filters, setFilters] = useState({ status: '', score_min: 0, limit: 50 })
  const [loading, setLoading] = useState(true)

  const load = (f = filters) => {
    setLoading(true)
    const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== '' && v !== 0))
    api.brands(params).then(r => setBrands(r.data || [])).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const handleStatusChange = async (id, status) => {
    await api.updateBrand(id, { status })
    setBrands(prev => prev.map(b => b.id === id ? { ...b, status } : b))
  }

  return (
    <div className="max-w-6xl mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Marques</h1>
        <span className="text-sm text-gray-500">{brands.length} résultats</span>
      </div>

      {/* Filtres */}
      <div className="bg-white rounded-xl border border-gray-200 p-4 flex gap-4 flex-wrap">
        <select
          className="text-sm border border-gray-200 rounded-lg px-3 py-2"
          value={filters.status}
          onChange={e => { const f = { ...filters, status: e.target.value }; setFilters(f); load(f) }}
        >
          <option value="">Tous les statuts</option>
          {['discovered','qualified','contacted','replied','meeting','signed'].map(s => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>
        <select
          className="text-sm border border-gray-200 rounded-lg px-3 py-2"
          value={filters.score_min}
          onChange={e => { const f = { ...filters, score_min: e.target.value }; setFilters(f); load(f) }}
        >
          <option value={0}>Score min : tous</option>
          {[1,2,3,4,5].map(s => <option key={s} value={s}>Score ≥ {s}</option>)}
        </select>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        {loading
          ? <p className="text-center text-gray-400 py-12">Chargement...</p>
          : <ProspectTable rows={brands} columns={COLUMNS} onStatusChange={handleStatusChange} />
        }
      </div>
    </div>
  )
}
