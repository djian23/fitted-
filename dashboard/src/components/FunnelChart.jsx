import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from 'recharts'

const STAGE_LABELS = {
  discovered: 'Découvert',
  qualified:  'Qualifié',
  contacted:  'Contacté',
  replied:    'A répondu',
  meeting:    'RDV',
  signed:     'Signé',
  registered: 'Inscrit',
}

const BAR_COLOR = '#a855f7'

export default function FunnelChart({ data = [], title }) {
  const formatted = data.map(d => ({
    name: STAGE_LABELS[d.stage] || d.stage,
    count: d.count,
  }))

  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <h3 className="text-sm font-semibold text-gray-700 mb-4">{title}</h3>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={formatted} layout="vertical" margin={{ left: 10, right: 20 }}>
          <XAxis type="number" tick={{ fontSize: 11 }} />
          <YAxis type="category" dataKey="name" tick={{ fontSize: 11 }} width={80} />
          <Tooltip
            formatter={(v) => [v, 'prospects']}
            contentStyle={{ fontSize: 12, borderRadius: 8 }}
          />
          <Bar dataKey="count" radius={[0, 4, 4, 0]}>
            {formatted.map((_, i) => (
              <Cell key={i} fill={BAR_COLOR} opacity={1 - i * 0.12} />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
