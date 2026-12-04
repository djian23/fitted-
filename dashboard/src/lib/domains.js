// Mêmes identifiants que worker/domains.py
export const DOMAINS = [
  { slug: 'mode',      label: 'Mode' },
  { slug: 'beaute',    label: 'Beauté' },
  { slug: 'bijoux',    label: 'Bijoux & accessoires' },
  { slug: 'lifestyle', label: 'Lifestyle' },
  { slug: 'food',      label: 'Food' },
  { slug: 'sport',     label: 'Sport & fitness' },
  { slug: 'maison',    label: 'Maison & déco' },
  { slug: 'bienetre',  label: 'Bien-être' },
  { slug: 'voyage',    label: 'Voyage' },
  { slug: 'famille',   label: 'Famille & enfants' },
  { slug: 'tech',      label: 'Tech' },
  { slug: 'animaux',   label: 'Animaux' },
]

const LABELS = Object.fromEntries(DOMAINS.map(d => [d.slug, d.label]))
export const domainLabel = (slug) => (slug ? LABELS[slug] || slug : '—')

export const CITIES = ['Paris', 'Lyon', 'Marseille', 'Bordeaux', 'Lille', 'Nantes', 'Toulouse', 'Nice', 'Strasbourg', 'Montpellier', 'Rennes']

// Outils de recherche de marques
export const SOURCES = [
  { id: 'instagram',   label: 'Instagram',             hint: 'Comptes pro : site, email, abonnés', key: 'hiker_api_key' },
  { id: 'google_maps', label: 'Google Maps',           hint: 'Boutiques : site, téléphone, avis',   key: 'outscraper_api_key' },
  { id: 'meta_ads',    label: 'Meta Ad Library',       hint: 'Marques qui font de la pub',          key: 'meta_access_token' },
  { id: 'registre',    label: 'Registre des sociétés', hint: 'Gratuit : SIREN, dirigeant (sans site)', key: null },
]
export const SOURCE_LABELS = {
  instagram: 'Instagram', google_maps: 'Google Maps', meta_ads: 'Meta Ads', registre: 'Registre',
  manuel: 'Manuel', instagram_createurs: 'Instagram',
}

// Tailles de créateurs (le site Fitted cible 5 000 – 100 000 abonnés)
export const SIZES = [
  { id: 'micro', label: 'Micro · 5k–100k',  min: 5000,  max: 100000 },
  { id: 'nano',  label: 'Nano · 1k–10k',    min: 1000,  max: 10000 },
  { id: 'petit', label: '10k–50k',          min: 10000, max: 50000 },
  { id: 'moyen', label: '50k–100k',         min: 50000, max: 100000 },
  { id: 'macro', label: 'Macro · 100k–500k', min: 100000, max: 500000 },
]

export const BRAND_STATUSES   = ['discovered', 'qualified', 'contacted', 'replied', 'meeting', 'signed', 'lost']
export const CREATOR_STATUSES = ['discovered', 'qualified', 'contacted', 'replied', 'registered', 'lost']
export const statusesOf = (kind) => (kind === 'brand' ? BRAND_STATUSES : CREATOR_STATUSES)
export const CLIENT_STATUS = { brand: 'signed', creator: 'registered' }

// Variables utilisables dans les messages de séquence
export const VARIABLES = [
  { key: '{prenom}',   hint: 'Prénom du contact' },
  { key: '{marque}',   hint: 'Nom de la marque' },
  { key: '{accroche}', hint: 'Phrase d’ouverture propre à chaque prospect' },
  { key: '{domaine}',  hint: 'Domaine (mode, beauté…)' },
  { key: '{ville}',    hint: 'Ville' },
  { key: '{handle}',   hint: 'Compte Instagram' },
  { key: '{site}',     hint: 'Site web' },
  { key: '{nom}',      hint: 'Nom du contact (marque) ou nom du profil (créateur)' },
  { key: '{abonnes}',  hint: 'Nombre d’abonnés (créateurs)' },
]
