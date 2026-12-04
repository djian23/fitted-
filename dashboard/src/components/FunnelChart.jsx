import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, LabelList } from 'recharts'

const STATUS_META = {
  discovered: { label: 'Découverts',  fill: 'rgba(46,68,255,0.15)' },
  qualified:  { label: 'Qualifiés',   fill: 'rgba(46,68,255,0.35)' },
  contacted:  { label: 'Contactés',   fill: 'rgba(46,68,255,0.60)' },
  replied:    { label: 'Répondus',    fill: '#2E44FF' },
  meeting:    { label: 'RDV',         fill: '#8D99FF' },
  signed:     { label: 'Signés',      fill: '#10B981' },
  registered: { label: 'Inscrits',    fill: '#10B981' },
}

function CustomTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const { label, count } = payload[0].payload
  return (
    <div className="bg-s2 border border-white/10 rounded-xl px-3 py-2 text-sm shadow-xl">
      <p className="font-semibold text-white">{label}</p>
      <p className="text-tx3 font-mono">{count} prospects</p>
    </div>
  )
}

export default function FunnelChart({ data = [], title }) {
  const enriched = data.map(d => ({
    ...d,
    label: STATUS_META[d.stage]?.label || d.stage,
    fill:  STATUS_META[d.stage]?.fill || 'rgba(46,68,255,0.3)',
  }))

  return (
    <div className="card p-4 sm:p-5">
      <h3 className="text-sm font-bold text-white mb-4 sm:mb-5">{title}</h3>
      {data.length === 0 ? (
        <div className="h-36 flex items-center justify-center text-sm text-tx3">Aucune donnée</div>
      ) : (
        <ResponsiveContainer width="100%" height={160}>
          <BarChart data={enriched} layout="vertical" margin={{ left: 0, right: 36, top: 0, bottom: 0 }}>
            <XAxis type="number" hide />
            <YAxis
              type="category" dataKey="label" width={82}
              tick={{ fontSize: 12, fill: '#A3A7B4', fontFamily: 'Plus Jakarta Sans' }}
              axisLine={false} tickLine={false}
            />
            <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(255,255,255,0.03)' }} />
            <Bar dataKey="count" radius={[0, 6, 6, 0]} maxBarSize={22} minPointSize={3}>
              {enriched.map((e, i) => <Cell key={i} fill={e.fill} />)}
              <LabelList dataKey="count" position="right" style={{ fill: '#A3A7B4', fontSize: 12, fontFamily: 'JetBrains Mono' }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
