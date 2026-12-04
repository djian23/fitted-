import { useEffect, useState } from 'react'
import { api } from '../api'
import StatCard from '../components/StatCard'
import FunnelChart from '../components/FunnelChart'

export default function Dashboard() {
  const [stats, setStats]       = useState(null)
  const [brandPipe, setBrandPipe]     = useState([])
  const [creatorPipe, setCreatorPipe] = useState([])
  const [loading, setLoading]   = useState(true)

  useEffect(() => {
    Promise.all([
      api.stats(),
      api.pipelineBrands(),
      api.pipelineCreators(),
    ]).then(([s, bp, cp]) => {
      setStats(s)
      setBrandPipe(bp)
      setCreatorPipe(cp)
    }).finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="flex items-center justify-center h-64 text-gray-400">Chargement...</div>

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Vue d'ensemble</h1>
        <p className="text-sm text-gray-500 mt-1">Pipeline de prospection Fitted</p>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard
          label="Marques découvertes"
          value={stats?.brands?.total}
          sub={`${stats?.brands?.contacted} contactées`}
          color="purple"
        />
        <StatCard
          label="Créateurs découverts"
          value={stats?.creators?.total}
          sub={`${stats?.creators?.contacted} contactés`}
          color="blue"
        />
        <StatCard
          label="Envois aujourd'hui"
          value={stats?.sent_today}
          color="orange"
        />
        <StatCard
          label="Taux de réponse"
          value={`${stats?.reply_rate}%`}
          sub={`${(stats?.brands?.replied || 0) + (stats?.creators?.replied || 0)} réponses`}
          color="green"
        />
      </div>

      {/* Funnels */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <FunnelChart data={brandPipe}   title="Funnel Marques" />
        <FunnelChart data={creatorPipe} title="Funnel Créateurs" />
      </div>
    </div>
  )
}
