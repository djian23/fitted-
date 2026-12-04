import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { notifyChanged } from '../../api'
import { formsApi } from '../../lib/forms-api'
import { useProspect } from '../prospect-context'
import { ScoreDots, timeAgo, useOnChanged } from '../ui'

/** Vue d'ensemble : leads chauds arrivés par un formulaire et pas encore vus (rien si aucun). */
export default function FormAlerts() {
  const { open } = useProspect()
  const [data, setData] = useState(null)
  const load = useCallback(() => { formsApi.alerts().then(setData).catch(() => setData(null)) }, [])
  useEffect(load, [load])
  useOnChanged(load)

  if (!data?.count) return null
  const rows = data.data.slice(0, 3)

  function select(s) {
    formsApi.seen(s.id).then(notifyChanged).catch(() => {})
    if (s.prospect_id) open(s.kind, s.prospect_id)
  }

  return (
    <section aria-label="Leads chauds" className="card p-4 sm:p-5 border-blue/40 bg-blue/[0.06] space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-bold text-white">
          {data.count === 1 ? '1 lead chaud à rappeler sous 24 h' : `${data.count} leads chauds à rappeler sous 24 h`}
        </h2>
        <Link to="/forms" className="text-xs font-semibold text-blue-t hover:text-white">Voir les réponses</Link>
      </div>
      <ul className="space-y-1">
        {rows.map(s => (
          <li key={s.id}>
            <button type="button" onClick={() => select(s)} className="w-full text-left flex items-center gap-3 rounded-xl px-2 -mx-2 py-2 hover:bg-white/5 min-w-0">
              <span className="flex-1 min-w-0">
                <span className="block text-sm font-bold text-white truncate">{s.name}</span>
                <span className="block text-xs text-tx3 truncate">{s.form_titre} · {timeAgo(s.created_at)}{s.summary?.length ? ` · ${s.summary.join(' · ')}` : ''}</span>
              </span>
              {s.score != null && <ScoreDots score={s.score} />}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
