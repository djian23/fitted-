import { useCallback, useEffect, useState } from 'react'
import { suppressionsApi } from '../../lib/suppressions-api'
import { Alert, Pagination, Seg, Spinner, fmtDate, useDebounced } from '../ui'
import { ConfirmButton, SM, SectionHead, errText } from './common'

const PER_PAGE = 50

const KINDS = {
  email:     { label: 'Adresse',   plural: 'Adresses',  placeholder: 'contact@marque.fr', hint: 'Cette adresse ne recevra plus rien.' },
  domain:    { label: 'Domaine',   plural: 'Domaines',  placeholder: 'marque.fr',         hint: 'Aucune adresse de ce domaine ne sera contactée, et la marque dont c’est le site non plus.' },
  instagram: { label: 'Instagram', plural: 'Instagram', placeholder: '@compte',           hint: 'Ce compte ne recevra plus de message Instagram, et sa fiche plus d’email.' },
  // TikTok : proposé à l'ajout (créateurs TikTok), onglet affiché seulement s'il y en a
  tiktok:    { label: 'TikTok',    plural: 'TikTok',    placeholder: '@compte',           hint: 'Ce compte TikTok ne sera plus contacté, et sa fiche plus rien.', extra: true, form: true },
  // Messageries Unipile : ajoutés par le robot (STOP sur LinkedIn ou WhatsApp) ; à la main, on colle le lien ou le numéro
  linkedin:  { label: 'LinkedIn',  plural: 'LinkedIn',  placeholder: 'linkedin.com/in/…',  hint: 'Ce profil ne recevra plus d’invitation ni de message LinkedIn, et sa fiche plus rien.', extra: true },
  whatsapp:  { label: 'WhatsApp',  plural: 'WhatsApp',  placeholder: '+33 6 12 34 56 78',   hint: 'Ce numéro ne recevra plus de message WhatsApp, et sa fiche plus rien.', extra: true },
}
const BASE = Object.entries(KINDS).filter(([, v]) => !v.extra || v.form)

const REASONS = {
  stop: 'A répondu STOP', refus: 'Ne veut plus être contacté', rebond: 'Adresse inexistante',
  suppression: 'Fiche supprimée', manuel: 'Ajouté à la main', parti: 'A quitté la société',
}

const shown = (row) => (row.kind === 'instagram' || row.kind === 'tiktok' ? `@${row.value}` : row.value)

/** Devine le type à partir de ce qui est tapé (sans écraser un choix fait à la main). */
function guess(value) {
  const v = value.trim().toLowerCase()
  if (v.includes('linkedin.com/')) return 'linkedin'
  if (v.includes('tiktok.com/')) return 'tiktok'
  if (/^\+?[\d\s.()-]{8,}$/.test(v)) return 'whatsapp'
  if (v.startsWith('@') || v.includes('instagram.com/')) return 'instagram'
  if (v.includes('@')) return 'email'
  if (v.includes('.')) return 'domain'
  return null
}

function check(kind, value) {
  const v = value.trim().toLowerCase()
  if (!v) return 'Écris une adresse, un domaine ou un compte.'
  if (kind === 'email' && !/^[^@\s]+@[^@\s]+\.[a-z]{2,}$/.test(v)) return 'Cette adresse email n’a pas l’air complète (ex. : contact@marque.fr).'
  if (kind === 'domain' && !/^(https?:\/\/)?(www\.)?[a-z0-9][a-z0-9.-]*\.[a-z]{2,}(\/.*)?$/.test(v)) return 'Écris un domaine comme marque.fr, sans espace.'
  if (kind === 'linkedin' && !/linkedin\.com\/(in|company)\/[^/\s]+/.test(v)) return 'Colle le lien du profil, comme linkedin.com/in/prenom-nom.'
  if (kind === 'whatsapp' && v.replace(/\D/g, '').length < 8) return 'Écris un numéro complet, comme +33 6 12 34 56 78.'
  if (kind === 'tiktok' && !/^@?[a-z0-9_.]{1,30}$/.test(v.replace(/^(https?:\/\/)?(www\.|m\.)?tiktok\.com\//, '').replace(/^@/, '').replace(/[/?].*$/, ''))) return 'Écris un compte comme @createur.'
  if (kind === 'instagram' && !/^@?[a-z0-9_.]{1,30}$/.test(v.replace(/^(https?:\/\/)?(www\.)?instagram\.com\//, '').replace(/\/.*$/, ''))) return 'Écris un compte comme @marque.'
  return ''
}

function KindChip({ kind }) {
  return <span className="chip !py-0.5 font-mono !text-[11px] uppercase tracking-wider">{KINDS[kind]?.label || kind}</span>
}

function ReasonText({ reason }) {
  const auto = reason && reason !== 'manuel'
  return (
    <span className={`inline-flex items-center gap-1.5 ${reason === 'stop' || reason === 'refus' ? 'text-tx' : 'text-tx2'}`}>
      <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${auto ? 'bg-blue-l' : 'bg-tx3'}`} aria-hidden="true" />
      {REASONS[reason] || 'Ajouté à la main'}
    </span>
  )
}

function AddForm({ onAdded }) {
  const [value, setValue] = useState('')
  const [kind, setKind] = useState('email')
  const [touchedKind, setTouchedKind] = useState(false)
  const [state, setState] = useState({ saving: false, error: '', ok: '' })

  const type = (v) => {
    setValue(v)
    setState(s => ({ ...s, error: '', ok: '' }))
    const g = guess(v)
    if (g && !touchedKind) setKind(g)
  }

  const submit = async (e) => {
    e.preventDefault()
    const problem = check(kind, value)
    if (problem) return setState({ saving: false, error: problem, ok: '' })
    setState({ saving: true, error: '', ok: '' })
    try {
      const row = await suppressionsApi.add(value.trim(), kind)
      const stopped = row.stopped ? ` ${row.stopped} relance${row.stopped > 1 ? 's' : ''} en cours arrêtée${row.stopped > 1 ? 's' : ''}.` : ''
      setState({ saving: false, error: '', ok: `${shown(row)} est exclu.${stopped}` })
      setValue(''); setTouchedKind(false)
      onAdded()
    } catch (err) {
      setState({ saving: false, error: errText(err), ok: '' })
    }
  }

  return (
    <form onSubmit={submit} className="card2 p-4 space-y-3" noValidate>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="label">Exclure quelqu’un</span>
        <Seg value={kind} onChange={(k) => { setKind(k); setTouchedKind(true); setState(s => ({ ...s, error: '' })) }}
             label="Type à exclure" options={BASE.map(([k, v]) => [k, v.label])} />
      </div>
      <div className="flex flex-col sm:flex-row gap-2">
        <input className="input sm:flex-1" value={value} onChange={e => type(e.target.value)}
               placeholder={KINDS[kind].placeholder} aria-label={`${KINDS[kind].label} à exclure`}
               autoCapitalize="none" autoCorrect="off" spellCheck={false} inputMode={kind === 'email' ? 'email' : 'text'} />
        <button type="submit" className="btn-blue w-full sm:w-auto min-h-[44px]" disabled={state.saving || !value.trim()}>
          {state.saving && <Spinner />}{state.saving ? 'Ajout…' : 'Exclure'}
        </button>
      </div>
      <p className="text-xs text-tx3">{KINDS[kind].hint}</p>
      {state.error && <Alert tone="error">{state.error}</Alert>}
      {state.ok && <Alert tone="success">{state.ok}</Alert>}
    </form>
  )
}

export default function SuppressionSection() {
  const [filter, setFilter] = useState('')
  const [search, setSearch] = useState('')
  const q = useDebounced(search, 300)
  const [page, setPage] = useState(1)
  const [res, setRes] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [removing, setRemoving] = useState('')
  const [rowError, setRowError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const r = await suppressionsApi.list({ search: q, kind: filter, limit: PER_PAGE, offset: (page - 1) * PER_PAGE })
      setRes(r); setError('')
    } catch (e) {
      setError(errText(e))
    } finally {
      setLoading(false)
    }
  }, [q, filter, page])

  useEffect(() => { load() }, [load])
  useEffect(() => { setPage(1) }, [q, filter])

  const remove = async (row) => {
    setRemoving(row.id); setRowError('')
    try {
      await suppressionsApi.remove(row.id)
      await load()
    } catch (e) {
      setRowError(`${shown(row)} : ${errText(e)}`)
    } finally {
      setRemoving('')
    }
  }

  const counts = res?.counts || {}
  const all = Object.keys(KINDS).reduce((n, k) => n + (counts[k] || 0), 0)
  const pages = res ? Math.max(1, Math.ceil(res.total / PER_PAGE)) : 1
  const rows = res?.data || []
  const filters = [['', `Tout${all ? ` · ${all}` : ''}`],
    ...Object.entries(KINDS).filter(([k, v]) => !v.extra || counts[k] || filter === k)
      .map(([k, v]) => [k, `${v.plural}${counts[k] ? ` · ${counts[k]}` : ''}`])]

  return (
    <div className="space-y-5">
      <SectionHead title="Liste d’exclusion">
        Les adresses, domaines, comptes Instagram, profils LinkedIn et numéros WhatsApp de cette liste ne reçoivent plus jamais de message, même si une
        recherche les retrouve. Le robot y ajoute tout seul ceux qui répondent STOP, demandent à ne plus être contactés ou
        dont l’adresse n’existe pas.
      </SectionHead>

      <AddForm onAdded={() => { setPage(1); load() }} />

      <div className="flex flex-col lg:flex-row lg:items-center gap-2 lg:gap-3">
        <input className="input lg:w-72 lg:flex-none" type="search" value={search} onChange={e => setSearch(e.target.value)}
               placeholder="Rechercher une adresse, un domaine…" aria-label="Rechercher dans la liste d’exclusion" />
        {/* Mobile : liste déroulante (4 boutons ne tiennent pas sur 390 px) ; ordinateur : sélecteur segmenté */}
        <select className="select md:hidden" value={filter} onChange={e => setFilter(e.target.value)} aria-label="Filtrer par type">
          {filters.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
        <Seg className="hidden md:inline-flex self-start" value={filter} onChange={setFilter} label="Filtrer par type" options={filters} />
      </div>

      {rowError && <Alert tone="error">{rowError}</Alert>}
      {error && <Alert tone="error">{error}</Alert>}

      {!res && loading && (
        <div className="card py-12 flex items-center justify-center gap-2 text-sm text-tx3"><Spinner /> Chargement de la liste…</div>
      )}

      {res && rows.length === 0 && (
        <div className="card py-12 px-4 text-center text-sm text-tx3">
          {q || filter
            ? <>Rien ne correspond{q ? <> à « <span className="text-tx2">{q}</span> »</> : null}.</>
            : <>Personne n’est exclu pour l’instant. Ceux qui répondent STOP apparaîtront ici tout seuls ; tu peux aussi
                ajouter une adresse à la main ci-dessus.</>}
        </div>
      )}

      {rows.length > 0 && (
        <div className={`transition-opacity ${loading ? 'opacity-60' : ''}`}>
          {/* Mobile : cartes empilées */}
          <ul className="md:hidden space-y-2">
            {rows.map(row => (
              <li key={row.id} className="card p-4 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <span className="font-mono text-sm text-white break-all">{shown(row)}</span>
                  <KindChip kind={row.kind} />
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="space-y-1">
                    <ReasonText reason={row.reason} />
                    <span className="block font-mono text-tx3 tabular-nums">depuis le {fmtDate(row.created_at)}</span>
                  </span>
                  <ConfirmButton label="Retirer" confirmLabel="Oui, retirer" question="Il pourra être recontacté."
                                 busy={removing === row.id} busyLabel="Retrait…" className={`btn-ghost ${SM}`}
                                 onConfirm={() => remove(row)} />
                </div>
              </li>
            ))}
          </ul>

          {/* Ordinateur : tableau */}
          <div className="hidden md:block card overflow-hidden">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="table-th">Exclu</th>
                  <th className="table-th">Type</th>
                  <th className="table-th">Motif</th>
                  <th className="table-th">Depuis le</th>
                  <th className="table-th"><span className="sr-only">Action</span></th>
                </tr>
              </thead>
              <tbody>
                {rows.map(row => (
                  <tr key={row.id}>
                    <td className="table-td font-mono text-white break-all">{shown(row)}</td>
                    <td className="table-td"><KindChip kind={row.kind} /></td>
                    <td className="table-td"><ReasonText reason={row.reason} /></td>
                    <td className="table-td font-mono text-xs tabular-nums whitespace-nowrap">{fmtDate(row.created_at)}</td>
                    <td className="table-td text-right whitespace-nowrap">
                      <ConfirmButton label="Retirer" confirmLabel="Oui, retirer" question="Il pourra être recontacté."
                                     busy={removing === row.id} busyLabel="Retrait…" className={`btn-ghost ${SM}`}
                                     onConfirm={() => remove(row)} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pt-4"><Pagination page={page} pages={pages} onChange={setPage} /></div>
        </div>
      )}
    </div>
  )
}
