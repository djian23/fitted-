import { useEffect, useState } from 'react'
import { api } from '../api'
import DealsKpis from '../components/Deals'
import { Link } from 'react-router-dom'
import { ExportButton, Filters, KindSeg, ProspectRows, useProspectList } from '../components/ProspectList'
import { Alert, Kpi, Page, PageHeader, fmtInt } from '../components/ui'

export default function Clients() {
  const list = useProspectList('clients')
  const { kind, facets } = list
  const [error, setError] = useState('')
  const brand = kind === 'brand'
  const total = (k) => (facets[k] ? fmtInt(facets[k].total) : '…')
  const [deals, setDeals] = useState(null)
  useEffect(() => { api.stats(30).then(s => setDeals(s.deals)).catch(() => {}) }, [])

  return (
    <Page width="max-w-[1600px]">
      <PageHeader
        eyebrow="Portefeuille" title="Clients"
        right={<ExportButton list={list} onError={setError} className="btn-ghost w-full sm:w-auto" />}
      >
        <p className="mt-1 text-sm text-tx2">Les marques signées et les créateurs inscrits chez Fitted.</p>
      </PageHeader>

      <div className="grid grid-cols-2 gap-3 sm:max-w-xl">
        <Kpi label="Marques clientes" value={total('brand')} sub="statut « Signé »" />
        <Kpi label="Créateurs inscrits" value={total('creator')} sub="statut « Inscrit »" />
      </div>

      {brand && <DealsKpis deals={deals} />}

      <KindSeg list={list} />
      <Filters list={list} simple />

      {error && <Alert tone="error">{error}</Alert>}

      <ProspectRows
        list={list} client
        empty={
          <div className="card py-12 px-5 text-center space-y-4">
            <p className="text-base font-bold text-white">
              {brand ? 'Aucune marque cliente pour l’instant' : 'Aucun créateur inscrit pour l’instant'}
            </p>
            <p className="text-sm text-tx2 max-w-md mx-auto">
              {brand
                ? 'Une marque devient cliente quand tu passes son statut à « Signé » dans sa fiche. Elle quitte alors les prospects et arrive ici.'
                : 'Un créateur arrive ici quand tu passes son statut à « Inscrit » dans sa fiche. Il quitte alors les prospects.'}
            </p>
            <Link to={`/prospects${brand ? '' : '?type=creator'}`} className="btn-blue">
              {brand ? 'Voir les marques à prospecter' : 'Voir les créateurs à prospecter'}
            </Link>
          </div>
        }
      />

      {list.rows?.length > 0 && (
        <p className="text-xs text-tx3">
          {brand
            ? 'Une marque arrive ici quand son statut passe à « Signé ». Pour la remettre en prospection, change son statut dans sa fiche.'
            : 'Un créateur arrive ici quand son statut passe à « Inscrit ». Pour le remettre en prospection, change son statut dans sa fiche.'}
        </p>
      )}
    </Page>
  )
}
