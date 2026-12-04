import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Page, PageHeader, Notice } from '../components/ui'
import { api } from '../api'
import StatCard from '../components/StatCard'
import FunnelChart from '../components/FunnelChart'
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'

function ActivityChart({ data = [] }) {
  if (!data.length) return null
  return (
    <ResponsiveContainer width="100%" height={140}>
      <AreaChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
        <defs>
          <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%"  stopColor="#2E44FF" stopOpacity={0.3}/>
            <stop offset="95%" stopColor="#2E44FF" stopOpacity={0}/>
          </linearGradient>
        </defs>
        <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#8A8FA1' }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
        <YAxis hide />
        <Tooltip
          contentStyle={{ background: '#16161C', border: '1px solid rgba(255,255,255,.08)', borderRadius: 10, fontSize: 12 }}
          labelStyle={{ color: '#A3A7B4' }}
          itemStyle={{ color: '#fff' }}
        />
        <Area type="monotone" dataKey="sent" stroke="#2E44FF" strokeWidth={2} fill="url(#g1)" dot={false} />
      </AreaChart>
    </ResponsiveContainer>
  )
}

export default function Dashboard() {
  const [stats,  setStats]  = useState(null)
  const [bp,     setBp]     = useState([])
  const [cp,     setCp]     = useState([])
  const [loading, setLoading] = useState(true)
  const [error,  setError]  = useState('')

  useEffect(() => {
    Promise.all([api.stats(), api.pipelineBrands(), api.pipelineCreators()])
      .then(([s, b, c]) => { setStats(s); setBp(b); setCp(c) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  const repliedTotal = (stats?.brands?.replied || 0) + (stats?.creators?.replied || 0)

  return (
    <Page width="max-w-6xl">
      <PageHeader eyebrow="Tableau de bord" title="Vue d'ensemble" />

      {error ? (
        <Notice tone="error">{error}</Notice>
      ) : loading ? (
        <Skeleton />
      ) : (
        <>
          {/* KPIs */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
            <StatCard
              label="Marques découvertes"
              value={stats?.brands?.total?.toLocaleString('fr')}
              sub={`${stats?.brands?.contacted || 0} contactées`}
            />
            <StatCard
              label="Créateurs découverts"
              value={stats?.creators?.total?.toLocaleString('fr')}
              sub={`${stats?.creators?.contacted || 0} contactés`}
            />
            <StatCard
              label="Envois aujourd'hui"
              value={stats?.sent_today}
              accent
            />
            <StatCard
              label="Taux de réponse"
              value={`${stats?.reply_rate ?? 0}%`}
              sub={`${repliedTotal} réponse${repliedTotal > 1 ? 's' : ''}`}
              accent
            />
          </div>

          {/* Funnels */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
            <FunnelChart data={bp} title="Funnel Marques" />
            <FunnelChart data={cp} title="Funnel Créateurs" />
          </div>

          {/* Activité */}
          <div className="card p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 mb-4 sm:mb-5">
              <h3 className="text-sm font-bold text-white">Activité — 7 derniers jours</h3>
              <span className="label text-[10px] sm:text-xs">emails + DMs envoyés</span>
            </div>
            <ActivityChart data={stats?.activity || []} />
          </div>

          {/* Quick links */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
            {[
              { title: 'Marques qualifiées', value: stats?.brands?.qualified, link: '/brands?status=qualified', color: 'text-blue-l' },
              { title: 'Créateurs qualifiés', value: stats?.creators?.qualified, link: '/creators?status=qualified', color: 'text-blue-l' },
              { title: 'En attente de réponse', value: stats?.brands?.contacted, link: '/inbox', color: 'text-amber' },
            ].map(item => (
              <Link key={item.title} to={item.link} className="card p-4 sm:p-5 hover:bg-s2 transition-colors group flex sm:block items-center justify-between gap-3">
                <div>
                  <p className="label mb-1 sm:mb-2">{item.title}</p>
                  <p className={`text-2xl font-extrabold tabular-nums ${item.color}`}>{item.value ?? '—'}</p>
                </div>
                <p className="text-xs text-tx3 sm:mt-2 group-hover:text-tx2 transition-colors">Voir →</p>
              </Link>
            ))}
          </div>
        </>
      )}
    </Page>
  )
}

function Skeleton() {
  return (
    <div className="space-y-4 animate-pulse">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        {[0,1,2,3].map(i => <div key={i} className="h-28 bg-s1 rounded-r"/>)}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
        {[0,1].map(i => <div key={i} className="h-52 bg-s1 rounded-r"/>)}
      </div>
    </div>
  )
}
