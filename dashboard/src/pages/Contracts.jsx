import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Alert, Modal, Notice, Page, PageHeader, Seg, Spinner, timeAgo, useDebounced, useOnChanged } from '../components/ui'
import ContractView from '../components/contracts/ContractView'
import Templates from '../components/contracts/Templates'
import Realised from '../components/contracts/Realised'
import { ContractBadge, KIND, LegalNote, Progress } from '../components/contracts/shared'
import { contractsApi } from '../lib/contracts-api'
import { useProspect } from '../components/prospect-context'
import { creatorLabel } from '../lib/tiktok.js'

const FILTERS = [
  ['', 'Tous', null], ['sent', 'En attente', ['sent']], ['draft', 'Brouillons', ['draft']], ['signed', 'Signés', ['signed']],
  ['declined,cancelled,expired', 'Refusés ou annulés', ['declined', 'cancelled', 'expired']],
]

/** Contrats : génération depuis un modèle, envoi pour signature électronique, suivi et modèles. */
export default function Contracts() {
  const [params, setParams] = useSearchParams()
  const id = params.get('id')
  const tab = ['modeles', 'realises'].includes(params.get('tab')) ? params.get('tab') : 'contrats'
  const prefill = params.get('new') ? {
    brand_id: params.get('brand_id'), creator_id: params.get('creator_id'), match_id: params.get('match_id'),
  } : null

  const go = (next) => setParams(next, { replace: false })
  const closeNew = () => { const p = new URLSearchParams(params); ['new', 'brand_id', 'creator_id', 'match_id'].forEach(k => p.delete(k)); setParams(p, { replace: true }) }

  return (
    <Page width="max-w-6xl">
      {id ? (
        <ContractView id={id} onBack={() => go({})} />
      ) : (
        <>
          <PageHeader eyebrow="Échanges" title="Contrats"
            right={<button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={() => go({ new: '1' })}>Nouveau contrat</button>}>
            <p className="text-sm text-tx2 mt-1 max-w-2xl">Génère un contrat depuis un modèle, envoie-le pour signature en ligne et suis qui a signé.</p>
          </PageHeader>
          <Seg value={tab} onChange={(v) => go(v === 'contrats' ? {} : { tab: v })} label="Vue"
            options={[['contrats', 'En cours'], ['realises', 'Réalisés'], ['modeles', 'Modèles']]} />
          {tab === 'modeles' ? <Templates />
            : tab === 'realises' ? <Realised onOpen={(cid) => go({ id: cid })} />
            : <ContractList onOpen={(cid) => go({ id: cid })} />}
          <LegalNote />
        </>
      )}
      {prefill && <NewContract prefill={prefill} onClose={closeNew} onCreated={(cid) => go({ id: cid })} />}
    </Page>
  )
}

/* ───────── Liste ───────── */
function ContractList({ onOpen }) {
  const { open: openProspect } = useProspect()
  const [filter, setFilter] = useState('')
  const [q, setQ]           = useState('')
  const search = useDebounced(q)
  const [rows, setRows]     = useState(null)
  const [counts, setCounts] = useState({})
  const [error, setError]   = useState('')

  const load = useCallback(() => {
    contractsApi.list({ status: filter, q: search.trim() })
      .then(r => { setRows(r.data); setError('') })
      .catch(e => setError(e.message))
    contractsApi.summary().then(s => setCounts(s.by_status)).catch(() => {})
  }, [filter, search])
  useEffect(load, [load])
  useOnChanged(load)

  const total = Object.values(counts).reduce((a, b) => a + b, 0)
  const countOf = (statuses) => (statuses ? statuses.reduce((a, s) => a + (counts[s] || 0), 0) : total)

  return (
    <div className="space-y-4">
      <div className="flex flex-col lg:flex-row lg:items-center gap-3">
        <div className="flex flex-wrap gap-2" role="group" aria-label="Filtrer par statut">
          {FILTERS.map(([v, label, statuses]) => (
            <button key={v || 'all'} type="button" aria-pressed={filter === v} onClick={() => setFilter(v)}
              className={`min-h-[40px] inline-flex items-center gap-2 px-3.5 rounded-full border text-sm font-bold transition-colors ${
                filter === v ? 'bg-white border-white text-bg' : 'border-white/10 text-tx2 hover:text-white hover:border-white/30'}`}>
              {label}<span className={`font-mono text-xs tabular-nums ${filter === v ? 'text-bg/60' : 'text-tx3'}`}>{countOf(statuses)}</span>
            </button>
          ))}
        </div>
        <input className="input lg:max-w-xs lg:ml-auto" type="search" placeholder="Chercher une marque, un créateur…" value={q}
          onChange={e => setQ(e.target.value)} aria-label="Chercher un contrat" />
      </div>

      {error && <Alert tone="error">Impossible de charger les contrats : {error}</Alert>}
      {!rows && !error && <Notice><span className="inline-flex items-center gap-2"><Spinner /> Chargement des contrats…</span></Notice>}
      {rows && rows.length === 0 && (
        total === 0 && !search ? (
          <div className="card py-12 px-5 text-center space-y-2">
            <p className="text-base font-bold text-white">Aucun contrat pour l’instant</p>
            <p className="text-sm text-tx2 max-w-md mx-auto">Crée ton premier contrat depuis un modèle : les informations des fiches sont reprises automatiquement.</p>
          </div>
        ) : <Notice>Aucun contrat ne correspond à ce filtre.</Notice>
      )}
      {rows && rows.length > 0 && (
        <ul className="space-y-2.5">
          {rows.map(c => (
            <li key={c.id}
              className="card relative w-full p-4 sm:px-5 hover:border-white/25 transition-colors flex flex-col md:flex-row md:items-center gap-3 md:gap-5">
                <div className="min-w-0 flex-1 space-y-1">
                  {/* tout le bloc ouvre le contrat ; les noms, posés au-dessus, ouvrent la fiche */}
                  <button type="button" onClick={() => onOpen(c.id)}
                    className="block text-left font-bold text-white leading-snug break-words after:absolute after:inset-0 after:rounded-[inherit] focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:outline-blue">
                    {c.titre}
                  </button>
                  {(c.brand_nom || c.creator_handle) && (
                    <p className="relative z-10 flex flex-wrap gap-x-3 gap-y-1 text-sm w-fit max-w-full">
                      {c.brand_nom && <button type="button" className="link font-semibold text-left break-words" onClick={() => openProspect('brand', c.brand_id)}>{c.brand_nom}</button>}
                      {c.creator_handle && <button type="button" className="link font-semibold text-left break-words" onClick={() => openProspect('creator', c.creator_id)}>@{c.creator_handle}</button>}
                    </p>
                  )}
                  <p className="text-xs text-tx3 flex flex-wrap gap-x-2 gap-y-1">
                    <span>{KIND[c.kind] || c.kind}</span>
                    <span>·</span>
                    <span>{c.status === 'draft' ? `Créé ${timeAgo(c.created_at)}` : c.status === 'signed' ? `Signé ${timeAgo(c.signed_at)}` : `Envoyé ${timeAgo(c.sent_at)}`}</span>
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-x-4 gap-y-2 md:justify-end shrink-0">
                  {c.mail_issue && c.status === 'sent' && <span className="badge bg-red/15 text-red">Email non envoyé</span>}
                  {c.status !== 'draft' && <Progress signed={c.signers_signed} total={c.signers_total} />}
                  <ContractBadge status={c.status} />
                </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/* ───────── Nouveau contrat ───────── */
const NEEDS = { marque: ['brand'], createur: ['creator'], tripartite: ['brand', 'creator'] }

function NewContract({ prefill, onClose, onCreated }) {
  const [templates, setTemplates] = useState(null)
  const [tplId, setTplId]   = useState('')
  const [brand, setBrand]   = useState(null)
  const [creator, setCreator] = useState(null)
  const [match, setMatch]   = useState(null)
  const [mode, setMode]     = useState(prefill.match_id ? 'match' : 'pair')
  const [busy, setBusy]     = useState(false)
  const [error, setError]   = useState('')

  useEffect(() => {
    contractsApi.templates().then(r => {
      setTemplates(r.data)
      const slug = prefill.match_id || (prefill.brand_id && prefill.creator_id) ? 'collaboration-createur'
        : prefill.creator_id ? 'charte-createur' : 'partenariat-marque'
      setTplId((r.data.find(t => t.slug === slug) || r.data[0] || {}).id || '')
    }).catch(e => setError(e.message))
    if (prefill.brand_id) api.prospect('brand', prefill.brand_id).then(d => setBrand(d.prospect)).catch(() => {})
    if (prefill.creator_id) api.prospect('creator', prefill.creator_id).then(d => setCreator(d.prospect)).catch(() => {})
    if (prefill.match_id) api.matches().then(r => setMatch(r.data.find(m => m.id === prefill.match_id) || null)).catch(() => {})
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const tpl = templates?.find(t => t.id === tplId)
  const kind = tpl?.kind || 'marque'
  const viaMatch = kind === 'tripartite' && mode === 'match'
  const ready = tpl && (viaMatch ? match : NEEDS[kind].every(k => (k === 'brand' ? brand : creator)))
  const why = !tpl ? 'Choisis un modèle' : viaMatch ? 'Choisis un match'
    : NEEDS[kind].filter(k => !(k === 'brand' ? brand : creator)).map(k => (k === 'brand' ? 'Choisis une marque' : 'Choisis un créateur'))[0]

  async function create() {
    setBusy(true); setError('')
    try {
      const body = { template_id: tplId }
      if (viaMatch) body.match_id = match.id
      else {
        if (NEEDS[kind].includes('brand')) body.brand_id = brand.id
        if (NEEDS[kind].includes('creator')) body.creator_id = creator.id
      }
      const c = await contractsApi.create(body)
      onCreated(c.id)
    } catch (e) { setError(e.message); setBusy(false) }
  }

  return (
    <Modal title="Nouveau contrat" onClose={onClose} width="max-w-2xl" footer={<>
      <button type="button" className="btn-ghost min-h-[44px] sm:min-h-0" onClick={onClose}>Annuler</button>
      <button type="button" className="btn-blue min-h-[44px] sm:min-h-0" onClick={create} disabled={!ready || busy} title={why || ''}>
        {busy ? <><Spinner /> Création…</> : 'Créer le brouillon'}
      </button>
    </>}>
      {!templates && !error && <p className="flex items-center gap-2 text-sm text-tx3"><Spinner /> Chargement des modèles…</p>}
      {templates && (
        <div className="space-y-2">
          <p className="label">1. Modèle</p>
          <div className="grid gap-2">
            {templates.map(t => (
              <label key={t.id} className={`flex items-start gap-3 rounded-[14px] border p-3.5 cursor-pointer transition-colors ${
                t.id === tplId ? 'border-blue bg-blue/10' : 'border-white/10 hover:border-white/25'}`}>
                <input type="radio" name="tpl" className="mt-1 accent-[#2E44FF]" checked={t.id === tplId} onChange={() => setTplId(t.id)} />
                <span className="min-w-0">
                  <span className="block text-sm font-bold text-white">{t.titre}</span>
                  {t.description && <span className="block text-xs text-tx2 mt-0.5">{t.description}</span>}
                </span>
              </label>
            ))}
          </div>
        </div>
      )}
      {tpl && (
        <div className="space-y-3">
          <p className="label">2. {kind === 'tripartite' ? 'Marque et créateur' : kind === 'marque' ? 'Marque' : 'Créateur'}</p>
          {kind === 'tripartite' && (
            <Seg value={mode} onChange={setMode} label="Choisir" options={[['match', 'Depuis un match'], ['pair', 'Marque + créateur']]} />
          )}
          {viaMatch ? <MatchPicker value={match} onChange={setMatch} /> : (
            <div className="space-y-3">
              {NEEDS[kind].includes('brand') && <ProspectPicker kind="brand" value={brand} onChange={setBrand} />}
              {NEEDS[kind].includes('creator') && <ProspectPicker kind="creator" value={creator} onChange={setCreator} />}
            </div>
          )}
          <p className="text-xs text-tx3">Les informations des fiches (nom, site, montant, commission…) sont reprises dans le contrat. Tu complètes le reste ensuite.</p>
        </div>
      )}
      {error && <Alert tone="error">{error}</Alert>}
    </Modal>
  )
}

const nameOf = (kind, p) => (kind === 'brand' ? p.nom : creatorLabel(p))

function ProspectPicker({ kind, value, onChange }) {
  const [q, setQ] = useState('')
  const search = useDebounced(q, 250)
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    if (value) return
    setLoading(true)
    api.prospects(kind, { search: search.trim(), limit: 6, sort: search.trim() ? 'score' : 'recent' })
      .then(r => setRows(r.data)).catch(() => setRows([])).finally(() => setLoading(false))
  }, [kind, search, value])
  const label = kind === 'brand' ? 'Marque' : 'Créateur'

  if (value) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-[14px] border border-white/10 bg-s2 px-3.5 py-2.5">
        <span className="min-w-0">
          <span className="block label !text-[10px]">{label}</span>
          <span className="block text-sm font-bold text-white truncate">{nameOf(kind, value)}</span>
        </span>
        <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => onChange(null)}>Changer</button>
      </div>
    )
  }
  return (
    <div className="space-y-1.5">
      <input className="input" type="search" value={q} onChange={e => setQ(e.target.value)}
        placeholder={kind === 'brand' ? 'Chercher une marque…' : 'Chercher un créateur…'} aria-label={`Chercher : ${label}`} />
      <ul className="rounded-[14px] border border-white/8 divide-y divide-white/5 overflow-hidden">
        {loading && rows.length === 0 && <li className="px-3.5 py-3 text-sm text-tx3">Recherche…</li>}
        {!loading && rows.length === 0 && <li className="px-3.5 py-3 text-sm text-tx3">Aucun résultat.</li>}
        {rows.map(p => (
          <li key={p.id}>
            <button type="button" onClick={() => onChange(p)} className="w-full text-left px-3.5 py-2.5 min-h-[44px] hover:bg-white/5 flex items-center justify-between gap-3">
              <span className="min-w-0">
                <span className="block text-sm font-semibold text-white truncate">{nameOf(kind, p)}</span>
                <span className="block text-xs text-tx3 truncate">{[kind === 'creator' ? p.nom : p.ville, kind === 'brand' ? (p.email_decideur || p.email_contact) : p.email].filter(Boolean).join(' · ') || '—'}</span>
              </span>
              <span className="text-xs text-blue-l shrink-0">Choisir</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}

function MatchPicker({ value, onChange }) {
  const [matches, setMatches] = useState(null)
  const [q, setQ] = useState('')
  useEffect(() => { api.matches().then(r => setMatches(r.data)).catch(() => setMatches([])) }, [])
  if (value) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-[14px] border border-white/10 bg-s2 px-3.5 py-2.5">
        <span className="min-w-0 text-sm font-bold text-white truncate">{value.brand.nom} × {creatorLabel(value.creator)}</span>
        <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => onChange(null)}>Changer</button>
      </div>
    )
  }
  const s = q.trim().toLowerCase()
  const shown = (matches || []).filter(m => m.status !== 'declined' &&
    (!s || m.brand.nom.toLowerCase().includes(s) || creatorLabel(m.creator).toLowerCase().includes(s))).slice(0, 8)
  return (
    <div className="space-y-1.5">
      <input className="input" type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Chercher un match…" aria-label="Chercher un match" />
      <ul className="rounded-[14px] border border-white/8 divide-y divide-white/5 overflow-hidden">
        {!matches && <li className="px-3.5 py-3 text-sm text-tx3">Chargement…</li>}
        {matches && shown.length === 0 && <li className="px-3.5 py-3 text-sm text-tx3">Aucun match. Enregistre d’abord un match dans Matching, ou choisis « Marque + créateur ».</li>}
        {shown.map(m => (
          <li key={m.id}>
            <button type="button" onClick={() => onChange(m)} className="w-full text-left px-3.5 py-2.5 min-h-[44px] hover:bg-white/5 flex items-center justify-between gap-3">
              <span className="min-w-0 text-sm font-semibold text-white truncate">{m.brand.nom} × {creatorLabel(m.creator)}</span>
              <span className="text-xs text-blue-l shrink-0">Choisir</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
