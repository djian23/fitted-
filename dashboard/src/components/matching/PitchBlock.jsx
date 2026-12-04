import { useState } from 'react'
import EmailComposer from '../EmailComposer'
import { useProspect } from '../prospect-context'
import { CopyButton, prospectName } from '../ui'
import { emailOf } from './shared'
import { tiktokUrl } from '../../lib/tiktok.js'

// Affichage seulement : pas de « ? », « : » ou « % » seul en début de ligne, pas de nombre coupé (le texte copié et envoyé reste celui de l'API).
const nbsp = (text) => text.replace(/ ([?!:;%])/g, '\u00A0$1').replace(/(\d) (?=\d{3}\b)/g, '$1\u00A0')

const SIDES = {
  brand:   { title: 'À la marque',  who: 'cette marque' },
  creator: { title: 'Au créateur',  who: 'ce créateur' },
}

/** Un volet : le message proposé pour la marque ou pour le créateur. */
function PitchPanel({ kind, prospect, message }) {
  const { open } = useProspect()
  const [composing, setComposing] = useState(false)
  const [sent, setSent] = useState(false)
  const to = emailOf(kind, prospect)
  const name = prospectName(kind, prospect)

  return (
    <div className="p-4 flex flex-col gap-3 min-w-0 bg-s2">
      <div className="min-w-0">
        <p className="text-sm font-extrabold text-white tracking-tight">{SIDES[kind].title}</p>
        <p className="text-xs text-tx2 truncate">
          <button type="button" className="link" onClick={() => open(kind, prospect.id)}>{name}</button>
          {to && <span className="font-mono text-tx3"> · {to}</span>}
        </p>
      </div>

      <div>
        <p className="label mb-1">Objet</p>
        <p className="text-sm font-semibold text-white break-words">{nbsp(message.subject)}</p>
      </div>
      <div className="flex-1">
        <p className="label mb-1">Message</p>
        <p className="text-sm text-tx leading-relaxed whitespace-pre-wrap break-words">{nbsp(message.body)}</p>
      </div>

      <div className="flex flex-wrap gap-2 pt-1">
        <CopyButton text={`${message.subject}\n\n${message.body}`} label="Copier" className="btn-ghost btn-sm min-h-[40px] sm:min-h-[34px]" />
        <button type="button" className="btn-blue btn-sm min-h-[40px] sm:min-h-[34px]" disabled={!to} onClick={() => setComposing(true)}
          title={to ? `Écrire à ${to}` : `Pas d’adresse email pour ${SIDES[kind].who}`}>
          Envoyer par email
        </button>
      </div>

      {!to && (
        <p className="text-xs text-tx3 leading-relaxed">
          Pas d’adresse email pour {SIDES[kind].who} : l’envoi est désactivé. Copie le message
          {prospect.instagram_handle && <> et envoie-le en <a className="link" href={`https://instagram.com/${prospect.instagram_handle}`} target="_blank" rel="noreferrer">message privé Instagram</a></>}
          {!prospect.instagram_handle && prospect.tiktok_handle && <> et envoie-le en <a className="link" href={tiktokUrl(prospect)} target="_blank" rel="noreferrer">message privé TikTok</a></>}
          , ou <button type="button" className="link" onClick={() => open(kind, prospect.id)}>ajoute une adresse dans sa fiche</button>.
        </p>
      )}
      {sent && <p className="text-xs text-green" role="status">Email en cours d’envoi à {to}.</p>}

      {composing && (
        <EmailComposer
          kind={kind} id={prospect.id} to={to} name={name}
          defaultSubject={message.subject} defaultBody={message.body}
          onClose={() => setComposing(false)} onSent={() => setSent(true)}
        />
      )}
    </div>
  )
}

/** « Quoi dire » : les deux messages proposés pour une paire marque ↔ créateur. */
export default function PitchBlock({ brand, creator, pitch, defaultOpen = false }) {
  const [open, setOpen] = useState(defaultOpen)
  if (!pitch?.brand || !pitch?.creator) return null
  return (
    <div className="rounded-r border border-white/10 overflow-hidden bg-s2">
      <button type="button" onClick={() => setOpen(o => !o)} aria-expanded={open}
        className="w-full flex items-center justify-between gap-3 px-4 min-h-[48px] text-left hover:bg-white/[0.03] transition-colors">
        <span className="flex items-center gap-2 min-w-0">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="text-blue-l shrink-0" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z"/></svg>
          <span className="text-sm font-bold text-white">Quoi dire</span>
          <span className="text-xs text-tx3 truncate hidden min-[420px]:inline">à la marque et au créateur</span>
        </span>
        <span className="flex items-center gap-1.5 text-xs font-semibold text-tx2 shrink-0">
          {open ? 'Masquer' : 'Voir les messages'}
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={`transition-transform ${open ? 'rotate-180' : ''}`} aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>
        </span>
      </button>
      {open && (
        <div className="grid md:grid-cols-2 gap-px bg-white/10 border-t border-white/10">
          <PitchPanel kind="brand" prospect={brand} message={pitch.brand} />
          <PitchPanel kind="creator" prospect={creator} message={pitch.creator} />
        </div>
      )}
    </div>
  )
}
