import { fmtInt } from '../ui'

/** Éléments partagés par la liste du journal d'erreurs et la page de détail d'une erreur. */
export const LEVEL = {
  error:   { label: 'Erreur', cls: 'bg-red/15 text-red', dot: 'bg-red' },
  warning: { label: 'Avertissement', short: 'Avert.', cls: 'bg-amber/15 text-amber', dot: 'bg-amber' },
}
export const SOURCE = { robot: 'Robot', api: 'API' }

export function LevelBadge({ level, short = false }) {
  const l = LEVEL[level] || LEVEL.error
  return <span className={`badge ${l.cls}`}>{short && l.short ? l.short : l.label}</span>
}

// Contexte enregistré avec l'erreur : libellés en français ; null = déjà montré ailleurs sur la page
export const CONTEXT_LABELS = {
  prospect_kind: 'Type de fiche', prospect_id: 'Fiche (identifiant)', sequence_id: 'Séquence (identifiant)',
  prospect_sequence_id: 'Inscription à la séquence', step: 'Étape de la séquence', mail_account: 'Boîte mail',
  mail_account_id: 'Boîte mail (identifiant)', unipile_account: 'Compte Unipile', account_name: 'Nom du compte',
  provider: 'Réseau', channel: 'Canal', job: 'Tâche', job_started: 'Tâche lancée à', manual: 'Lancée à la main',
  duration_s: 'Durée avant l’erreur', duration_ms: 'Durée de la requête', search_id: 'Recherche (identifiant)',
  target: 'Recherche de', domaine: 'Domaine', message_id: 'Message (identifiant)', route: 'Route', method: 'Méthode',
  path: 'Adresse appelée', params: 'Paramètres (noms seuls)', path_params: 'Paramètres de l’adresse', client: 'Appareil',
  page: 'Page du CRM', request_id: 'Numéro de requête', state: 'État', contract_id: 'Contrat (identifiant)',
  contract_mail_id: 'Email de contrat', unipile_event: 'Événement Unipile', event_kind: 'Type d’événement',
  paused_minutes: 'Pause (minutes)', demo: 'Mode démo', logger: 'Module', where: 'Ligne du message',
  http: null,
}
const KIND = { brand: 'Marque', creator: 'Créateur' }
const CHANNEL = { linkedin: 'LinkedIn', instagram_dm: 'DM Instagram', tiktok_dm: 'DM TikTok', whatsapp: 'WhatsApp', email: 'Email' }

export function contextValue(k, v) {
  if (v === true) return 'Oui'
  if (v === false) return 'Non'
  if (Array.isArray(v)) return v.join(', ')
  if (k === 'duration_s') return `${Number(v).toLocaleString('fr-FR')} s`
  if (k === 'duration_ms') return `${fmtInt(v)} ms`
  if (k === 'prospect_kind' || k === 'target') return KIND[v] || v
  if (k === 'channel') return CHANNEL[v] || v
  if (k === 'job_started') return fmtTime(v, true)
  if (v && typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

export function contextRows(ctx) {
  return Object.entries(ctx || {}).filter(([k]) => CONTEXT_LABELS[k] !== null)
    .map(([k, v]) => [k, CONTEXT_LABELS[k] || k, contextValue(k, v)])
}

/** 14:03:27 (ou « 4 déc. 14:03:27 » avec la date). */
export function fmtTime(iso, withDate = false) {
  if (!iso) return ''
  const d = new Date(iso)
  const t = d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  return withDate ? `${d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' })} ${t}` : t
}

/** 3 h 12 min, 2 j 4 h… */
export function fmtDuration(seconds) {
  if (seconds == null) return ''
  const s = Math.max(0, Math.round(seconds))
  if (s < 60) return `${s} s`
  const m = Math.floor(s / 60), h = Math.floor(m / 60), d = Math.floor(h / 24)
  if (d) return `${d} j${h % 24 ? ` ${h % 24} h` : ''}`
  if (h) return `${h} h${m % 60 ? ` ${m % 60} min` : ''}`
  return `${m} min`
}
