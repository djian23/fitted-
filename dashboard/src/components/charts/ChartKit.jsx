// Pièces communes des graphiques : couleurs de la charte, axes discrets, infobulle sombre, légende.

export const C = {
  blue: '#2E44FF', blueL: '#8D99FF', green: '#10B981', red: '#EF4444', amber: '#F59E0B',
  gray: '#A3A7B4', violet: '#A78BFA', pink: '#F472B6', cyan: '#38BDF8', teal: '#2DD4BF', other: '#6B7080',
  grid: 'rgba(255,255,255,0.06)', axis: 'rgba(255,255,255,0.12)', tick: '#8A8FA1',
}

// Une couleur par outil de recherche, toujours la même (elle suit l'outil, pas son rang).
export const TOOL_COLORS = {
  instagram_createurs: C.blue,
  tiktok_createurs: C.pink,
  instagram: C.blueL,
  linkedin: C.cyan,
  google_maps: C.green,
  meta_ads: C.violet,
  registre: C.amber,
  formulaire: C.teal,
  manuel: C.gray,
}
export const TOOL_ORDER = Object.keys(TOOL_COLORS)
export const toolColor = (tool) => TOOL_COLORS[tool] || C.other

const tick = { fontSize: 11, fill: C.tick, fontFamily: '"JetBrains Mono", monospace' }
export const xAxisProps = {
  dataKey: 'date', tick, tickLine: false, axisLine: { stroke: C.axis }, tickMargin: 8,
  interval: 'preserveStartEnd', minTickGap: 18,
}
export const yAxisProps = { tick, tickLine: false, axisLine: false, allowDecimals: false, width: 30 }
export const gridProps = { vertical: false, stroke: C.grid }
export const cursorProps = { fill: 'rgba(255,255,255,0.04)' }

/** Infobulle sombre : le chiffre d'abord, le nom de la série ensuite. */
export function ChartTooltip({ active, payload, label, hideZero = false, totalLabel, format }) {
  if (!active || !payload?.length) return null
  const row = payload[0].payload || {}
  const rows = hideZero ? payload.filter(p => p.value) : payload
  return (
    <div className="bg-s3 border border-white/10 rounded-xl px-3 py-2.5 shadow-2xl min-w-[150px]">
      <p className="font-mono text-[11px] text-tx3 mb-1.5">{row.span || label}</p>
      {totalLabel && (
        <p className="flex items-baseline justify-between gap-4 text-xs text-tx2 pb-1.5 mb-1.5 border-b border-white/8">
          <span>{totalLabel}</span>
          <b className="font-mono text-sm text-white tabular-nums">{row.total ?? 0}</b>
        </p>
      )}
      <ul className="space-y-1">
        {rows.map(p => (
          <li key={p.dataKey} className="flex items-center gap-2 text-xs text-tx2">
            <span className="w-2 h-2 rounded-[2px] shrink-0" style={{ background: p.color }} />
            <span className="flex-1">{p.name}</span>
            <b className="font-mono text-sm text-white tabular-nums pl-3">{format ? format(p.value) : p.value}</b>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Légende chiffrée. items = [{ key, label, color, value }] */
export function ChartLegend({ items, className = '' }) {
  return (
    <ul className={`flex flex-wrap gap-x-4 gap-y-1.5 ${className}`}>
      {items.map(i => (
        <li key={i.key} className="inline-flex items-center gap-2 text-xs text-tx2">
          <span className="w-2.5 h-2.5 rounded-[3px] shrink-0" style={{ background: i.color }} />
          {i.label}
          {i.value != null && <b className="font-mono font-medium text-tx tabular-nums">{i.value}</b>}
        </li>
      ))}
    </ul>
  )
}

/** Les mêmes chiffres en tableau, pour les lecteurs d'écran. */
export function HiddenTable({ caption, columns, rows }) {
  return (
    <div className="sr-only">
    <table>
      <caption>{caption}</caption>
      <thead><tr><th>Date</th>{columns.map(c => <th key={c.key}>{c.label}</th>)}</tr></thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.date}><td>{r.span || r.date}</td>{columns.map(c => <td key={c.key}>{r[c.key] || 0}</td>)}</tr>
        ))}
      </tbody>
    </table>
    </div>
  )
}
