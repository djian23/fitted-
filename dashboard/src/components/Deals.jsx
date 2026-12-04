import { Kpi, fmtInt } from './ui'

const eur = (n) => `${fmtInt(Math.round(n || 0))} €`

/** Affaires avec les marques : en jeu et prévision (aujourd'hui), signé et commission (sur la période si donnée). */
export default function DealsKpis({ deals, period }) {
  if (!deals) return null
  const empty = !deals.open_count && !deals.signed_amount
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Kpi label="En négociation" value={eur(deals.open_amount)}
             sub={deals.open_count ? `${fmtInt(deals.open_count)} affaire${deals.open_count > 1 ? 's' : ''} ouverte${deals.open_count > 1 ? 's' : ''}${period ? ' aujourd’hui' : ''}` : 'Aucun montant saisi'} />
        <Kpi label="Prévision pondérée" value={eur(deals.weighted)} tone={deals.weighted ? 'blue' : undefined}
             sub="Montant × probabilité de signer" />
        <Kpi label="Signé" value={eur(deals.signed_amount)} tone={deals.signed_amount ? 'green' : undefined}
             sub={period ? `${fmtInt(deals.signed_count || 0)} marque${deals.signed_count > 1 ? 's' : ''} · ${period.toLowerCase()}` : 'Marques clientes'} />
        <Kpi label="Commission Fitted" value={eur(deals.commission)}
             sub={period ? `Sur les signatures · ${period.toLowerCase()}` : deals.commission_weighted ? `+ ${eur(deals.commission_weighted)} attendus` : 'Sur les affaires signées'} />
      </div>
      {empty && (
        <p className="text-xs text-tx3">
          Saisis le montant estimé dans la fiche d’une marque (« Modifier », partie Affaire) pour suivre ton chiffre d’affaires.
          Sans probabilité saisie : 5 % contacté, 20 % répondu, 50 % en RDV.
        </p>
      )}
    </div>
  )
}
