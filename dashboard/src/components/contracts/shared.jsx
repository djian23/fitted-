// Éléments communs à la page Contrats et à la page publique de signature.

export const CONTRACT_STATUS = {
  draft:     { label: 'Brouillon',  cls: 'bg-white/8 text-tx2' },
  sent:      { label: 'En attente', cls: 'bg-amber/15 text-amber' },
  signed:    { label: 'Signé',      cls: 'bg-green/20 text-green' },
  declined:  { label: 'Refusé',     cls: 'bg-red/15 text-red' },
  cancelled: { label: 'Annulé',     cls: 'bg-white/5 text-tx3' },
  expired:   { label: 'Expiré',     cls: 'bg-white/5 text-tx3' },
}

export function ContractBadge({ status }) {
  const s = CONTRACT_STATUS[status] || { label: status, cls: 'bg-white/5 text-tx3' }
  return <span className={`badge ${s.cls}`}>{s.label}</span>
}

export const ROLE = { fitted: 'Fitted', marque: 'Marque', createur: 'Créateur' }
export const KIND = { marque: 'Marque × Fitted', tripartite: 'Collaboration tripartite', createur: 'Charte créateur' }

/** « 1/2 signés » avec une barre. */
export function Progress({ signed = 0, total = 0, className = '' }) {
  const pct = total ? Math.round((signed / total) * 100) : 0
  return (
    <span className={`inline-flex items-center gap-2 ${className}`} title={`${signed} signature${signed > 1 ? 's' : ''} sur ${total}`}>
      <span className="w-14 h-1.5 rounded-full bg-white/10 overflow-hidden">
        <span className={`block h-full rounded-full ${signed === total && total ? 'bg-green' : 'bg-blue'}`} style={{ width: `${pct}%` }} />
      </span>
      <span className="font-mono text-xs tabular-nums text-tx2 whitespace-nowrap">{signed}/{total} signé{signed > 1 ? 's' : ''}</span>
    </span>
  )
}

/** Mise en forme du texte du contrat (HTML produit par renderContract ou par l'API, déjà échappé). */
export const DOC_CLS =
  'text-[15px] leading-relaxed text-tx break-words ' +
  '[&_h1]:text-xl sm:[&_h1]:text-2xl [&_h1]:font-extrabold [&_h1]:text-white [&_h1]:tracking-tight [&_h1]:leading-tight [&_h1]:mb-4 ' +
  '[&_h2]:text-base [&_h2]:font-bold [&_h2]:text-white [&_h2]:mt-6 [&_h2]:mb-2 ' +
  '[&_h3]:text-sm [&_h3]:font-bold [&_h3]:text-white [&_h3]:mt-4 [&_h3]:mb-1 ' +
  '[&_p]:mb-3 [&_ul]:mb-3 [&_ul]:pl-5 [&_ul]:list-disc [&_li]:my-1 [&_strong]:text-white [&_strong]:font-bold ' +
  '[&_mark]:bg-amber/20 [&_mark]:text-amber [&_mark]:rounded [&_mark]:px-1 [&_mark]:font-mono [&_mark]:text-[12px]'

export function LegalNote({ className = '' }) {
  return (
    <p className={`text-xs text-tx3 ${className}`}>
      Signature électronique simple (règlement eIDAS, articles 1366 et 1367 du Code civil), avec code par email, horodatage,
      adresse IP et empreinte du document. Modèle à faire valider par un avocat avant usage.
    </p>
  )
}

export function fmtDateTime(iso) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('fr-FR', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}
