import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Alert, Kpi, Seg, Spinner, fmtInt, useOnChanged } from '../ui'
import { C, ChartLegend, ChartTooltip, HiddenTable, cursorProps, gridProps, xAxisProps, yAxisProps } from '../charts/ChartKit'
import { useProspect } from '../prospect-context'
import { contractsApi, openDocument } from '../../lib/contracts-api'
import { KIND } from './shared'

const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.']
const eur = (n) => (n == null ? '—' : `${fmtInt(Math.round(n))} €`)
const day = (iso) => new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })

/** Contrats déjà signés : chiffre d'affaires, commission Fitted, rythme par mois et liste détaillée. */
export default function Realised({ onOpen }) {
  const [year, setYear] = useState(String(new Date().getFullYear()))
  const [state, setState] = useState({ data: null, error: '', loading: true })
  const { open } = useProspect()

  const load = () => {
    setState(s => ({ ...s, loading: true, error: '' }))
    contractsApi.realised(year === 'all' ? undefined : year)
      .then(data => setState({ data, error: '', loading: false }))
      .catch(e => setState(s => ({ ...s, error: e.message, loading: false })))
  }
  useEffect(load, [year]) // eslint-disable-line react-hooks/exhaustive-deps
  useOnChanged(load)

  const d = state.data
  const years = [...new Set([String(new Date().getFullYear()), ...(d?.years || []).map(String)])].sort().reverse()
  const t = d?.totals

  // Douze mois de l'année choisie (ou tous les mois signés si « Tout »).
  const months = !d ? [] : year === 'all'
    ? d.monthly.map(m => ({ date: `${MOIS[m.mois - 1]} ${String(m.annee).slice(2)}`, montant: m.montant, commission: m.commission, n: m.n }))
    : MOIS.map((label, i) => {
      const m = d.monthly.find(x => x.mois === i + 1) || { montant: 0, commission: 0, n: 0 }
      return { date: label, montant: m.montant, commission: m.commission, n: m.n }
    })
  const series = [{ key: 'montant', label: 'Montant signé', color: C.blue }, { key: 'commission', label: 'Commission Fitted', color: C.green }]

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Seg value={year} onChange={setYear} label="Année" options={[...years.map(y => [y, y]), ['all', 'Tout']]} />
        {state.loading && d && <Spinner />}
      </div>

      {state.error && <Alert tone="error">Impossible de charger les contrats réalisés : {state.error}</Alert>}
      {!d && !state.error && <div className="h-64 rounded-[14px] bg-white/[0.04] animate-pulse" />}

      {d && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            <Kpi label="Contrats signés" value={fmtInt(t.count)} tone="blue"
                 sub={`${fmtInt(t.brands)} marque${t.brands > 1 ? 's' : ''} · ${fmtInt(t.creators)} créateur${t.creators > 1 ? 's' : ''}`} />
            <Kpi label="Montant signé" value={eur(t.montant)} sub="Hors taxes, d'après les contrats" />
            <Kpi label="Commission Fitted" value={eur(t.commission)} tone="green"
                 sub={t.montant ? `${fmtInt(Math.round((t.commission / t.montant) * 100))} % du montant` : 'Aucun montant'} />
            <Kpi label="Délai de signature" value={t.avg_days == null ? '—' : `${String(t.avg_days).replace('.', ',')} j`}
                 sub="En moyenne, de l'envoi à la dernière signature" />
          </div>

          <section className="card p-4 sm:p-5 space-y-3">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="text-[13px] font-bold text-white">Signé par mois</h3>
              <span className="text-xs text-tx3">{year === 'all' ? 'Depuis le début' : year}</span>
            </div>
            <ChartLegend items={series.map(s => ({ ...s, value: eur(months.reduce((n, m) => n + m[s.key], 0)) }))} />
            <div className="h-56 sm:h-64" role="img" aria-label="Montant signé et commission Fitted par mois">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={months} margin={{ top: 6, right: 4, bottom: 0, left: 4 }} barGap={2} barCategoryGap="22%">
                  <CartesianGrid {...gridProps} />
                  <XAxis {...xAxisProps} />
                  <YAxis {...yAxisProps} width={44} tickFormatter={(v) => (v >= 1000 ? `${Math.round(v / 1000)} k` : v)} />
                  <Tooltip content={<ChartTooltip format={eur} />} cursor={cursorProps} />
                  {series.map(s => (
                    <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[3, 3, 0, 0]} maxBarSize={18} isAnimationActive={false} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
            <HiddenTable caption="Montant signé et commission par mois" columns={series} rows={months} />
          </section>

          {d.data.length === 0 ? (
            <div className="card p-6 text-sm text-tx2">Aucun contrat signé sur cette période. Les contrats apparaissent ici dès que toutes les parties ont signé.</div>
          ) : (
            <section className="card overflow-hidden">
              <div className="hidden md:grid grid-cols-[110px_minmax(0,1fr)_110px_110px_80px_120px] gap-x-3 px-5 py-3 border-b border-white/8">
                {['Signé le', 'Contrat', 'Montant', 'Commission', 'Délai', ''].map(h => <span key={h} className="label !text-[10px]">{h}</span>)}
              </div>
              <ul className="divide-y divide-white/5">
                {d.data.map(r => (
                  <li key={r.id} className="px-4 sm:px-5 py-3.5 md:grid md:grid-cols-[110px_minmax(0,1fr)_110px_110px_80px_120px] md:gap-x-3 md:items-center">
                    <span className="font-mono text-xs text-tx3">{day(r.signed_at)}</span>
                    <div className="min-w-0 mt-1 md:mt-0">
                      <button type="button" className="text-sm font-semibold text-white hover:text-blue-t text-left leading-snug" onClick={() => onOpen(r.id)}>
                        {r.brand_nom || r.creator_handle || r.titre}
                      </button>
                      <p className="text-xs text-tx3 leading-snug">
                        {KIND[r.kind] || r.kind}
                        {r.creator_handle && r.brand_nom && <> · <button type="button" className="hover:text-white" onClick={() => open('creator', r.creator_id)}>@{r.creator_handle.replace(/^@/, '')}</button></>}
                        {r.brand_id && <> · <button type="button" className="hover:text-white" onClick={() => open('brand', r.brand_id)}>fiche marque</button></>}
                      </p>
                    </div>
                    {/* Mobile : chiffres sur une ligne */}
                    <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2 md:contents">
                      <span className="text-sm text-white font-mono tabular-nums">{eur(r.montant)}</span>
                      <span className="text-sm text-green font-mono tabular-nums">{eur(r.commission)}{r.commission_pct ? <span className="text-tx3 text-xs"> · {fmtInt(r.commission_pct)} %</span> : null}</span>
                      <span className="text-xs text-tx3 font-mono">{r.jours_pour_signer == null ? '—' : `${String(r.jours_pour_signer).replace('.', ',')} j`}</span>
                    </div>
                    <div className="flex gap-2 mt-3 md:mt-0 md:justify-end">
                      <button type="button" className="btn-ghost btn-sm" onClick={() => openDocument(() => contractsApi.documentHtml(r.id))}>Document</button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <p className="text-xs text-tx3">
            Montant : celui inscrit dans le contrat (ou le budget de campagne), sinon le montant estimé de la fiche marque.
            Commission : le pourcentage du contrat, sinon celui de la fiche.
          </p>
        </>
      )}
    </div>
  )
}
