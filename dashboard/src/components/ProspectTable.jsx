const STATUS_COLORS = {
  discovered: 'bg-gray-100 text-gray-600',
  qualified:  'bg-blue-100 text-blue-700',
  contacted:  'bg-yellow-100 text-yellow-700',
  replied:    'bg-green-100 text-green-700',
  meeting:    'bg-purple-100 text-purple-700',
  signed:     'bg-fitted-100 text-fitted-700',
  registered: 'bg-green-100 text-green-700',
}

export default function ProspectTable({ rows = [], columns = [], onStatusChange }) {
  if (!rows.length) {
    return <p className="text-sm text-gray-400 py-8 text-center">Aucun résultat</p>
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-gray-200">
            {columns.map(col => (
              <th key={col.key} className="text-left py-3 px-3 text-xs font-semibold text-gray-500 uppercase tracking-wide">
                {col.label}
              </th>
            ))}
            {onStatusChange && <th className="py-3 px-3" />}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {rows.map(row => (
            <tr key={row.id} className="hover:bg-gray-50">
              {columns.map(col => (
                <td key={col.key} className="py-3 px-3 text-gray-700">
                  {col.key === 'status' ? (
                    <span className={`inline-block px-2 py-0.5 rounded-full text-xs font-medium ${STATUS_COLORS[row[col.key]] || 'bg-gray-100'}`}>
                      {row[col.key]}
                    </span>
                  ) : col.key === 'score' ? (
                    <span className="font-semibold text-fitted-600">{row[col.key]}/5</span>
                  ) : col.render ? col.render(row) : (
                    <span className="truncate block max-w-xs">{row[col.key] ?? '—'}</span>
                  )}
                </td>
              ))}
              {onStatusChange && (
                <td className="py-3 px-3">
                  <select
                    className="text-xs border border-gray-200 rounded px-2 py-1"
                    value={row.status}
                    onChange={e => onStatusChange(row.id, e.target.value)}
                  >
                    {['discovered','qualified','contacted','replied','meeting','signed'].map(s => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
