import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, notifyChanged } from '../api'
import { CLIENT_STATUS, statusesOf } from '../lib/domains'
import EmailComposer from './EmailComposer'
import EnrollModal from './EnrollModal'
import { Alert, DomainChip, Drawer, ScoreDots, Spinner, prospectName, statusLabel, useOnChanged } from './ui'
import { AiInsight, EditForm, Infos, KeyFigures } from './prospect/Infos'
import { Sequences, TaskModal, Tasks, Timeline } from './prospect/Suivi'
import { CopyIcon, Icon } from './prospect/outils'
import { Contacts } from './prospect/Contacts'
import { IdentityCard, WhatsAppPanel } from './prospect/Identite'
import { TikTokBlock, TikTokPanel } from './prospect/TikTok'
import ProspectForms from './forms/ProspectForms'

/** Fiche prospect : tout ce qu'on sait d'une marque ou d'un créateur, et tout ce qu'on peut faire avec. */
export default function ProspectDrawer({ kind, id, onClose }) {
  const navigate = useNavigate()
  const [data, setData]       = useState(null)
  const [error, setError]     = useState('')
  const [editing, setEditing] = useState(false)
  const [modal, setModal]     = useState(null)   // { type: 'email' | 'enroll' | 'task', … }
  const gone = useRef(false)                      // fiche supprimée : on ne recharge plus
  const turn = useRef(0)

  const load = useCallback(() => {
    if (gone.current) return
    const mine = ++turn.current
    api.prospect(kind, id)
      .then(d => { if (mine === turn.current) { setData(d); setError('') } })
      .catch(e => { if (mine === turn.current) setError(e.message) })
  }, [kind, id])

  useEffect(load, [load])
  useOnChanged(load)   // se recharge après chaque action, d'ici ou d'ailleurs

  // Échap dans une fenêtre (email, relance…) ne ferme que la fenêtre, pas la fiche derrière
  const modalOpen = useRef(false)
  modalOpen.current = modal !== null
  const close = useCallback(() => { if (!modalOpen.current) onClose() }, [onClose])
  useEffect(() => { if (!modal) document.body.style.overflow = 'hidden' }, [modal])

  if (!data) {
    return (
      <Drawer title="Fiche prospect" onClose={onClose}>
        {error ? (
          <div className="space-y-3">
            <Alert tone="error">Impossible d’ouvrir cette fiche : {error}</Alert>
            <button className="btn-ghost btn-sm" onClick={() => { setError(''); load() }}>Réessayer</button>
          </div>
        ) : (
          <p className="flex items-center gap-2 text-sm text-tx3 py-10 justify-center"><Spinner /> Chargement de la fiche…</p>
        )}
      </Drawer>
    )
  }

  const { prospect: p, timeline, sequences, tasks, contacts = [], exclusion = null } = data
  const name  = prospectName(kind, p)
  const email = kind === 'brand' ? (p.email_decideur || p.email_contact) : p.email

  function findMatches() {
    onClose()
    navigate(`/matching?${kind === 'brand' ? 'brand_id' : 'creator_id'}=${id}`)
  }

  async function remove() {
    await api.deleteProspect(kind, id)
    gone.current = true
    notifyChanged()
    onClose()
  }

  return (
    <Drawer title={`Fiche de ${name}`} onClose={close} header={<Header kind={kind} p={p} />}>
      {error && <Alert tone="error">La fiche n’a pas pu être rechargée : {error}</Alert>}
      <IdentityCard kind={kind} p={p} contacts={contacts} />
      {exclusion && (
        <Alert tone="warn">
          Dans la liste d’exclusion ({exclusion.reason_label} : {exclusion.value}) : ne pas contacter, aucune relance ne partira.
        </Alert>
      )}

      {/* Actions rapides */}
      <div className="space-y-2">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
          <Action icon="mail" primary disabled={!email} onClick={() => setModal({ type: 'email' })}
            title={email ? `Écrire à ${email}` : 'Aucune adresse email sur cette fiche'}>Écrire un email</Action>
          <Action icon="sequence" onClick={() => setModal({ type: 'enroll' })}>Ajouter à une séquence</Action>
          <Action icon="calendar" onClick={() => setModal({ type: 'task' })}>Planifier une relance</Action>
          <Action icon="match" onClick={findMatches}>Trouver des matchs</Action>
        </div>
        {!email && (
          <p className="text-xs text-tx3">
            Pas d’adresse email sur cette fiche : ajoute-en une avec « Modifier » pour pouvoir lui écrire.
          </p>
        )}
        <WhatsAppPanel kind={kind} p={p} contacts={contacts} exclusion={exclusion}>
          <button type="button" className="btn-ghost btn-sm min-h-[40px] w-full sm:w-auto"
            onClick={() => { onClose(); navigate(`/contracts?new=1&${kind === 'brand' ? 'brand_id' : 'creator_id'}=${id}`) }}>
            Générer un contrat
          </button>
        </WhatsAppPanel>
        {kind === 'creator' && <TikTokPanel p={p} exclusion={exclusion} />}
      </div>

      <KeyFigures kind={kind} p={p} timeline={timeline} />
      {kind === 'creator' && <TikTokBlock p={p} />}
      <AiInsight kind={kind} p={p} />

      {editing
        ? <EditForm kind={kind} p={p} onClose={() => setEditing(false)} />
        : <Infos kind={kind} p={p} onEdit={() => setEditing(true)} />}
      <Contacts kind={kind} prospectId={id} contacts={contacts} />
      <ProspectForms kind={kind} id={id} />

      <Tasks tasks={tasks} onPlan={() => setModal({ type: 'task' })} />
      <Sequences sequences={sequences} onEnroll={() => setModal({ type: 'enroll' })} />
      <Timeline kind={kind} id={id} timeline={timeline}
        onReply={email ? (m) => setModal({ type: 'email', subject: /^re\s*:/i.test(m.subject || '') ? m.subject : `Re: ${m.subject || ''}`.trim() }) : null} />

      <Footer kind={kind} id={id} name={name} onDelete={remove} />

      {modal?.type === 'email' && (
        <EmailComposer kind={kind} id={id} to={email} name={name} defaultSubject={modal.subject || ''} onClose={() => setModal(null)} />
      )}
      {modal?.type === 'enroll' && <EnrollModal kind={kind} ids={[id]} onClose={() => setModal(null)} />}
      {modal?.type === 'task' && <TaskModal kind={kind} id={id} name={name} onClose={() => setModal(null)} />}
    </Drawer>
  )
}

/* ───────── En-tête : nom, statut, domaine, score ───────── */
function Header({ kind, p }) {
  const [pending, setPending] = useState(null)   // statut choisi, affiché en attendant le rechargement
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')
  useEffect(() => setPending(null), [p])

  async function change(status) {
    setPending(status); setBusy(true); setError('')
    try {
      await api.updateProspect(kind, p.id, { status })
      notifyChanged()
    } catch (e) {
      setError(e.message); setPending(null)
    } finally {
      setBusy(false)
    }
  }

  const status = pending || p.status
  const options = statusesOf(kind).includes(p.status) ? statusesOf(kind) : [p.status, ...statusesOf(kind)]
  const isClient = p.status === CLIENT_STATUS[kind]

  return (
    <div className="space-y-2.5">
      <div>
        <div className="flex items-center gap-3">
          <h2 className="min-w-0 text-lg sm:text-xl font-extrabold text-white tracking-tight leading-tight break-words">{prospectName(kind, p)}</h2>
          <ScoreDots score={p.score ?? 0} />
        </div>
        {kind === 'creator' && p.nom && <p className="text-sm text-tx2 truncate">{p.nom}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-2">
        <select
          className="select !w-auto !py-1.5 !pl-3 font-bold min-h-[40px] sm:min-h-0" aria-label="Statut du prospect"
          value={status} disabled={busy} onChange={e => change(e.target.value)}
        >
          {options.map(s => <option key={s} value={s}>{statusLabel(s)}</option>)}
        </select>
        <DomainChip slug={kind === 'brand' ? p.secteur : p.niche} />
        {isClient && <span className="badge bg-green/15 text-green">{kind === 'brand' ? 'Marque cliente' : 'Créateur inscrit'}</span>}
      </div>
      {error && <p className="text-xs text-red" role="alert">Statut non modifié : {error}</p>}
    </div>
  )
}

function Action({ icon, primary, children, ...props }) {
  return (
    <button
      type="button" {...props}
      className={`flex flex-col items-start justify-between gap-2.5 min-h-[76px] p-3 rounded-[14px] border text-left text-[13px] font-bold leading-tight transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${
        primary ? 'bg-blue border-blue text-white enabled:hover:bg-blue-h enabled:hover:border-blue-h'
                : 'bg-s1 border-white/10 text-tx enabled:hover:border-white/30 enabled:hover:text-white'}`}
    >
      <Icon name={icon} size={18} />
      <span>{children}</span>
    </button>
  )
}

/* ───────── Pied : lien de la fiche, suppression ───────── */
function Footer({ kind, id, name, onDelete }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')

  async function remove() {
    setBusy(true); setError('')
    try { await onDelete() } catch (e) { setError(e.message); setBusy(false) }
  }

  return (
    <div className="pt-1 pb-3 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <span className="flex items-center gap-1 text-xs text-tx3">
          Lien de la fiche <CopyIcon text={`${window.location.origin}/?fiche=${kind}:${id}`} label="Copier le lien de la fiche" />
        </span>
        {!confirm && (
          <button type="button" className="text-xs text-tx3 hover:text-red underline underline-offset-2 min-h-[40px]" onClick={() => setConfirm(true)}>
            Supprimer ce prospect
          </button>
        )}
      </div>
      {confirm && (
        <div className="rounded-xl border border-red/30 bg-red/[0.06] p-3.5 space-y-3">
          <p className="text-sm text-tx">
            Supprimer définitivement <b className="text-white">{name}</b> ? Ses messages, ses relances, ses notes et ses matchs seront effacés.
          </p>
          {error && <p className="text-xs text-red" role="alert">{error}</p>}
          <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
            <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={() => setConfirm(false)} disabled={busy}>Annuler</button>
            <button type="button" className="btn-danger btn-sm min-h-[40px]" onClick={remove} disabled={busy}>{busy ? 'Suppression…' : 'Supprimer définitivement'}</button>
          </div>
        </div>
      )}
    </div>
  )
}
