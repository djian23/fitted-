import { useEffect, useState } from 'react'
import { api } from '../api'
import ProspectTable from '../components/ProspectTable'

const COLUMNS = [
  { key: 'instagram_handle', label: 'Handle', render: r => (
    <a href={`https://instagram.com/${r.instagram_handle}`} target="_blank" rel="noreferrer"
       className="text-fitted-600 hover:underline">@{r.instagram_handle}</a>
  )},
  { key: 'niche',            label: 'Niche' },
  { key: 'followers',        label: 'Abonnés', render: r => r.followers?.toLocaleString('fr') },
  { key: 'engagement_rate',  label: 'Engagement', render: r => r.engagement_rate ? `${r.engagement_rate}%` : '—' },
  { key: 'partenariats_count', label: 'Collabs' },
  { key: 'score',            label: 'Score' },
  { key: 'status',           label: 'Statut' },
]

const CREATOR_STATUSES = ['discovered','qualified','contacted','replied','registered']

export default function Creators() {
  const [creators, setCreators] = useState([])
  const [filters, setFilters] = useState({
    status: '', niche: '', followers_min: 10000, followers_max: 100000, score_min: 0, limit: 50,
  })
  const [loading, setLoading] = useState(true)

  const load = (f = filters) => {
    setLoading(true)
    const params = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== ''))
    api.creators(params).then(r => setCreators(r.data || [])).finally(() => setLoading(false))
  }

  useEffect(() => { load() }, [])

  const handleStatusChange = async (id, status) => {
    await api.updateCreator(id, { status })
    setCreators(prev => prev.map(c => c.id === id ? { ...c, status } : c))
  }

  return (
    <div className="max-w-6xl mx-auto space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900">Créateurs</h1>
        <span className="text-sm text-gray-500">{creators.length} résultats</span>
      </div>

      <div className="bg-white rounded-xl border border-gray-200 p-4 flex gap-4 flex-wrap">
        <select
          className="text-sm border border-gray-200 rounded-lg px-3 py-2"
          value={filters.status}
          onChange={e => { const f = {...filters, status: e.target.value}; setFilters(f); load(f) }}
        >
          <option value="">Tous les statuts</option>
          {CREATOR_STATUSES.map(s => <option key={s} value={s}>{s}</option>)}
        </select>
        <select
          className="text-sm border border-gray-200 rounded-lg px-3 py-2"
          value={filters.score_min}
          onChange={e => { const f = {...filters, score_min: e.target.value}; setFilters(f); load(f) }}
        >
          <option value={0}>Score min : tous</option>
          {[1,2,3,4,5].map(s => <option key={s} value={s}>Score ≥ {s}</option>)}
        </select>
        <select
          className="text-sm border border-gray-200 rounded-lg px-3 py-2"
          value={`${filters.followers_min}-${filters.followers_max}`}
          onChange={e => {
            const [min, max] = e.target.value.split('-').map(Number)
            const f = {...filters, followers_min: min, followers_max: max}
            setFilters(f); load(f)
          }}
        >
          <option value="10000-100000">10k – 100k</option>
          <option value="10000-30000">10k – 30k</option>
          <option value="30000-60000">30k – 60k</option>
          <option value="60000-100000">60k – 100k</option>
        </select>
      </div>

      <div className="bg-white rounded-xl border border-gray-200">
        {loading
          ? <p className="text-center text-gray-400 py-12">Chargement...</p>
          : <ProspectTable rows={creators} columns={COLUMNS} onStatusChange={handleStatusChange} />
        }
      </div>
    </div>
  )
}
