// TikTok : source de créateurs (Apify) et contact à la main.
// TikTok n'a pas d'API de messages privés : on ouvre le profil, on copie un message court prérempli,
// l'humain l'envoie depuis l'appli puis clique « Message TikTok envoyé » (même logique que WhatsApp).
import { render, variablesOf } from './templates.js'

/** Compte principal d'un créateur : « @lea » (Instagram) ou « @lea · TikTok » (créateur TikTok sans Instagram).
 *  Copie : worker/database.py et api/crm.py (creator_label). */
export function creatorLabel(p) {
  if (!p) return 'le créateur'
  if (p.instagram_handle) return `@${p.instagram_handle}`
  if (p.tiktok_handle) return `@${p.tiktok_handle} · TikTok`
  return 'le créateur'
}

/** 'instagram' | 'tiktok' | 'both' | null */
export function platformOf(p) {
  const ig = Boolean(p?.instagram_handle), tt = Boolean(p?.tiktok_handle)
  return ig && tt ? 'both' : ig ? 'instagram' : tt ? 'tiktok' : null
}

export const isTiktokOnly = (p) => platformOf(p) === 'tiktok'

export function tiktokUrl(p) {
  const h = String(p?.tiktok_handle || '').trim().replace(/^@+/, '')
  if (!h) return null
  const url = String(p?.tiktok_url || '')
  return /^https:\/\/(www\.)?tiktok\.com\//.test(url) ? url : `https://www.tiktok.com/@${h}`
}

/** Filtre « Plateforme » de la liste des créateurs (paramètre plateforme de l'API). */
export const PLATFORMS = [
  { value: '', label: 'Toutes les plateformes' },
  { value: 'instagram', label: 'Instagram' },
  { value: 'tiktok', label: 'TikTok' },
  { value: 'both', label: 'Instagram et TikTok' },
  { value: 'tiktok_only', label: 'TikTok seulement' },
]

/** Explication affichée partout où le chiffre apparaît (même formule que worker/sources/tiktok.py). */
export const ENGAGEMENT_FORMULA = 'Engagement TikTok : médiane, sur les 8 dernières vidéos, de (j’aime + commentaires + partages) ÷ vues. '
  + 'Rapporté aux vues et non aux abonnés, car sur TikTok la plupart des vues viennent du fil « Pour toi ».'

export const fmtPct = (v) => (v == null || v === '' ? '—' : `${Number(v).toFixed(1).replace('.', ',')} %`)

// Message court, tutoiement, sans lien (TikTok masque souvent les liens envoyés par un inconnu).
export const TIKTOK_TEMPLATE = 'Salut {prenom} ! {accroche}. Chez Fitted, on met en relation des créateurs comme toi avec des marques {domaine} françaises, pour des collabs rémunérées. C’est gratuit et tu choisis. Ça te dit que je t’en dise plus ?'

/** Message TikTok personnalisé (accroche de l'IA ou par règles, comme les séquences). */
export const tiktokText = (p) => render(TIKTOK_TEMPLATE, variablesOf('creator', p))
