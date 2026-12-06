// Domaines de prospection. Mêmes identifiants, libellés, groupes et ordre que worker/domains.py :
// toute modification se fait dans les deux fichiers (les identifiants sont enregistrés en base, on ne les renomme pas).

// Groupes, dans l'ordre d'affichage
const G = [
  'Mode & accessoires', 'Beauté & bien-être', 'Santé & médical', 'Alimentation & restauration', 'Maison & quotidien',
  'Famille & animaux', 'Sport & loisirs', 'Voyage & sorties', 'Tech & services', 'Engagé & local',
]

// Secteurs où l'influence est encadrée ou interdite en France : rappel affiché quand le domaine est choisi
const CADRE = 'Vérifie le cadre légal avant de proposer une collaboration.'
const LOI_INFLUENCE = 'la loi du 9 juin 2023 sur l’influence commerciale'
const W = {
  enfants: `Secteur sensible : l’image des enfants sur les réseaux est encadrée (loi du 19 octobre 2020), et la publicité pour les laits infantiles est interdite. ${CADRE}`,
  animaux: `Secteur encadré : la vente d’animaux en ligne est réglementée et ${LOI_INFLUENCE} interdit de promouvoir les animaux non domestiques. ${CADRE}`,
  jeux: `Public jeune : ${LOI_INFLUENCE} interdit de promouvoir les jeux d’argent auprès des mineurs ; vérifie l’âge de l’audience du créateur. ${CADRE}`,
  formation: `Secteur encadré : le démarchage pour le CPF est interdit, et ${LOI_INFLUENCE} encadre la promotion de certaines formations et conseils. ${CADRE}`,
  ecologie: `Attention aux allégations environnementales : « neutre en carbone », « écologique »… sont encadrées par la loi Climat et résilience. ${CADRE}`,
  sante: `Secteur encadré : la publicité des professionnels de santé est réglementée, et ${LOI_INFLUENCE} interdit aux influenceurs de promouvoir la médecine et la chirurgie esthétiques. ${CADRE}`,
  soignants: `Secteur sensible : la publicité des professionnels de santé est réglementée. ${CADRE}`,
  pharmacie: `Secteur encadré : la publicité pour les médicaments et les produits de santé est réglementée, et les allégations de santé sont contrôlées. ${CADRE}`,
  dispositifs: `Secteur encadré : la publicité pour les dispositifs médicaux (appareils auditifs, orthopédie…) et celle des professionnels de santé sont réglementées. ${CADRE}`,
  esthetique: `Attention aux actes à visée esthétique : ${LOI_INFLUENCE} interdit aux influenceurs de promouvoir la médecine et la chirurgie esthétiques. ${CADRE}`,
  complements: `Secteur encadré : les allégations de santé sur les compléments alimentaires et les produits minceur sont strictement réglementées. ${CADRE}`,
  alcool: `Secteur encadré : la publicité pour l’alcool est strictement limitée par la loi Evin, y compris sur les réseaux sociaux. ${CADRE}`,
  finance: `Secteur encadré : ${LOI_INFLUENCE} interdit ou encadre la promotion de certains produits financiers, dont les crypto-actifs. ${CADRE}`,
}

export const DOMAINS = [
  // Mode & accessoires
  { slug: 'mode',             label: 'Mode', group: G[0] },
  { slug: 'modehomme',        label: 'Mode homme', group: G[0] },
  { slug: 'chaussures',       label: 'Chaussures & sneakers', group: G[0] },
  { slug: 'maroquinerie',     label: 'Maroquinerie & sacs', group: G[0] },
  { slug: 'lingerie',         label: 'Lingerie & maillots', group: G[0] },
  { slug: 'lunettes',         label: 'Lunettes & optique', group: G[0] },
  { slug: 'bijoux',           label: 'Bijoux', group: G[0] },
  { slug: 'montres',          label: 'Montres', group: G[0] },
  { slug: 'secondemain',      label: 'Seconde main & vintage', group: G[0] },
  { slug: 'luxe',             label: 'Luxe', group: G[0] },
  // Beauté & bien-être
  { slug: 'beaute',           label: 'Beauté', group: G[1] },
  { slug: 'parfums',          label: 'Parfums', group: G[1] },
  { slug: 'coiffure',         label: 'Coiffure & cheveux', group: G[1] },
  { slug: 'ongles',           label: 'Ongles & esthétique', group: G[1], warning: W.esthetique },
  { slug: 'bienetre',         label: 'Bien-être', group: G[1] },
  { slug: 'yoga',             label: 'Yoga & méditation', group: G[1] },
  { slug: 'nutrition',        label: 'Nutrition & compléments', group: G[1], warning: W.complements },
  { slug: 'spa',              label: 'Spa & massages', group: G[1] },
  // Santé & médical
  { slug: 'pharmacie',        label: 'Pharmacie & parapharmacie', group: G[2], warning: W.pharmacie },
  { slug: 'dentaire',         label: 'Dentaire', group: G[2], warning: W.sante },
  { slug: 'audition',         label: 'Audition', group: G[2], warning: W.dispositifs },
  { slug: 'kine',             label: 'Kiné & ostéo', group: G[2], warning: W.soignants },
  { slug: 'cliniques',        label: 'Cliniques & cabinets médicaux', group: G[2], warning: W.sante },
  { slug: 'materielmedical',  label: 'Matériel médical', group: G[2], warning: W.dispositifs },
  { slug: 'santementale',     label: 'Santé mentale & psy', group: G[2], warning: W.soignants },
  // Alimentation & restauration
  { slug: 'food',             label: 'Food', group: G[3] },
  { slug: 'restaurants',      label: 'Restaurants', group: G[3] },
  { slug: 'boulangerie',      label: 'Boulangerie & pâtisserie', group: G[3] },
  { slug: 'epicerie',         label: 'Épicerie fine', group: G[3] },
  { slug: 'cafe',             label: 'Café & thé', group: G[3] },
  { slug: 'vins',             label: 'Vins & spiritueux', group: G[3], warning: W.alcool },
  { slug: 'bio',              label: 'Bio & végétal', group: G[3] },
  { slug: 'traiteur',         label: 'Traiteur', group: G[3] },
  // Maison & quotidien
  { slug: 'lifestyle',        label: 'Lifestyle', group: G[4] },
  { slug: 'maison',           label: 'Maison & déco', group: G[4] },
  { slug: 'mobilier',         label: 'Mobilier', group: G[4] },
  { slug: 'jardin',           label: 'Jardin & plantes', group: G[4] },
  { slug: 'bricolage',        label: 'Bricolage & rénovation', group: G[4] },
  { slug: 'cuisine',          label: 'Cuisine & arts de la table', group: G[4] },
  { slug: 'electromenager',   label: 'Électroménager', group: G[4] },
  // Famille & animaux
  { slug: 'famille',          label: 'Famille & enfants', group: G[5], warning: W.enfants },
  { slug: 'bebe',             label: 'Bébé & puériculture', group: G[5], warning: W.enfants },
  { slug: 'jouets',           label: 'Jouets & jeux', group: G[5], warning: W.enfants },
  { slug: 'animaux',          label: 'Animaux', group: G[5], warning: W.animaux },
  // Sport & loisirs
  { slug: 'sport',            label: 'Sport', group: G[6] },
  { slug: 'fitness',          label: 'Fitness & coaching', group: G[6] },
  { slug: 'outdoor',          label: 'Outdoor & rando', group: G[6] },
  { slug: 'velo',             label: 'Vélo', group: G[6] },
  { slug: 'glisse',           label: 'Sports de glisse', group: G[6] },
  { slug: 'jeuxvideo',        label: 'Jeux vidéo', group: G[6], warning: W.jeux },
  { slug: 'livres',           label: 'Livres & culture', group: G[6] },
  { slug: 'musique',          label: 'Musique', group: G[6] },
  { slug: 'photo',            label: 'Photo & vidéo', group: G[6] },
  { slug: 'loisirscreatifs',  label: 'Loisirs créatifs', group: G[6] },
  // Voyage & sorties
  { slug: 'voyage',           label: 'Voyage', group: G[7] },
  { slug: 'hotels',           label: 'Hôtels & hébergements', group: G[7] },
  { slug: 'evenementiel',     label: 'Événementiel', group: G[7] },
  { slug: 'mariage',          label: 'Mariage', group: G[7] },
  // Tech & services
  { slug: 'tech',             label: 'Tech', group: G[8] },
  { slug: 'applications',     label: 'Applications & logiciels', group: G[8] },
  { slug: 'ecommerce',        label: 'E-commerce', group: G[8] },
  { slug: 'immobilier',       label: 'Immobilier', group: G[8] },
  { slug: 'auto',             label: 'Automobile & moto', group: G[8] },
  { slug: 'finance',          label: 'Finance & assurance', group: G[8], warning: W.finance },
  { slug: 'formation',        label: 'Formation & éducation', group: G[8], warning: W.formation },
  { slug: 'emploi',           label: 'Emploi & RH', group: G[8] },
  { slug: 'b2b',              label: 'Services B2B', group: G[8] },
  // Engagé & local
  { slug: 'ecologie',         label: 'Écologie & zéro déchet', group: G[9], warning: W.ecologie },
  { slug: 'associations',     label: 'Associations & causes', group: G[9] },
  { slug: 'artisans',         label: 'Artisanat & made in France', group: G[9] },
]

// Les mêmes domaines rangés par groupe : [{ name, domains: [{ slug, label, group, warning? }] }]
export const DOMAIN_GROUPS = G.map(name => ({ name, domains: DOMAINS.filter(d => d.group === name) }))

const BY_SLUG = Object.fromEntries(DOMAINS.map(d => [d.slug, d]))
export const domainLabel = (slug) => (slug ? BY_SLUG[slug]?.label || slug : '—')
/** Rappel légal du domaine, ou '' s'il n'y en a pas (domaine libre compris). */
export const domainWarning = (slug) => BY_SLUG[slug]?.warning || ''

/** Texte sans accents ni majuscules, pour chercher « med » et trouver « Médical ». */
export const foldText = (text) => String(text || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()

// Autres mots que l'on tape pour trouver un domaine (filtre rapide uniquement, rien n'est envoyé au serveur)
const SYNONYMS = {
  mode: 'vêtements prêt-à-porter habits textile femme', modehomme: 'vêtements costume masculin', chaussures: 'baskets bottes souliers',
  maroquinerie: 'cuir sac à main bagagerie portefeuille', lingerie: 'sous-vêtements maillot de bain pyjama collants',
  lunettes: 'opticien solaires lentilles', bijoux: 'joaillerie bijouterie bagues colliers accessoires', montres: 'horlogerie',
  secondemain: 'friperie occasion dépôt-vente upcycling', luxe: 'haute couture haut de gamme premium',
  beaute: 'cosmétiques maquillage soins skincare', parfums: 'parfumerie fragrance', coiffure: 'coiffeur barbier capillaire salon',
  ongles: 'manucure onglerie institut de beauté cils épilation esthéticienne', bienetre: 'naturopathie sophrologie relaxation huiles essentielles développement personnel',
  yoga: 'pilates', nutrition: 'diététique protéines minceur vitamines alimentaires', spa: 'hammam thalasso sauna détente',
  pharmacie: 'médicaments dermocosmétique santé', dentaire: 'dentiste orthodontie dents', audition: 'audioprothésiste appareils auditifs oreilles',
  kine: 'kinésithérapie ostéopathe rééducation chiropracteur', cliniques: 'médecin docteur hôpital centre médical médecine chirurgie esthétique santé téléconsultation',
  materielmedical: 'orthopédie dispositifs médicaux maintien à domicile handicap', santementale: 'psychologue thérapie psychothérapie',
  food: 'alimentation alimentaire recettes snacking', restaurants: 'restauration brunch bistrot fast-food', boulangerie: 'gâteaux viennoiseries cake design pain',
  epicerie: 'terroir chocolat confiserie gourmand', cafe: 'torréfacteur coffee shop salon de thé infusion', vins: 'alcool champagne bière cave caviste cocktails',
  bio: 'vegan végétarien vrac naturel', traiteur: 'chef à domicile réception buffet',
  lifestyle: 'concept store cadeaux', maison: 'décoration intérieur linge de maison bougies', mobilier: 'meubles canapé literie design',
  jardin: 'fleuriste fleurs jardinerie paysagiste potager', bricolage: 'travaux outillage peinture cuisiniste', cuisine: 'vaisselle ustensiles couteaux céramique',
  electromenager: 'robot aspirateur cafetière', famille: 'parents maman papa parentalité', bebe: 'grossesse naissance maternité poussette',
  jouets: 'jeux de société peluches montessori', animaux: 'chien chat animalerie croquettes toilettage',
  sport: 'running football course à pied équipement', fitness: 'musculation salle de sport crossfit coach', outdoor: 'randonnée camping montagne escalade trail plein air',
  velo: 'cyclisme vtt trottinette', glisse: 'surf ski snowboard skate kitesurf', jeuxvideo: 'gaming e-sport console streaming',
  livres: 'librairie édition lecture bd manga théâtre', musique: 'instruments concerts guitare label', photo: 'photographe vidéaste caméra studio',
  loisirscreatifs: 'diy couture tricot mercerie poterie dessin', voyage: 'tourisme séjours agence bagages vacances',
  hotels: 'gîte chambre d’hôtes camping location de vacances', evenementiel: 'salons séminaires team building réception soirées',
  mariage: 'wedding planner robe de mariée alliances faire-part', tech: 'high-tech informatique téléphonie smartphone objets connectés domotique',
  applications: 'saas startup appli web numérique', ecommerce: 'boutique en ligne vente en ligne e-shop site marchand marketplace',
  immobilier: 'agence immobilière promoteur logement', auto: 'voiture garage concessionnaire scooter',
  finance: 'banque crypto bourse épargne crédit investissement mutuelle', formation: 'école cours soutien scolaire langues auto-école étudiants',
  emploi: 'recrutement intérim ressources humaines carrière', b2b: 'entreprises conseil agence comptable coworking communication marketing',
  ecologie: 'écoresponsable durable recyclage environnement éthique', associations: 'ong fondation bénévolat dons solidarité caritatif',
  artisans: 'fait main artisan créateurs céramique savonnerie savoir-faire',
}
const words = (text) => ' ' + foldText(text).replace(/[^a-z0-9]+/g, ' ')
const HAYSTACK = Object.fromEntries(DOMAINS.map(d => [d.slug, words(`${d.label} ${d.slug} ${SYNONYMS[d.slug] || ''}`)]))

/**
 * Filtre rapide, insensible aux accents : renvoie DOMAIN_GROUPS réduit aux domaines dont un mot
 * (libellé, groupe ou mot voisin) commence par le texte tapé. Texte vide = toute la liste.
 */
export function searchDomains(query) {
  const q = words(query).trimEnd()
  if (!q.trim()) return DOMAIN_GROUPS
  return DOMAIN_GROUPS
    .map(g => (words(g.name).includes(q) ? g : { ...g, domains: g.domains.filter(d => HAYSTACK[d.slug].includes(q)) }))
    .filter(g => g.domains.length)
}

export const CITIES = ['Paris', 'Lyon', 'Marseille', 'Bordeaux', 'Lille', 'Nantes', 'Toulouse', 'Nice', 'Strasbourg', 'Montpellier', 'Rennes']

// Outils de recherche de marques
export const SOURCES = [
  { id: 'instagram',   label: 'Instagram',             hint: 'Comptes pro : site, email, abonnés', key: 'hiker_api_key' },
  { id: 'google_maps', label: 'Google Maps',           hint: 'Boutiques : site, téléphone, avis',   key: 'outscraper_api_key' },
  { id: 'meta_ads',    label: 'Meta Ad Library',       hint: 'Marques qui font de la pub',          key: 'meta_access_token' },
  { id: 'registre',    label: 'Registre des sociétés', hint: 'Gratuit : SIREN, dirigeant (sans site)', key: null },
  // Par Unipile : clé « virtuelle » vraie quand Unipile est configuré et qu'un compte LinkedIn est connecté
  { id: 'linkedin',    label: 'LinkedIn',              hint: 'Pages entreprise : site, secteur, effectif, et leurs décideurs', key: 'unipile_linkedin' },
]
export const SOURCE_LABELS = {
  instagram: 'Instagram', google_maps: 'Google Maps', meta_ads: 'Meta Ads', registre: 'Registre', linkedin: 'LinkedIn',
  manuel: 'Manuel', formulaire: 'Formulaire', instagram_createurs: 'Instagram', tiktok: 'TikTok', tiktok_createurs: 'TikTok',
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
  { key: '{handle}',   hint: 'Compte Instagram (TikTok pour un créateur TikTok seul)' },
  { key: '{site}',     hint: 'Site web' },
  { key: '{nom}',      hint: 'Nom du contact (marque) ou nom du profil (créateur)' },
  { key: '{abonnes}',  hint: 'Nombre d’abonnés (créateurs)' },
]
