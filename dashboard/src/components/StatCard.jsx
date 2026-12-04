export default function StatCard({ label, value, sub, color = 'purple' }) {
  const colors = {
    purple: 'bg-fitted-50 text-fitted-700',
    green:  'bg-green-50  text-green-700',
    blue:   'bg-blue-50   text-blue-700',
    orange: 'bg-orange-50 text-orange-700',
  }
  return (
    <div className="bg-white rounded-xl border border-gray-200 p-5">
      <p className="text-sm text-gray-500 mb-1">{label}</p>
      <p className={`text-3xl font-bold ${colors[color] || colors.purple}`}>{value ?? '—'}</p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  )
}
