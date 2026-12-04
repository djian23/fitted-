import { fmtInt, fmtPct } from './ui'

const rate = (n, base) => (base ? Math.round((n / base) * 1000) / 10 : null)

/**
 * Entonnoir : une barre par étape, avec le taux de passage depuis l'étape précédente.
 * steps = [{ key, label, count }] dans l'ordre du parcours.
 */
export default function FunnelChart({ steps = [] }) {
  const max = Math.max(...steps.map(s => s.count), 1)
  return (
    <div>
      <div className="grid grid-cols-[84px_1fr_40px_56px] sm:grid-cols-[96px_1fr_48px_64px] items-center gap-x-3 gap-y-2.5">
        <span className="label !text-[10px] col-span-2">Étape</span>
        <span className="label !text-[10px] text-right">Nb</span>
        <span className="label !text-[10px] text-right">Passage</span>
        {steps.map((s, i) => {
          const pass = i ? rate(s.count, steps[i - 1].count) : null
          return (
            <div key={s.key} className="contents">
              <span className="text-[13px] text-tx2 leading-tight">{s.label}</span>
              <span className="h-3 min-w-0" title={`${s.label} : ${fmtInt(s.count)}`}>
                <span className="block h-full bg-blue rounded-r-[4px]"
                      style={{ width: s.count ? `max(3px, ${(s.count / max) * 100}%)` : 0 }} />
              </span>
              <b className="font-mono text-sm font-bold text-white tabular-nums text-right">{fmtInt(s.count)}</b>
              <span className="font-mono text-xs text-tx3 tabular-nums text-right">{pass == null ? '—' : fmtPct(pass)}</span>
            </div>
          )
        })}
      </div>
      <p className="text-xs text-tx3 mt-3.5">Passage : part de l’étape précédente qui est arrivée à cette étape.</p>
    </div>
  )
}
