import { useEffect, useMemo, useState } from 'react'
import { api, notifyChanged } from '../../api'
import { countWords, whatsappText } from '../../lib/templates'
import { fmtPhone, isFrMobile, waLink, whatsappTarget } from '../../lib/whatsapp'
import { Alert } from '../ui'
import { ExtLink, Icon, instaUrl, sirenUrl, tiktokUrl, webLabel, webUrl } from './outils'

const has = (v) => v !== null && v !== undefined && String(v).trim() !== ''
// « 123456789 » → « 123 456 789 »
const fmtSiren = (v) => String(v).replace(/\D/g, '').slice(0, 9).replace(/(\d{3})(?=\d)/g, '$1 ')

/** Puce « mobile » à côté d'un numéro français en 06 / 07 : WhatsApp possible, jamais vérifié. */
export function MobileChip({ value }) {
  if (!isFrMobile(value)) return null
  return <span className="chip !py-0.5 !text-[11px]" title="Mobile : WhatsApp possible, non vérifié">mobile</span>
}

function Social({ href, children }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer"
      className="chip min-h-[32px] hover:text-white hover:border-white/30 focus-visible:outline focus-visible:outline-2 focus-visible:outline-blue">
      {children}
    </a>
  )
}

/** Carte d'identité en tête de fiche : qui c'est, où le trouver, qui contacter. Une ligne vide n'est jamais affichée. */
export function IdentityCard({ kind, p, contacts = [] }) {
  const main = contacts.find(c => c.principal)
  const socials = kind === 'brand'
    ? [
        p.instagram_handle && ['Instagram', instaUrl(p.instagram_handle)],
        p.tiktok_handle && ['TikTok', tiktokUrl(p.tiktok_handle)],
        p.facebook_url && ['Facebook', webUrl(p.facebook_url)],
        p.linkedin_url && ['LinkedIn', webUrl(p.linkedin_url)],
        p.youtube_url && ['YouTube', webUrl(p.youtube_url)],
        p.pinterest_url && ['Pinterest', webUrl(p.pinterest_url)],
        p.contact_url && ['Page contact', webUrl(p.contact_url)],
      ]
    : [
        p.tiktok_handle && ['TikTok', tiktokUrl(p.tiktok_handle)],
        p.youtube_url && ['YouTube', webUrl(p.youtube_url)],
        p.website && [webLabel(p.website).slice(0, 28), webUrl(p.website)],
      ]
  const links = socials.filter(Boolean)
  const site = kind === 'brand' ? p.domaine : null
  const place = [p.code_postal, p.ville].filter(has).join(' ')
  const legal = kind === 'brand' && (has(p.raison_sociale) || has(p.siren))

  const rows = [
    (site || (kind === 'creator' && (p.instagram_handle || p.tiktok_handle)) || place) && (
      <p key="web" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
        {site && <ExtLink href={webUrl(site)}>{webLabel(site)}</ExtLink>}
        {kind === 'creator' && p.instagram_handle && <ExtLink href={instaUrl(p.instagram_handle)}>@{p.instagram_handle}</ExtLink>}
        {kind === 'creator' && !p.instagram_handle && p.tiktok_handle && <ExtLink href={tiktokUrl(p.tiktok_handle)}>@{p.tiktok_handle} · TikTok</ExtLink>}
        {kind === 'creator' && has(p.nom) && <span className="text-tx">{p.nom}</span>}
        {place && <span className="text-tx2">{place}</span>}
      </p>
    ),
    legal && (
      <p key="legal" className="text-sm text-tx2 break-words">
        {has(p.raison_sociale) && <span className="text-tx">{p.raison_sociale}</span>}
        {has(p.raison_sociale) && has(p.siren) && ' · '}
        {has(p.siren) && (
          <a href={sirenUrl(p.siren)} target="_blank" rel="noopener noreferrer" className="link font-mono tabular-nums"
            title="Voir l’entreprise sur l’annuaire des entreprises (data.gouv.fr)">SIREN {fmtSiren(p.siren)}</a>
        )}
      </p>
    ),
    main && (has(main.nom) || has(main.email)) && (
      <p key="contact" className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm min-w-0">
        <Icon name="user" size={14} />
        {has(main.nom) && <span className="font-bold text-white">{main.nom}</span>}
        {has(main.role) && <span className="text-tx2">{main.role}</span>}
        {has(main.email) && <a href={`mailto:${main.email}`} className="link break-all">{main.email}</a>}
      </p>
    ),
    links.length > 0 && (
      <div key="socials" className="flex flex-wrap gap-1.5">
        {links.map(([label, href]) => <Social key={label} href={href}>{label}</Social>)}
      </div>
    ),
  ].filter(Boolean)

  if (!rows.length) return null
  return <div className="card2 p-3.5 space-y-2 min-w-0" aria-label="Identité">{rows}</div>
}

const WARN = {
  brand: 'Prospection B2B : un message lié à son activité est permis. Présente-toi, reste bref et laisse-lui la possibilité de refuser ; en cas de refus, passe la fiche en Perdu.',
  creator: 'N’écris sur WhatsApp qu’à un créateur qui a lui-même publié ce numéro pour les collaborations (bio, lien en bio). Sinon, passe par l’email ou le DM.',
}

/**
 * Bouton « Écrire sur WhatsApp » : ouvre wa.me avec un message court prérempli. Rien ne part tout seul :
 * l'ouverture est notée dans l'historique, puis « Message WhatsApp envoyé » l'enregistre comme un contact.
 */
export function WhatsAppPanel({ kind, p, contacts, exclusion, children }) {
  const target = useMemo(() => whatsappTarget(kind, p, contacts, exclusion), [kind, p, contacts, exclusion])
  const [open, setOpen]     = useState(false)
  const [text, setText]     = useState(() => whatsappText(kind, p))
  const [opened, setOpened] = useState(false)
  const [busy, setBusy]     = useState(false)
  const [done, setDone]     = useState(false)
  const [error, setError]   = useState('')
  useEffect(() => { if (!open) { setText(whatsappText(kind, p)); setOpened(false); setDone(false) } }, [kind, p, open])

  const words = countWords(text)
  const link = target.number ? waLink(target.number, text.trim()) : null

  async function journal(action) {
    setError('')
    try {
      await api.whatsapp(kind, p.id, { action, number: target.number, text: action === 'sent' ? text.trim() : undefined })
      return true
    } catch (e) {
      setError(e.message)
      return false
    }
  }

  async function markSent() {
    setBusy(true)
    if (await journal('sent')) { setDone(true); notifyChanged() }
    setBusy(false)
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-col sm:flex-row gap-2">
        <button type="button" className="btn-ghost btn-sm min-h-[40px] w-full sm:w-auto" disabled={target.disabled}
          aria-expanded={open} onClick={() => setOpen(o => !o)} title={target.disabled ? target.reason : undefined}>
          <Icon name="whatsapp" size={14} />Écrire sur WhatsApp
        </button>
        {children}
      </div>
      {target.disabled && <p className="text-xs text-tx3">{target.reason}</p>}

      {open && !target.disabled && (
        <div className="card2 p-3.5 space-y-3">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
            <span className="font-mono text-sm text-white tabular-nums">{fmtPhone(target.number)}</span>
            <span className={`badge ${target.published ? 'bg-green/15 text-green' : 'bg-amber/15 text-amber'}`}>{target.label}</span>
            {target.who && <span className="text-xs text-tx2">{target.who}</span>}
            {target.published && target.source && <span className="text-xs text-tx3">Source : {target.source}</span>}
          </div>
          <label className="flex flex-col gap-1.5">
            <span className="label">Message prérempli</span>
            <textarea className="input h-32 resize-y" maxLength={1000} value={text} onChange={e => setText(e.target.value)} />
            <span className={`text-xs ${words > 60 ? 'text-amber' : 'text-tx3'}`}>
              {words} mot{words > 1 ? 's' : ''}{words > 60 ? ' : au-delà de 60 mots, un message WhatsApp paraît insistant.' : ' · relis-le avant de l’envoyer.'}
            </span>
          </label>
          {error && <Alert tone="error">{error}</Alert>}
          {done ? (
            <Alert tone="success">Message noté dans l’historique{['discovered', 'qualified'].includes(p.status) ? ', fiche passée en Contacté' : ''}.</Alert>
          ) : (
            <div className="flex flex-col sm:flex-row gap-2">
              <a href={link || undefined} target="_blank" rel="noopener noreferrer"
                className={`btn-blue btn-sm min-h-[40px] ${!text.trim() ? 'pointer-events-none opacity-40' : ''}`}
                onClick={() => { setOpened(true); journal('opened').then(ok => ok && notifyChanged()) }}>
                <Icon name="whatsapp" size={14} />Ouvrir WhatsApp
              </a>
              <button type="button" className={`${opened ? 'btn-white' : 'btn-ghost'} btn-sm min-h-[40px]`} onClick={markSent} disabled={busy}>
                {busy ? 'Enregistrement…' : 'Message WhatsApp envoyé'}
              </button>
            </div>
          )}
          <p className="text-xs text-tx3 leading-relaxed">
            {!target.published && <span className="text-amber">Numéro mobile repéré, sa présence sur WhatsApp n’est pas vérifiée. </span>}
            {WARN[kind]}
          </p>
        </div>
      )}
    </div>
  )
}

/** Tâche créée par une étape WhatsApp d'une séquence : ouvrir le lien prérempli, puis noter l'envoi (la tâche est alors faite). */
export function WhatsAppTaskLink({ task }) {
  const [opened, setOpened] = useState(false)
  const [busy, setBusy]     = useState(false)
  const [error, setError]   = useState('')
  if (!/^https:\/\/wa\.me\/\d+/.test(task.link || '')) return null
  const kind = task.brand_id ? 'brand' : 'creator'
  const pid = task.brand_id || task.creator_id
  const url = new URL(task.link)
  const number = `+${url.pathname.slice(1)}`
  const text = url.searchParams.get('text') || ''

  async function call(action) {
    setError('')
    try {
      await api.whatsapp(kind, pid, { action, number, text: action === 'sent' ? text : undefined, task_id: action === 'sent' ? task.id : undefined })
      return true
    } catch (e) {
      setError(e.message)
      return false
    }
  }

  return (
    <span className="flex flex-wrap items-center gap-2">
      <a href={task.link} target="_blank" rel="noopener noreferrer" className="btn-ghost btn-sm min-h-[40px] sm:min-h-0"
        onClick={() => { setOpened(true); call('opened') }}>
        <Icon name="whatsapp" size={13} />Ouvrir WhatsApp
      </a>
      <button type="button" className={`${opened ? 'btn-white' : 'btn-ghost'} btn-sm min-h-[40px] sm:min-h-0`} disabled={busy}
        onClick={async () => { setBusy(true); if (await call('sent')) notifyChanged(); setBusy(false) }}>
        {busy ? 'Enregistrement…' : 'Message envoyé'}
      </button>
      {error && <span className="basis-full text-xs text-red" role="alert">{error}</span>}
    </span>
  )
}
