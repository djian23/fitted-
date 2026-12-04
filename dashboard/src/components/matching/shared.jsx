import { useProspect } from '../prospect-context'
import { domainLabel } from '../../lib/domains'
import { fmtNum, fmtPct, prospectName } from '../ui'
import { isTiktokOnly, tiktokUrl } from '../../lib/tiktok.js'

/* Étapes d'un match enregistré, dans l'ordre du suivi. « Refusé » est à part. */
export const STAGES = [
  ['proposed', 'Proposé'],
  ['accepted', 'Accepté'],
  ['live', 'En cours'],
  ['done', 'Terminé'],
]
export const STAGE = {
  proposed: { label: 'Proposé',  cls: 'bg-blue/15 text-blue-t' },
  accepted: { label: 'Accepté',  cls: 'bg-green/15 text-green' },
  live:     { label: 'En cours', cls: 'bg-green/25 text-green' },
  done:     { label: 'Terminé',  cls: 'bg-white/8 text-tx2' },
  declined: { label: 'Refusé',   cls: 'bg-red/15 text-red' },
}
export const stageLabel = (s) => STAGE[s]?.label || s || '—'

export function StageBadge({ status }) {
  const s = STAGE[status] || { label: status || '—', cls: 'bg-white/5 text-tx3' }
  return <span className={`badge ${s.cls}`}>{s.label}</span>
}

export const KIND_LABEL = { brand: 'marque', creator: 'créateur' }
export const otherKind = (kind) => (kind === 'brand' ? 'creator' : 'brand')
export const emailOf = (kind, p) => (kind === 'brand' ? p.email_decideur || p.email_contact : p.email) || ''
export const domainOf = (kind, p) => (kind === 'brand' ? p.secteur : p.niche)

/** Score de compatibilité sur 100, en anneau bleu. */
export function ScoreRing({ score = 0, size = 60 }) {
  const stroke = size >= 56 ? 5 : 4
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const v = Math.max(0, Math.min(100, Number(score) || 0))
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }} role="img" aria-label={`Compatibilité ${v} sur 100`} title={`Compatibilité ${v}/100`}>
      <svg width={size} height={size} className="-rotate-90" aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} className="stroke-white/10" />
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth={stroke} strokeLinecap="round"
          className="stroke-blue" strokeDasharray={c} strokeDashoffset={c * (1 - v / 100)} />
      </svg>
      <span className={`absolute inset-0 grid place-items-center font-mono font-bold text-white tabular-nums ${size >= 56 ? 'text-lg' : 'text-sm'}`}>{v}</span>
    </div>
  )
}

/** Raisons du score, en puces. */
export function Reasons({ items }) {
  if (!items?.length) return <p className="text-xs text-tx3">Peu de points communs repérés pour l’instant.</p>
  return (
    <ul className="flex flex-wrap gap-1.5" aria-label="Pourquoi ce match">
      {items.map(r => (
        <li key={r} className="chip">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" className="text-blue-l shrink-0" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>
          {r}
        </li>
      ))}
    </ul>
  )
}

/** Nom d'un prospect : un clic ouvre sa fiche. */
export function NameLink({ kind, p, className = 'text-base font-extrabold text-white' }) {
  const { open } = useProspect()
  return (
    <button type="button" onClick={() => open(kind, p.id)} title="Ouvrir la fiche"
      className={`text-left min-w-0 max-w-full truncate tracking-tight underline-offset-4 hover:underline hover:text-blue-t ${className}`}>
      {prospectName(kind, p)}
    </button>
  )
}

const Stat = ({ label, value }) => (
  <div className="min-w-0">
    <p className="font-mono text-[11px] uppercase tracking-wider text-tx3 truncate">{label}</p>
    <p className="font-mono text-sm text-white tabular-nums truncate">{value}</p>
  </div>
)

const ExtLink = ({ href, children }) => (
  <a href={href} target="_blank" rel="noreferrer" className="chip hover:text-white hover:border-white/30 max-w-full">
    <span className="truncate">{children}</span>
    <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="shrink-0" aria-hidden="true"><path d="M7 17 17 7M8 7h9v9"/></svg>
  </a>
)

/** Sous-titre court : nom, domaine, ville. */
export function ProfileLine({ kind, p }) {
  const parts = [
    kind === 'creator' ? p.nom : (p.prenom_decideur ? `Contact : ${[p.prenom_decideur, p.nom_decideur].filter(Boolean).join(' ')}` : null),
    domainOf(kind, p) ? domainLabel(domainOf(kind, p)) : 'Domaine à renseigner',
    p.ville,
  ].filter(Boolean)
  return <p className="text-sm text-tx2 truncate">{parts.join(' · ')}</p>
}

/** Infos clés d'un profil : chiffres pour un créateur, site et signaux pour une marque. */
export function ProfileFacts({ kind, p }) {
  if (kind === 'creator') {
    const partners = (p.marques_partenaires || []).slice(0, 3)
    const tiktokOnly = isTiktokOnly(p)
    return (
      <div className="space-y-2.5">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-2.5">
          {tiktokOnly ? <>
            <Stat label="Abonnés TikTok" value={fmtNum(p.tiktok_followers)} />
            <Stat label="Engagement TikTok" value={fmtPct(p.tiktok_engagement)} />
            <Stat label="Vues / vidéo" value={fmtNum(p.tiktok_avg_views)} />
          </> : <>
            <Stat label="Abonnés" value={fmtNum(p.followers)} />
            <Stat label="Engagement" value={fmtPct(p.engagement_rate)} />
            <Stat label="Vues / vidéo" value={fmtNum(p.avg_views)} />
          </>}
          <Stat label="Partenariats" value={p.partenariats_count ?? '—'} />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {p.instagram_handle && <ExtLink href={`https://instagram.com/${p.instagram_handle}`}>Instagram</ExtLink>}
          {p.tiktok_handle && <ExtLink href={tiktokUrl(p)}>TikTok{!tiktokOnly && p.tiktok_followers ? ` · ${fmtNum(p.tiktok_followers)}` : ''}</ExtLink>}
          {partners.length > 0 && <span className="chip max-w-full"><span className="truncate">A travaillé avec {partners.map(m => `@${m}`).join(', ')}</span></span>}
          {p.est_verifie && <span className="chip">Compte vérifié</span>}
        </div>
      </div>
    )
  }
  const signals = [
    p.est_ecommerce && 'Vend en ligne',
    p.a_pub_meta && 'Fait de la pub Instagram',
    p.instagram_followers ? `${fmtNum(p.instagram_followers)} abonnés Instagram` : null,
    p.note_google ? `Note Google ${String(p.note_google).replace('.', ',')}${p.avis_google ? ` (${p.avis_google} avis)` : ''}` : null,
  ].filter(Boolean)
  return (
    <div className="flex flex-wrap gap-1.5">
      {p.domaine && <ExtLink href={`https://${p.domaine}`}>{p.domaine}</ExtLink>}
      {p.instagram_handle && <ExtLink href={`https://instagram.com/${p.instagram_handle}`}>@{p.instagram_handle}</ExtLink>}
      {signals.map(s => <span key={s} className="chip">{s}</span>)}
      {!p.domaine && !p.instagram_handle && signals.length === 0 && <span className="text-xs text-tx3">Peu d’infos sur cette marque pour l’instant.</span>}
    </div>
  )
}
