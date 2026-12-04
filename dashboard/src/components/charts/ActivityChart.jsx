import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { C, ChartLegend, ChartTooltip, HiddenTable, cursorProps, gridProps, xAxisProps, yAxisProps } from './ChartKit'

const SERIES = [
  { key: 'sent',    label: 'Emails envoyés',  color: C.blue },
  { key: 'replies', label: 'Réponses reçues', color: C.blueL },
]

/** Envoyés et réponses par jour (ou par heure, par mois). data = [{ date, sent, replies }] */
export default function ActivityChart({ data, unit = 'jour' }) {
  const sum = (k) => data.reduce((n, d) => n + (d[k] || 0), 0)
  return (
    <div>
      <ChartLegend items={SERIES.map(s => ({ ...s, value: sum(s.key) }))} className="mb-3" />
      <div className="h-52 sm:h-60" role="img" aria-label={`Emails envoyés et réponses reçues par ${unit}`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: -6 }} barGap={2} barCategoryGap="22%">
            <CartesianGrid {...gridProps} />
            <XAxis {...xAxisProps} />
            <YAxis {...yAxisProps} />
            <Tooltip content={<ChartTooltip />} cursor={cursorProps} />
            {SERIES.map(s => (
              <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[3, 3, 0, 0]} maxBarSize={14} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <HiddenTable caption={`Emails envoyés et réponses reçues par ${unit}`} columns={SERIES} rows={data} />
    </div>
  )
}
