export default function StatCard({ label, value, sub, trend, accent = false }) {
  return (
    <div className="bg-s1 border border-white/8 rounded-r p-5 flex flex-col gap-2">
      <p className="label">{label}</p>
      <div className="flex items-end gap-2 mt-1">
        <span className={`text-3xl font-extrabold tracking-tight ${accent ? 'text-blue-t' : 'text-white'}`}>
          {value ?? '—'}
        </span>
        {trend != null && (
          <span className={`text-xs font-bold mb-1 font-mono ${trend >= 0 ? 'text-green' : 'text-red'}`}>
            {trend >= 0 ? '↑' : '↓'} {Math.abs(trend)}%
          </span>
        )}
      </div>
      {sub && <p className="text-xs text-tx3">{sub}</p>}
    </div>
  )
}
