import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ChartLegend, ChartTooltip, HiddenTable, cursorProps, gridProps, xAxisProps, yAxisProps } from './ChartKit'

const GAP = 2 // espace entre deux outils empilés

// Un segment de la pile : séparé du suivant par un espace, arrondi seulement en haut de la pile.
const segment = (key, keys) => function Segment({ x, y, width, height, fill, payload }) {
  if (!(height > 0)) return null
  const isTop = keys.slice(keys.indexOf(key) + 1).every(k => !payload[k])
  const trim = isTop ? 0 : Math.min(GAP, height - 1)
  const top = y + trim, bottom = y + height
  const r = isTop ? Math.min(3, (bottom - top) / 2, width / 2) : 0
  return (
    <path fill={fill} d={`M${x},${bottom} L${x},${top + r} Q${x},${top} ${x + r},${top} L${x + width - r},${top} Q${x + width},${top} ${x + width},${top + r} L${x + width},${bottom} Z`} />
  )
}

/** Prospects trouvés, empilés par outil. data = [{ date, total, [outil]: n }], tools = [{ key, label, color }] */
export default function SourcesChart({ data, tools, unit = 'jour' }) {
  const keys = tools.map(t => t.key)
  const sum = (k) => data.reduce((n, d) => n + (d[k] || 0), 0)
  return (
    <div>
      <ChartLegend items={tools.map(t => ({ ...t, value: sum(t.key) }))} className="mb-3" />
      <div className="h-56 sm:h-64" role="img" aria-label={`Prospects trouvés par ${unit} et par outil`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 6, right: 4, bottom: 0, left: -6 }} barCategoryGap="18%">
            <CartesianGrid {...gridProps} />
            <XAxis {...xAxisProps} />
            <YAxis {...yAxisProps} />
            <Tooltip content={<ChartTooltip hideZero totalLabel="Tous les outils" />} cursor={cursorProps} />
            {tools.map(t => (
              <Bar key={t.key} dataKey={t.key} name={t.label} stackId="outils" fill={t.color} maxBarSize={24}
                   shape={segment(t.key, keys)} isAnimationActive={false} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <HiddenTable caption={`Prospects trouvés par ${unit} et par outil`} columns={[...tools, { key: 'total', label: 'Total' }]} rows={data} />
    </div>
  )
}
