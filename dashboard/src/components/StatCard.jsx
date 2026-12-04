export default function StatCard({ label, value, sub, trend, accent = false }) {
  return (
    <div className="bg-s1 border border-white/8 rounded-r p-4 sm:p-5 flex flex-col gap-1.5 sm:gap-2 min-w-0">
      <p className="label text-[10px] sm:text-xs leading-snug">{label}</p>
      <div className="flex items-end gap-2 mt-1">
        <span className={`text-2xl sm:text-3xl font-extrabold tracking-tight tabular-nums ${accent ? 'text-blue-t' : 'text-white'}`}>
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
