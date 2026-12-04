import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import EnrollModal from '../components/EnrollModal'
import { ExportButton, Filters, KindSeg, ProspectRows, WORDS, countLabel, useProspectList } from '../components/ProspectList'
import { useProspect } from '../components/prospect-context'
import { Alert, Field, Modal, Page, PageHeader, prospectName, statusLabel } from '../components/ui'
import { CITIES, CLIENT_STATUS, DOMAINS, domainLabel, statusesOf } from '../lib/domains'
import DomainOptions from '../components/DomainOptions'

export default function Prospects() {
  const list = useProspectList('prospects')
  const { kind } = list
  const [selected, setSelected] = useState(() => new Set())
  const [notice, setNotice]     = useState(null) // { tone, text, clients? }
  const [adding, setAdding]     = useState(false)
  const [enrolling, setEnrolling] = useState(false)
  const [busy, setBusy]         = useState(false)

  // la sélection ne survit pas à un changement de type ou de filtre : on n'agit que sur ce qu'on voit
  const filterKey = JSON.stringify(list.query)
  useEffect(() => { setSelected(new Set()) }, [kind, filterKey])
  useEffect(() => { setNotice(null) }, [kind])

  const selection = useMemo(() => ({
    ids: selected,
    toggle: (id) => setSelected(prev => { const next = new Set(prev); next.has(id) ? next.delete(id) : next.add(id); return next }),
    setMany: (ids, on) => setSelected(prev => { const next = new Set(prev); ids.forEach(id => (on ? next.add(id) : next.delete(id))); return next }),
  }), [selected])

  async function changeStatus(status) {
    const ids = [...selected]
    setBusy(true); setNotice(null)
    try {
      for (let i = 0; i < ids.length; i += 500) await api.bulkStatus(kind, ids.slice(i, i + 500), status)
      setSelected(new Set())
      setNotice({ tone: 'success', text: `Statut « ${statusLabel(status)} » appliqué à ${countLabel(kind, ids.length)}.`, clients: status === CLIENT_STATUS[kind] })
      notifyChanged()
    } catch (e) {
      setNotice({ tone: 'error', text: `Le statut n’a pas pu être changé : ${e.message}` })
    } finally {
      setBusy(false)
    }
  }

  return (
    <Page width="max-w-[1600px]">
      <PageHeader
        eyebrow="Prospection" title="Prospects"
        right={
          <div className="flex gap-2 w-full sm:w-auto">
            <ExportButton list={list} onError={text => setNotice(text ? { tone: 'error', text } : null)} className="btn-ghost flex-1 sm:flex-none" />
            <button type="button" className="btn-blue flex-1 sm:flex-none" onClick={() => setAdding(true)}>+ Ajouter</button>
          </div>
        }
      >
        <p className="mt-1 text-sm text-tx2">Les marques et les influenceurs à contacter. Clique sur un nom pour ouvrir sa fiche.</p>
      </PageHeader>

      <KindSeg list={list} />
      <Filters list={list} />

      {notice && (
        <Alert tone={notice.tone}>
          {notice.text}
          {notice.clients && <> À retrouver dans <Link to={`/clients${kind === 'creator' ? '?type=creator' : ''}`} className="underline font-semibold">Clients</Link>.</>}
        </Alert>
      )}

      <ProspectRows
        list={list} selection={selection}
        chips={list.f.search_id && <SearchChip id={list.f.search_id} onRemove={() => list.set({ search_id: '' })} />}
        empty={
          <div className="card py-12 px-5 text-center space-y-4">
            <p className="text-base font-bold text-white">
              {kind === 'brand' ? 'Aucune marque à prospecter pour l’instant' : 'Aucun influenceur à prospecter pour l’instant'}
            </p>
            <p className="text-sm text-tx2 max-w-md mx-auto">
              Lance une recherche par domaine pour en trouver, ou ajoute {kind === 'brand' ? 'une marque' : 'un créateur'} que tu connais déjà.
            </p>
            <div className="flex flex-col sm:flex-row justify-center gap-2">
              <Link to="/search" className="btn-blue">Lancer une recherche</Link>
              <button type="button" className="btn-ghost" onClick={() => setAdding(true)}>+ Ajouter à la main</button>
            </div>
          </div>
        }
      />

      {selected.size > 0 && (
        <BulkBar
          kind={kind} count={selected.size} busy={busy}
          onEnroll={() => setEnrolling(true)} onStatus={changeStatus} onClear={() => setSelected(new Set())}
        />
      )}

      {enrolling && (
        <EnrollModal
          kind={kind} ids={[...selected]}
          onClose={() => setEnrolling(false)}
          onDone={() => setNotice(null)}
        />
      )}
      {adding && <AddModal kind={kind} onClose={() => setAdding(false)} />}
    </Page>
  )
}

/** Puce « Résultats d'une recherche » (lien venant de la page Recherche). Un clic la retire. */
function SearchChip({ id, onRemove }) {
  const [search, setSearch] = useState(null)
  useEffect(() => {
    let alive = true
    api.searches().then(d => alive && setSearch(d.data.find(s => s.id === id) || null)).catch(() => {})
    return () => { alive = false }
  }, [id])
  return (
    <button
      type="button" onClick={onRemove} title="Retirer ce filtre"
      className="inline-flex items-center gap-2 rounded-full border border-blue/50 bg-blue/15 py-1.5 pl-3 pr-2.5 text-xs font-semibold text-blue-t hover:border-blue-l"
    >
      Résultats d’une recherche{search && ` · ${domainLabel(search.domaine)}`}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12" /></svg>
      <span className="sr-only">Retirer</span>
    </button>
  )
}

/** Barre d'actions groupées, collée en bas de l'écran tant qu'une sélection existe. */
function BulkBar({ kind, count, busy, onEnroll, onStatus, onClear }) {
  const [status, setStatus] = useState('')
  return (
    <div className="sticky bottom-3 z-20" role="region" aria-label="Actions sur la sélection">
      <div className="rounded-r border border-blue/50 bg-s3 shadow-[0_12px_40px_rgba(0,0,0,.6)] p-3 flex flex-wrap items-center gap-x-3 gap-y-2.5">
        <div className="flex items-center justify-between gap-3 w-full lg:w-auto">
          <p className="text-sm font-bold text-white tabular-nums">
            {countLabel(kind, count)} sélectionné{kind === 'brand' ? 'e' : ''}{count > 1 ? 's' : ''}
          </p>
          <button type="button" className="lg:hidden text-sm font-semibold text-tx2 hover:text-white py-2 px-1" onClick={onClear}>Désélectionner</button>
        </div>
        <button type="button" className="btn-blue w-full sm:w-auto" onClick={onEnroll} disabled={busy}>Ajouter à une séquence</button>
        <div className="flex gap-2 w-full sm:w-auto sm:flex-1 lg:flex-none">
          <select className="select flex-1 sm:w-52 sm:flex-none" aria-label="Nouveau statut" value={status} onChange={e => setStatus(e.target.value)}>
            <option value="">Changer le statut…</option>
            {statusesOf(kind).map(s => <option key={s} value={s}>{statusLabel(s)}</option>)}
          </select>
          <button
            type="button" className="btn-ghost" disabled={!status || busy}
            title={status ? undefined : 'Choisis d’abord un statut dans la liste'}
            onClick={() => { onStatus(status); setStatus('') }}
          >{busy ? 'En cours…' : 'Appliquer'}</button>
        </div>
        <button type="button" className="hidden lg:inline-flex btn-ghost ml-auto" onClick={onClear}>Désélectionner</button>
      </div>
    </div>
  )
}

/* ───────── Ajout à la main ───────── */
const EMPTY = {
  brand:   { nom: '', domaine: '', secteur: '', ville: '', email_contact: '', prenom_decideur: '', nom_decideur: '', telephone: '', instagram_handle: '' },
  creator: { instagram_handle: '', tiktok_handle: '', nom: '', niche: '', ville: '', email: '', followers: '', website: '' },
}

// mêmes nettoyages que l'API, pour retrouver une fiche déjà existante
const cleanDomain = (v) => v.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split('/')[0]
const cleanHandle = (v) => v.trim().toLowerCase().replace(/^https?:\/\/(www\.)?(instagram|tiktok)\.com\//, '').replace(/^@/, '').split(/[/?]/)[0]

function AddModal({ kind, onClose }) {
  const { open } = useProspect()
  const brand = kind === 'brand'
  const [form, setForm]         = useState(EMPTY[kind])
  const [busy, setBusy]         = useState(false)
  const [error, setError]       = useState('')
  const [existing, setExisting] = useState(null) // fiche déjà présente (doublon)

  const bind = (name) => ({ value: form[name], onChange: e => setForm(f => ({ ...f, [name]: e.target.value })) })
  const handle = cleanHandle(form.instagram_handle)
  const handleOk = /^[a-z0-9_.]{2,30}$/.test(handle)
  // créateur : un compte Instagram ou un compte TikTok (ou les deux)
  const tiktok = brand ? '' : cleanHandle(form.tiktok_handle || '')
  const tiktokOk = /^[a-z0-9_.]{2,30}$/.test(tiktok)
  const missing = brand ? !form.nom.trim()
    : !(handleOk || tiktokOk) || (handle && !handleOk) || (tiktok && !tiktokOk)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError(''); setExisting(null)
    const data = { ...form, instagram_handle: handle }
    if (!brand) { data.followers = form.followers.replace(/\D/g, ''); data.tiktok_handle = tiktok }
    try {
      const row = await api.createProspect(kind, data)
      notifyChanged()
      onClose()
      open(kind, row.id) // la fiche s'ouvre pour compléter et contacter
    } catch (err) {
      setError(err.message)
      // doublon : on propose d'ouvrir la fiche qui existe déjà
      const key = brand ? cleanDomain(form.domaine) : handle || tiktok
      if (key) {
        const found = await api.prospects(kind, { search: key, limit: 20 })
          .then(d => d.data.find(p => (brand ? (p.domaine || '').toLowerCase() === key : p.instagram_handle === key || p.tiktok_handle === key)))
          .catch(() => null)
        setExisting(found || null)
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal
      title={brand ? 'Ajouter une marque' : 'Ajouter un créateur'} onClose={onClose}
      footer={
        <>
          <button type="button" className="btn-ghost" onClick={onClose}>Annuler</button>
          <button
            type="submit" form="add-prospect" className="btn-blue" disabled={busy || missing}
            title={missing ? (brand ? 'Indique le nom de la marque' : 'Indique un compte Instagram ou TikTok valide') : undefined}
          >{busy ? 'Ajout…' : 'Ajouter'}</button>
        </>
      }
    >
      <form id="add-prospect" onSubmit={submit} className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {brand ? (
          <>
            <Field label="Nom de la marque *" className="sm:col-span-2">
              <input className="input" autoFocus required maxLength={120} placeholder="Ex. Maison Lune" {...bind('nom')} />
            </Field>
            <Field label="Site web" hint="Sert à repérer les doublons.">
              <input className="input" inputMode="url" autoCapitalize="none" placeholder="maisonlune.fr" {...bind('domaine')} />
            </Field>
            <Field label="Domaine">
              <select className="select" {...bind('secteur')}>
                <option value="">À préciser</option>
                <DomainOptions />
              </select>
            </Field>
            <Field label="Email de contact">
              <input className="input" type="email" autoCapitalize="none" placeholder="contact@maisonlune.fr" {...bind('email_contact')} />
            </Field>
            <Field label="Téléphone">
              <input className="input" type="tel" placeholder="01 23 45 67 89" {...bind('telephone')} />
            </Field>
            <Field label="Prénom du contact">
              <input className="input" placeholder="Camille" {...bind('prenom_decideur')} />
            </Field>
            <Field label="Nom du contact">
              <input className="input" placeholder="Martin" {...bind('nom_decideur')} />
            </Field>
            <Field label="Compte Instagram">
              <input className="input" autoCapitalize="none" placeholder="@maisonlune" {...bind('instagram_handle')} />
            </Field>
            <Field label="Ville">
              <input className="input" list="add-cities" placeholder="Paris" {...bind('ville')} />
            </Field>
          </>
        ) : (
          <>
            <Field
              label="Compte Instagram"
              hint={form.instagram_handle && !handleOk ? 'Le compte doit faire 2 à 30 caractères : lettres, chiffres, points ou tirets bas.' : 'Tu peux coller le @ ou le lien du profil.'}
            >
              <input className="input" autoFocus autoCapitalize="none" placeholder="@lea.dupont" {...bind('instagram_handle')} />
            </Field>
            <Field
              label="Compte TikTok"
              hint={form.tiktok_handle && !tiktokOk ? 'Le compte doit faire 2 à 30 caractères : lettres, chiffres, points ou tirets bas.' : 'Au moins un des deux comptes.'}
            >
              <input className="input" autoCapitalize="none" placeholder="@lea.dupont" {...bind('tiktok_handle')} />
            </Field>
            <Field label="Nom">
              <input className="input" placeholder="Léa Dupont" {...bind('nom')} />
            </Field>
            <Field label="Domaine">
              <select className="select" {...bind('niche')}>
                <option value="">À préciser</option>
                <DomainOptions />
              </select>
            </Field>
            <Field label="Abonnés">
              <input className="input" inputMode="numeric" placeholder="12 000" {...bind('followers')} />
            </Field>
            <Field label="Ville">
              <input className="input" list="add-cities" placeholder="Paris" {...bind('ville')} />
            </Field>
            <Field label="Email">
              <input className="input" type="email" autoCapitalize="none" placeholder="lea@exemple.fr" {...bind('email')} />
            </Field>
            <Field label="Site ou lien">
              <input className="input" inputMode="url" autoCapitalize="none" placeholder="linktr.ee/lea" {...bind('website')} />
            </Field>
          </>
        )}
        <datalist id="add-cities">{CITIES.map(c => <option key={c} value={c} />)}</datalist>
      </form>

      {error && (
        <Alert tone={existing ? 'warn' : 'error'}>
          {error}.{' '}
          {existing && (
            <button type="button" className="underline font-semibold" onClick={() => { onClose(); open(kind, existing.id) }}>
              Ouvrir la fiche de {prospectName(kind, existing)}
            </button>
          )}
        </Alert>
      )}
      <p className="text-xs text-tx3">
        {WORDS[kind].one === 'marque' ? 'La marque' : 'Le créateur'} arrive dans tes prospects avec le statut « Découvert ». Tu complètes le reste dans sa fiche.
      </p>
    </Modal>
  )
}
