import { useState } from 'react'
import { api, notifyChanged } from '../../api'
import { fmtPhone, toE164 } from '../../lib/whatsapp'
import { Alert, Field, Section, Spinner } from '../ui'
import { MobileChip } from './Identite'
import { CopyIcon, ExtLink, Icon, telUrl, webLabel, webUrl } from './outils'

const EMPTY = { nom: '', role: '', email: '', telephone: '', whatsapp: '', linkedin: '', notes: '', principal: false }
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function ContactForm({ kind, prospectId, contact, first, onClose }) {
  const [form, setForm]   = useState(() => contact ? Object.fromEntries(Object.keys(EMPTY).map(k => [k, contact[k] ?? EMPTY[k]])) : { ...EMPTY, principal: first })
  const [busy, setBusy]   = useState(false)
  const [error, setError] = useState('')
  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  async function submit(e) {
    e.preventDefault()
    const data = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, typeof v === 'string' ? v.trim() : v]))
    if (!data.nom && !data.email && !data.telephone && !data.whatsapp && !data.linkedin) return setError('Indique au moins un nom, un email, un téléphone ou un lien LinkedIn.')
    if (data.email && !EMAIL.test(data.email)) return setError('L’adresse email n’a pas l’air valide.')
    if (data.whatsapp && !toE164(data.whatsapp)) return setError('Numéro WhatsApp illisible : écris-le avec l’indicatif, par exemple +33 6 12 34 56 78.')
    setBusy(true); setError('')
    try {
      if (contact) {
        const changes = Object.fromEntries(Object.entries(data).filter(([k, v]) => v !== (contact[k] ?? EMPTY[k])))
        if (Object.keys(changes).length) await api.updateContact(contact.id, changes)
      } else {
        await api.createContact({ kind, prospect_id: prospectId, ...data })
      }
      notifyChanged()
      onClose()
    } catch (err) {
      setError(err.message); setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="card2 p-3.5 space-y-3" noValidate>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <Field label="Nom"><input className="input" maxLength={120} value={form.nom} onChange={e => set('nom', e.target.value)} placeholder="Prénom Nom" /></Field>
        <Field label="Rôle"><input className="input" maxLength={80} value={form.role} onChange={e => set('role', e.target.value)} placeholder={kind === 'brand' ? 'Fondatrice, marketing…' : 'Agent, manager…'} /></Field>
        <Field label="Email"><input className="input" type="email" autoCapitalize="none" maxLength={200} value={form.email} onChange={e => set('email', e.target.value)} /></Field>
        <Field label="Téléphone"><input className="input" type="tel" maxLength={40} value={form.telephone} onChange={e => set('telephone', e.target.value)} /></Field>
        <Field label="WhatsApp" hint="Seulement un numéro publié comme WhatsApp."><input className="input" type="tel" maxLength={40} value={form.whatsapp} onChange={e => set('whatsapp', e.target.value)} placeholder="+33 6…" /></Field>
        <Field label="LinkedIn"><input className="input" inputMode="url" autoCapitalize="none" maxLength={300} value={form.linkedin} onChange={e => set('linkedin', e.target.value)} placeholder="linkedin.com/in/…" /></Field>
        <Field label="Notes" className="sm:col-span-2"><textarea className="input h-16 resize-y" maxLength={2000} value={form.notes} onChange={e => set('notes', e.target.value)} /></Field>
      </div>
      <label className="flex items-center gap-2.5 min-h-[40px] text-sm text-tx cursor-pointer">
        <input type="checkbox" className="w-4 h-4 accent-blue" checked={form.principal} onChange={e => set('principal', e.target.checked)} />
        Contact principal{kind === 'brand' && <span className="text-xs text-tx3">(décideur utilisé par les séquences)</span>}
      </label>
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex flex-col-reverse sm:flex-row sm:justify-end gap-2">
        <button type="button" className="btn-ghost btn-sm min-h-[40px]" onClick={onClose} disabled={busy}>Annuler</button>
        <button type="submit" className="btn-blue btn-sm min-h-[40px]" disabled={busy}>{busy ? 'Enregistrement…' : contact ? 'Enregistrer' : 'Ajouter le contact'}</button>
      </div>
    </form>
  )
}

function ContactRow({ kind, c, onEdit }) {
  const [confirm, setConfirm] = useState(false)
  const [busy, setBusy]       = useState(false)
  const [error, setError]     = useState('')

  async function run(fn) {
    setBusy(true); setError('')
    try { await fn(); notifyChanged() } catch (e) { setError(e.message) } finally { setBusy(false); setConfirm(false) }
  }

  return (
    <li className="py-3 first:pt-0 last:pb-0 border-b border-white/5 last:border-0 space-y-1.5 min-w-0">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <span className="text-sm font-bold text-white break-words">{c.nom || 'Sans nom'}</span>
        {c.role && <span className="text-xs text-tx2">{c.role}</span>}
        {c.principal && <span className="badge bg-blue/15 text-blue-t">Principal</span>}
      </div>
      <div className="flex flex-col gap-1 text-sm min-w-0">
        {c.email && <span className="flex items-center gap-1 min-w-0"><a href={`mailto:${c.email}`} className="link break-all">{c.email}</a><CopyIcon text={c.email} label="Copier l’email" /></span>}
        {c.telephone && <span className="flex items-center gap-1.5"><a href={telUrl(c.telephone)} className="link tabular-nums">{fmtPhone(c.telephone)}</a><MobileChip value={c.telephone} /></span>}
        {c.whatsapp && <span className="flex items-center gap-1.5"><span className="tabular-nums text-tx">{fmtPhone(c.whatsapp)}</span><span className="chip !py-0.5 !text-[11px]">WhatsApp publié</span></span>}
        {c.linkedin && <ExtLink href={webUrl(c.linkedin)}>{webLabel(c.linkedin)}</ExtLink>}
        {c.notes && <span className="text-xs text-tx2 whitespace-pre-wrap break-words">{c.notes}</span>}
        {c.source && c.source !== 'manuel' && <span className="text-xs text-tx3">Source : {c.source === 'fiche' ? 'décideur de la fiche' : c.source === 'linkedin' ? 'LinkedIn' : c.source}</span>}
      </div>
      {error && <p className="text-xs text-red" role="alert">{error}</p>}
      {confirm ? (
        <div className="flex flex-wrap items-center gap-2 pt-1">
          <span className="text-xs text-tx2">Supprimer ce contact{c.principal && kind === 'brand' ? ' (le décideur de la fiche sera vidé)' : ''} ?</span>
          <button className="btn-danger btn-sm min-h-[40px] sm:min-h-0" disabled={busy} onClick={() => run(() => api.deleteContact(c.id))}>Supprimer</button>
          <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" disabled={busy} onClick={() => setConfirm(false)}>Annuler</button>
        </div>
      ) : (
        <div className="flex flex-wrap gap-x-1 gap-y-1 -ml-2">
          <button className="link text-xs font-bold px-2 min-h-[40px] sm:min-h-[28px]" onClick={onEdit}>Modifier</button>
          {!c.principal && <button className="link text-xs font-bold px-2 min-h-[40px] sm:min-h-[28px]" disabled={busy} onClick={() => run(() => api.updateContact(c.id, { principal: true }))}>Choisir comme principal</button>}
          <button className="text-xs text-tx3 hover:text-red px-2 min-h-[40px] sm:min-h-[28px]" onClick={() => setConfirm(true)}>Supprimer</button>
        </div>
      )}
    </li>
  )
}

/** Marque : cherche ses décideurs sur LinkedIn (compte connecté par Unipile) et les ajoute comme contacts. */
function LinkedinFinder({ brandId }) {
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  async function find() {
    setBusy(true); setMsg(null)
    try {
      const r = await api.linkedinDecideurs(brandId)
      setMsg(r.added
        ? ['success', `${r.added} décideur${r.added > 1 ? 's' : ''} LinkedIn ajouté${r.added > 1 ? 's' : ''}${r.demo ? ' (fictifs, mode démo)' : ''}.`]
        : ['info', 'Aucun nouveau décideur trouvé sur LinkedIn (déjà connus, ou dans la liste d’exclusion).'])
      if (r.added) notifyChanged()
    } catch (e) {
      setMsg(['error', e.message])
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-2">
      <button type="button" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0 w-full sm:w-auto" onClick={find} disabled={busy}>
        {busy ? <Spinner size={12} /> : <Icon name="user" size={13} />} Trouver les décideurs LinkedIn
      </button>
      <p className="text-xs text-tx3">Fondateur, CEO, marketing, communication, partenariats, influence. Le plus pertinent devient principal s’il n’y en a pas.</p>
      {msg && <Alert tone={msg[0]}>{msg[1]}</Alert>}
    </div>
  )
}

/** Personnes à contacter : décideur, attachée de presse, agent… Le principal d'une marque est son décideur. */
export function Contacts({ kind, prospectId, contacts = [] }) {
  const [editing, setEditing] = useState(null)   // 'new' | id du contact
  return (
    <Section title={<>Contacts{contacts.length > 0 && <span className="ml-2 font-mono text-xs font-medium text-tx3 tabular-nums">{contacts.length}</span>}</>}
      right={editing !== 'new' && <button className="btn-ghost btn-sm min-h-[40px] sm:min-h-0" onClick={() => setEditing('new')}><Icon name="plus" size={13} />Ajouter</button>}>
      <div className="space-y-3">
        {editing === 'new' && <ContactForm kind={kind} prospectId={prospectId} first={!contacts.length} onClose={() => setEditing(null)} />}
        {contacts.length === 0 && editing !== 'new' && (
          <p className="text-sm text-tx3">{kind === 'brand' ? 'Aucun contact. Ajoute le décideur ou la bonne personne à qui écrire.' : 'Aucun contact en plus du créateur (agent, manager…).'}</p>
        )}
        {kind === 'brand' && editing !== 'new' && <LinkedinFinder brandId={prospectId} />}
        {contacts.length > 0 && (
          <ul>
            {contacts.map(c => editing === c.id
              ? <li key={c.id} className="py-3 first:pt-0"><ContactForm kind={kind} prospectId={prospectId} contact={c} onClose={() => setEditing(null)} /></li>
              : <ContactRow key={c.id} kind={kind} c={c} onEdit={() => setEditing(c.id)} />)}
          </ul>
        )}
      </div>
    </Section>
  )
}
