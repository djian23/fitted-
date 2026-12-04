// Modèles de séquences prêts à l'emploi + aperçu des messages côté navigateur.
// L'aperçu imite le worker : worker/textutils.py (render) et worker/outreach/sequences.py
// (accroche, variables, pied de message). Si le worker change, mettre ce fichier à jour.
import { DOMAINS, DOMAIN_GROUPS, VARIABLES, domainLabel } from './domains'

/* ───────── Règles d'envoi réelles (worker/scheduler.py, worker/config.py) ───────── */
export const SEND_RULES = {
  jours: 'du lundi au vendredi',
  debut: 9,            // premier créneau 9 h 00
  fin: 18,             // dernier créneau 17 h 45
  toutesLes: 15,       // minutes entre deux créneaux
  emailsParJour: 40,   // valeur par défaut, remplacée par Réglages → Email
  dmParJour: 20,
  inscritsParCreneau: 200,
}
export const MAX_STEPS = 8
export const DEFAULT_DELAY = 3   // le worker applique 3 jours si le délai d'une relance vaut 0

/* ───────── Pied ajouté par le worker à chaque email de séquence (copie de sequences.py) ─────────
   Origine des coordonnées (recommandation CNIL) puis opposition : vouvoiement pour les marques,
   tutoiement pour les créateurs. Formules stables : la lecture des réponses les retire avant de classer. */
export const OPT_OUT = 'Si vous ne souhaitez plus recevoir de messages de Fitted, répondez simplement STOP.'
export const OPT_OUT_CREATOR = 'Si tu ne veux plus recevoir de messages de Fitted, réponds simplement STOP.'
export const ORIGIN = {
  brand: 'Votre adresse professionnelle a été trouvée ou déduite à partir de sources publiques (site, réseaux sociaux, registre des entreprises).',
  creator: 'Tes coordonnées proviennent de ton profil public ou de ton site.',
}
/** Pied d'un email de séquence pour une cible ('brand' | 'creator'). */
export const footerFor = (kind) => (kind === 'creator'
  ? `${ORIGIN.creator}\n${OPT_OUT_CREATOR}` : `${ORIGIN.brand}\n${OPT_OUT}`)

/* ───────── Variables ───────── */
const HINTS = {
  '{accroche}': {
    brand: 'Phrase d’ouverture écrite pour chaque marque à partir du meilleur fait de sa fiche : créateurs qui la citent, publicités, signal repéré sur son site, boutique en ligne, Instagram ou ville. L’accroche rédigée par l’IA passe avant.',
    creator: 'Phrase d’ouverture écrite pour chaque créateur à partir du meilleur fait de sa fiche : collaboration repérée, engagement, rythme de publication, Reels, hashtag ou ville. L’accroche rédigée par l’IA passe avant.',
  },
  '{prenom}': {
    brand: 'Prénom du contact. Vide s’il n’est pas connu : « Bonjour {prenom}, » devient « Bonjour, ».',
    creator: 'Prénom lu dans le nom du profil. Vide s’il n’est pas lisible : « Salut {prenom}, » devient « Salut, ».',
  },
  '{nom}':     { brand: 'Nom de famille du contact, s’il est connu.', creator: 'Nom affiché sur le profil Instagram.' },
  '{marque}':  { brand: 'Nom de la marque.', creator: null },
  '{domaine}': { brand: 'Domaine de la marque, en minuscules (mode, beauté…). Vide si inconnu : « créateurs {domaine} vérifiés » devient « créateurs vérifiés ».', creator: 'Domaine du créateur, en minuscules (mode, beauté…).' },
  '{ville}':   { brand: 'Ville de la marque, si elle est connue. Souvent vide : évite « à {ville} » dans une phrase.', creator: 'Ville du créateur, si elle est connue. Souvent vide : évite « à {ville} » dans une phrase.' },
  '{handle}':  { brand: 'Compte Instagram de la marque, avec le @.', creator: 'Compte Instagram du créateur, avec le @.' },
  '{site}':    { brand: 'Site web de la marque (ex. marque.fr).', creator: 'Site web indiqué sur le profil.' },
  '{abonnes}': { brand: null, creator: 'Nombre d’abonnés (ex. 18 400). Vide s’il n’est pas connu : évite « {abonnes} abonnés » dans une phrase.' },
  '{lien_formulaire}': {
    brand: 'Lien personnel vers le questionnaire de qualification par défaut (page Formulaires), créé à l’envoi : la marque répond en 2 minutes, la fiche se complète et un lead chaud crée une tâche.',
    creator: 'Lien personnel vers le formulaire d’inscription créateur par défaut (page Formulaires), créé à l’envoi et pré-rempli avec ce que la fiche connaît déjà.',
  },
}
const ORDER = ['{accroche}', '{prenom}', '{marque}', '{domaine}', '{ville}', '{handle}', '{site}', '{nom}', '{abonnes}', '{lien_formulaire}']

/** Variables utilisables pour une cible ('brand' | 'creator'), {accroche} en premier. */
export function variablesFor(target) {
  const keys = [...new Set([...ORDER, ...VARIABLES.map(v => v.key)])]
  return keys
    .map(key => ({ key, name: key.slice(1, -1), hint: HINTS[key] ? HINTS[key][target] : VARIABLES.find(v => v.key === key)?.hint }))
    .filter(v => v.hint)
}

/** Variables écrites dans un texte mais qui ne donneront rien à l'envoi. */
export function variableIssues(text, target) {
  const known = new Set(variablesFor(target).map(v => v.key))
  const everywhere = new Set(ORDER)
  const issues = []
  for (const token of new Set((text || '').match(/\{[^{}\n]*\}/g) || [])) {
    if (known.has(token)) continue
    if (everywhere.has(token)) issues.push(`${token} est toujours vide pour ${target === 'brand' ? 'les marques' : 'les créateurs'}`)
    else if (/^\{[a-z_]+\}$/.test(token)) issues.push(`${token} n’existe pas : elle sera retirée du message`)
    else issues.push(`${token} n’est pas une variable : ce texte partira tel quel`)
  }
  return issues
}

/* ───────── Rendu (copie de worker/textutils.render) ───────── */
const A = '\u0001', B = '\u0002'   // repères autour des valeurs insérées, pour les surligner dans l'aperçu

export function render(template, vars, mark = false) {
  let out = template || ''
  for (const [k, v] of Object.entries(vars)) {
    const val = String(v || '').trim()
    out = out.split(`{${k}}`).join(mark && val ? A + val + B : val)
  }
  return out
    .replace(/\{[a-z_]+\}/g, '')
    .replace(/[ \t]+([,.])/g, '$1')
    .replace(/[ \t]{2,}/g, ' ')
    .trim()
}

/** Même rendu, découpé en morceaux [{ text, filled }] : filled = texte venu d'une variable. */
export function renderParts(template, vars) {
  return render(template, vars, true).split(A).flatMap((chunk, i) => {
    if (i === 0) return [{ text: chunk, filled: false }]
    const [value, rest = ''] = chunk.split(B)
    return [{ text: value, filled: true }, { text: rest, filled: false }]
  }).filter(p => p.text)
}

export const countWords = (text) => (text.trim().match(/\S+/g) || []).filter(w => /[\p{L}\p{N}]/u.test(w)).length

/* ───────── Accroche et variables (copie exacte de worker/outreach/sequences.py) ───────── */
const BRAND_SIGNALS = [
  [/\b(programme ambassad|devenir ambassad)/, 'propose un programme ambassadeur'],
  [/\b(collab|ugc|influenceu|ambassad|createurs bienvenus)/, 'parle déjà de collaborations avec des créateurs'],
  [/\bnouvelle collection/, 'présente une nouvelle collection'],
  [/\bprecommande/, 'propose des précommandes'],
  [/\bedition limitee/, 'propose une édition limitée'],
  [/\b(lancement|bientot disponible|drop)\b/, 'prépare un lancement'],
  [/\bnouveaute/, 'présente des nouveautés'],
  [/\bcodes? promo/, 'propose déjà des codes promo'],
  [/\boffre de bienvenue/, 'propose une offre de bienvenue'],
  [/\bparrainage/, 'a un programme de parrainage'],
  [/\bnouvelle boutique/, 'annonce une nouvelle boutique'],
  [/\b(nous recrutons|on recrute|rejoignez l equipe)/, 'recrute'],
  [/\blevee de fonds/, 'annonce une levée de fonds'],
  [/\b(ulule|kisskiss)/, 'a fait appel au financement participatif'],
  [/\bfaite?s? main\b/, 'mise sur le fait main'],
  [/\b(made in france|fabrique en france|fabrication francaise)/, 'met en avant la fabrication française'],
  [/\bartisanale?s?\b/, 'mise sur un savoir-faire artisanal'],
  [/\b(slow fashion|eco ?responsable)/, 'met en avant une démarche éco-responsable'],
  [/\bvegan/, 'propose des produits vegan'],
  [/\bbio\b/, 'met en avant le bio'],
]
const CREATOR_SIGNALS = [
  [/\bcodes? promo/, "J'ai vu que tu partages déjà des codes promo avec ta communauté"],
  [/\b(collab|partenariat|kit media|media kit|contact pro|booking)/, "J'ai vu que les collaborations font déjà partie de ton activité"],
]
const SHOP_PLATFORMS = ['Shopify', 'WooCommerce', 'PrestaShop', 'Wix', 'Squarespace', 'WiziShop', 'Magento', 'BigCommerce', 'Webflow']
const GENERIC_TAGS = new Set((
  'love instagood photooftheday picoftheday instadaily instamood instagram insta explore explorepage fyp foryou ' +
  'viral trending reels reel happy beautiful style fashion ootd selfie moi nofilter follow followme like4like ' +
  'likeforlike bonjour weekend france paris lyon marseille bordeaux lille nantes toulouse nice pub gifted collab ' +
  'collaboration collaborationcommerciale partenariat partenariatremunere sponsorise').split(' '))

const fold = (text) => String(text || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '')
  .replace(/[^a-z0-9]+/g, ' ').trim()
const que = (nom) => (/^[aeiouyàâäéèêëîïôöùûü]/iu.test(nom) ? "qu'" : 'que ') + nom
const intFr = (n) => String(Math.trunc(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
const num = (v) => { const n = Number(v || 0); return Number.isFinite(n) ? n : 0 }

/** Phrase d'ouverture tirée du meilleur fait connu de la fiche (sans point final). Rien n'est inventé. */
export function accroche(kind, p, label) {
  const signaux = (p.signaux || []).filter(Boolean).map(fold)
  if (kind === 'brand') {
    const nom = String(p.nom || '').trim() || 'votre marque'
    const site = String(p.domaine || '').trim(), handle = String(p.instagram_handle || '').trim().replace(/^@+/, '')
    const cites = Math.trunc(num(p.cite_par_createurs))
    if (cites === 1) return `J'ai vu ${que(nom)} a déjà collaboré avec un profil Instagram que nous suivons`
    if (cites > 1) return `J'ai vu ${que(nom)} a déjà collaboré avec ${cites} profils Instagram que nous suivons`
    if (p.a_pub_meta) {
      const pubs = Math.trunc(num(p.nb_pubs_meta))
      if (pubs > 1) return `J'ai repéré ${pubs} publicités en cours pour ${nom} sur Instagram et Facebook`
      return `J'ai vu ${que(nom)} fait déjà de la publicité sur Instagram et Facebook`
    }
    const engagement = num(p.instagram_engagement)
    if (handle && engagement >= 1) {   // mesuré sur ses 12 dernières publications (worker/enrichment/profiles.py)
      const taux = (Math.floor(engagement * 10 + 0.5) / 10).toFixed(1).replace('.', ',')
      return `J'ai remarqué que votre compte Instagram @${handle} a un taux d'engagement de ${taux} % sur ses dernières publications`
    }
    for (const [pattern, fait] of BRAND_SIGNALS) {
      if (signaux.some(s => pattern.test(s))) return `J'ai vu ${que(nom)} ${fait}`
    }
    if (p.est_ecommerce) {
      const plateforme = SHOP_PLATFORMS.find(x => x.toLowerCase() === String(p.plateforme || '').trim().toLowerCase()) || ''
      if (site) return plateforme ? `J'ai parcouru votre boutique ${plateforme} ${site}` : `J'ai parcouru votre boutique en ligne ${site}`
      return "J'ai parcouru votre boutique en ligne"
    }
    if (handle) {
      const followers = Math.trunc(num(p.instagram_followers))
      if (followers >= 1000) return `J'ai découvert votre compte Instagram @${handle}, suivi par ${intFr(followers)} personnes`
      return `J'ai découvert votre compte Instagram @${handle}`
    }
    const ville = String(p.ville || '').trim()
    return `J'ai découvert ${nom}` + (ville ? ` à ${ville}` : '')
  }

  const partners = []
  for (const raw of p.marques_partenaires || []) {
    const m = String(raw || '').trim().replace(/^@+/, '')
    if (m && !partners.includes(m)) partners.push(m)
  }
  if (partners.length > 1) return `J'ai vu tes collaborations avec @${partners[0]} et @${partners[1]}`
  if (partners.length) return `J'ai vu ta collaboration avec @${partners[0]}`
  for (const [pattern, phrase] of CREATOR_SIGNALS) {
    if (signaux.some(s => pattern.test(s))) return phrase
  }
  // Créateur TikTok sans compte Instagram connu : ses chiffres et sa plateforme sont ceux de TikTok
  const tiktokOnly = !String(p.instagram_handle || '').trim() && Boolean(String(p.tiktok_handle || '').trim())
  const engagement = num(p.engagement_rate)
  if (engagement >= 3 && !tiktokOnly) {
    const taux = (Math.floor(engagement * 10 + 0.5) / 10).toFixed(1).replace('.', ',')
    return `J'ai remarqué que ta communauté réagit beaucoup à tes publications, avec ${taux} % d'engagement`
  }
  const ttEngagement = num(p.tiktok_engagement)   // médiane (j'aime + commentaires + partages) / vues
  if (ttEngagement >= 5) {
    const taux = (Math.floor(ttEngagement * 10 + 0.5) / 10).toFixed(1).replace('.', ',')
    return `J'ai remarqué que tes vidéos TikTok font beaucoup réagir, avec ${taux} % d'engagement sur tes dernières vidéos`
  }
  const rythme = num(tiktokOnly ? p.tiktok_posts_semaine : p.posts_par_semaine)
  if (rythme >= 2) {
    const n = Math.floor(rythme + 0.5)
    return n >= 7 ? "J'ai vu que tu publies presque tous les jours" : `J'ai vu que tu publies environ ${n} fois par semaine`
  }
  if (num(p.part_reels) >= 60 && !tiktokOnly) return "J'ai vu que la plupart de tes dernières publications sont des Reels"
  for (const raw of p.hashtags || []) {
    const tag = String(raw || '').trim().replace(/^#+/, '').toLowerCase()
    if (/^[\p{L}\p{N}_]{4,30}$/u.test(tag) && !GENERIC_TAGS.has(fold(tag))) return `J'ai découvert tes publications autour de #${tag}`
  }
  const contenu = `J'ai découvert ton contenu ${(label || '').toLowerCase()} sur ${tiktokOnly ? 'TikTok' : 'Instagram'}`.split(/\s+/).filter(Boolean).join(' ')
  const ville = String(p.ville || '').trim()
  return ville ? `${contenu}, et j'ai vu que tu es à ${ville}` : contenu
}

// Aperçu seulement : le vrai lien personnel est créé par le robot au moment de l'envoi
const FORM_LINK_SAMPLE = 'https://fitted.fr/f/…'

export function variablesOf(kind, p) {
  const slug = kind === 'brand' ? p.secteur : p.niche
  const label = slug ? domainLabel(slug) : ''
  // L'accroche rédigée par l'IA prime toujours (point final retiré : le modèle écrit « {accroche}. »)
  const hook = String(p.accroche_ia || '').trim().replace(/\.+$/, '').trim() || accroche(kind, p, label)
  if (kind === 'brand') {
    return {
      prenom: p.prenom_decideur, nom: p.nom_decideur, marque: p.nom, domaine: label.toLowerCase(), ville: p.ville,
      site: p.domaine, accroche: hook, handle: p.instagram_handle ? `@${p.instagram_handle}` : '',
      lien_formulaire: FORM_LINK_SAMPLE,
    }
  }
  const first = (p.nom || '').split(/\s+/).filter(Boolean)[0] || ''
  const prenom = /^\p{L}+$/u.test(first) && first.length >= 2 && first.length <= 15
    ? first[0].toUpperCase() + first.slice(1).toLowerCase() : ''
  return {
    prenom, nom: p.nom, marque: '', domaine: label.toLowerCase(), accroche: hook, ville: p.ville, site: p.website,
    handle: (p.instagram_handle || p.tiktok_handle) ? `@${p.instagram_handle || p.tiktok_handle}` : '',
    abonnes: (p.followers || p.tiktok_followers) ? String(p.followers || p.tiktok_followers).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') : '',
    lien_formulaire: FORM_LINK_SAMPLE,
  }
}

/** Objet réellement envoyé pour chaque étape : une relance sans objet part en « Re: » du message précédent. */
export function effectiveSubjects(steps, vars) {
  let previous = null
  return steps.map(step => {
    let subject = render(step.subject || '', vars)
    if (!subject) {
      const base = previous || 'Fitted'
      subject = base.toLowerCase().startsWith('re:') ? base : `Re: ${base}`
    }
    previous = subject
    return subject
  })
}

/** Jour d'envoi de chaque étape, compté depuis le premier message (J0, J+4, J+8…). */
export function stepDays(steps) {
  let day = 0
  return (steps || []).map((s, i) => {
    if (i > 0) day += Math.max(1, Number(s.delay_days) || DEFAULT_DELAY)
    return day
  })
}
export const dayLabel = (d) => (d === 0 ? 'J0' : `J+${d}`)

/* ───────── Groupes de domaines ───────── */
const GROUP_OF = Object.fromEntries(DOMAINS.map(d => [d.slug, d.group]))
/** Groupe d'un domaine (« Mode & accessoires »…), '' si inconnu. */
export const groupOf = (slug) => GROUP_OF[slug] || ''
const G = DOMAIN_GROUPS.map(g => g.name)   // même ordre que le dashboard et worker/domains.py

/* ───────── Prospects d'exemple (fictifs) pour l'aperçu ───────── */
const SAMPLE_BRANDS = {
  mode:      { nom: 'Maison Lisière',     domaine: 'maison-lisiere.fr',     instagram_handle: 'maisonlisiere',     ville: 'Lyon' },
  beaute:    { nom: 'Sève & Rosée',       domaine: 'seve-et-rosee.fr',      instagram_handle: 'seveetrosee',       ville: 'Nantes' },
  bijoux:    { nom: 'Atelier Perlimpin',  domaine: 'atelier-perlimpin.fr',  instagram_handle: 'atelierperlimpin',  ville: 'Paris' },
  lifestyle: { nom: 'Le Quotidien Joli',  domaine: 'lequotidienjoli.fr',    instagram_handle: 'lequotidienjoli',   ville: 'Marseille' },
  food:      { nom: 'La Tablée Dorée',    domaine: 'latableedoree.fr',      instagram_handle: 'latableedoree',     ville: 'Bordeaux' },
  sport:     { nom: 'Foulée Nord',        domaine: 'foulee-nord.fr',        instagram_handle: 'fouleenord',        ville: 'Lille' },
  maison:    { nom: 'Chêne & Lin',        domaine: 'chene-et-lin.fr',       instagram_handle: 'cheneetlin',        ville: 'Toulouse' },
  bienetre:  { nom: 'Souffle Doux',       domaine: 'souffle-doux.fr',       instagram_handle: 'souffledoux',       ville: 'Montpellier' },
  voyage:    { nom: 'Cap Ailleurs',       domaine: 'cap-ailleurs.fr',       instagram_handle: 'capailleurs',       ville: 'Nice' },
  famille:   { nom: 'Petit Pissenlit',    domaine: 'petit-pissenlit.fr',    instagram_handle: 'petitpissenlit',    ville: 'Rennes' },
  tech:      { nom: 'Studio Octet',       domaine: 'studio-octet.fr',       instagram_handle: 'studiooctet',       ville: 'Paris' },
  animaux:   { nom: 'Museau & Compagnie', domaine: 'museau-et-compagnie.fr', instagram_handle: 'museauetcompagnie', ville: 'Strasbourg' },
  pharmacie: { nom: 'Officine Lumière',   domaine: 'officine-lumiere.fr',   instagram_handle: 'officinelumiere',   ville: 'Angers' },
  artisans:  { nom: 'Atelier Brindille',  domaine: 'atelier-brindille.fr',  instagram_handle: 'atelierbrindille',  ville: 'Dijon' },
}
const SAMPLE_CREATORS = {
  mode:      { nom: 'Léa Fontaine',   instagram_handle: 'lea.enmode',          ville: 'Lyon',        followers: 18400, tag: 'tenuedujour' },
  beaute:    { nom: 'Inès Morel',     instagram_handle: 'ines.routine',        ville: 'Nantes',      followers: 24700, tag: 'peausensible' },
  bijoux:    { nom: 'Chloé Garnier',  instagram_handle: 'chloe.et.ses.bijoux', ville: 'Paris',       followers: 12900, tag: 'bijouxcreateurs' },
  lifestyle: { nom: 'Manon Leroy',    instagram_handle: 'manon.auquotidien',   ville: 'Marseille',   followers: 31200, tag: 'slowlife' },
  food:      { nom: 'Hugo Besson',    instagram_handle: 'hugo.cuisine',        ville: 'Bordeaux',    followers: 22100, tag: 'recettefacile' },
  sport:     { nom: 'Sarah Colin',    instagram_handle: 'sarah.enmouvement',   ville: 'Lille',       followers: 15800, tag: 'trailrunning' },
  maison:    { nom: 'Julie Perrin',   instagram_handle: 'julie.renove',        ville: 'Toulouse',    followers: 27500, tag: 'renovationmaison' },
  bienetre:  { nom: 'Emma Renaud',    instagram_handle: 'emma.respire',        ville: 'Montpellier', followers: 9600,  tag: 'sophrologie' },
  voyage:    { nom: 'Tom Lacroix',    instagram_handle: 'tom.enroute',         ville: 'Nice',        followers: 41300, tag: 'roadtripfrance' },
  famille:   { nom: 'Pauline Roy',    instagram_handle: 'pauline.et.sa.tribu', ville: 'Rennes',      followers: 19900, tag: 'famillenombreuse' },
  tech:      { nom: 'Nicolas Faure',  instagram_handle: 'nico.teste',          ville: 'Paris',       followers: 36800, tag: 'productivite' },
  animaux:   { nom: 'Clara Michel',   instagram_handle: 'clara.et.pixel',      ville: 'Strasbourg',  followers: 14200, tag: 'chienheureux' },
  pharmacie: { nom: 'Yasmine Haddad', instagram_handle: 'yasmine.pharma',      ville: 'Angers',      followers: 16300, tag: 'conseilpharma' },
  artisans:  { nom: 'Louis Marchand', instagram_handle: 'louis.atelier',       ville: 'Dijon',       followers: 11700, tag: 'savoirfaire' },
}
// Domaine sans fiche dédiée : celle du domaine principal de son groupe, sinon une fiche neutre
const GROUP_SAMPLE = {
  [G[0]]: 'mode', [G[1]]: 'beaute', [G[2]]: 'pharmacie', [G[3]]: 'food', [G[4]]: 'maison',
  [G[5]]: 'famille', [G[6]]: 'sport', [G[7]]: 'voyage', [G[8]]: 'tech', [G[9]]: 'artisans',
}
const SAMPLE_BRAND_DEFAULT   = { nom: 'Atelier Belvédère', domaine: 'atelier-belvedere.fr', instagram_handle: 'atelierbelvedere', ville: 'Lyon' }
const SAMPLE_CREATOR_DEFAULT = { nom: 'Camille Dubois', instagram_handle: 'camille.partage', ville: 'Lyon', followers: 21300, tag: 'faitmaison' }

// Plusieurs fiches types : l'accroche change selon le meilleur fait connu du prospect
export const SAMPLE_PROFILES = {
  brand: [
    { id: 'cite',     label: 'Déjà citée par des créateurs',
      build: b => ({ ...b, cite_par_createurs: 3, a_pub_meta: true, est_ecommerce: true, prenom_decideur: 'Camille', nom_decideur: 'Martin' }) },
    { id: 'pub',      label: 'Fait de la publicité (6 pubs repérées)',
      build: b => ({ ...b, a_pub_meta: true, nb_pubs_meta: 6, est_ecommerce: true, prenom_decideur: 'Camille', nom_decideur: 'Martin' }) },
    { id: 'signal',   label: 'Code promo repéré sur son site',
      build: b => ({ ...b, est_ecommerce: true, signaux: ['code promo'], prenom_decideur: 'Camille' }) },
    { id: 'boutique', label: 'Boutique en ligne Shopify, prénom inconnu',
      build: b => ({ ...b, est_ecommerce: true, plateforme: 'Shopify' }) },
    { id: 'insta',    label: 'Compte Instagram seulement',
      build: b => ({ nom: b.nom, instagram_handle: b.instagram_handle, instagram_followers: 8400, ville: b.ville, prenom_decideur: 'Camille' }) },
    { id: 'peu',      label: 'Fiche presque vide',
      build: b => ({ nom: b.nom, ville: b.ville }) },
    { id: 'ia',       label: 'Accroche rédigée par l’IA',
      build: b => ({ ...b, a_pub_meta: true, prenom_decideur: 'Camille', accroche_ia: `J'ai lu sur votre site l'histoire de ${b.nom} et de son atelier` }) },
  ],
  creator: [
    { id: 'collab',  label: 'A déjà collaboré avec une marque',
      build: (c, b) => ({ ...c, engagement_rate: 4.1, marques_partenaires: [b.instagram_handle] }) },
    { id: 'engage',  label: 'Communauté engagée',
      build: c => ({ ...c, engagement_rate: 4.6 }) },
    { id: 'rythme',  label: 'Publie souvent',
      build: c => ({ ...c, engagement_rate: 2.1, posts_par_semaine: 4 }) },
    { id: 'reels',   label: 'Surtout des Reels',
      build: c => ({ ...c, engagement_rate: 1.8, part_reels: 80 }) },
    { id: 'hashtag', label: 'Hashtag de niche',
      build: c => ({ ...c, engagement_rate: 1.5, hashtags: ['love', c.tag] }) },
    { id: 'ville',   label: 'Ville connue seulement',
      build: c => ({ ...c, engagement_rate: 1.2 }) },
    { id: 'peu',     label: 'Fiche presque vide, prénom illisible',
      build: c => ({ nom: c.instagram_handle, instagram_handle: c.instagram_handle, engagement_rate: 1.4 }) },
    { id: 'ia',      label: 'Accroche rédigée par l’IA',
      build: c => ({ ...c, engagement_rate: 4.1, accroche_ia: "J'ai vu ton dernier Reel tourné au marché, avec les questions de ta communauté en commentaire" }) },
  ],
}

/** Prospect fictif pour l'aperçu : { kind, name, email, vars }. */
export function sampleProspect(kind, domain, profileId) {
  const slug = DOMAINS.some(d => d.slug === domain) ? domain : 'mode'
  const profiles = SAMPLE_PROFILES[kind]
  const profile = profiles.find(x => x.id === profileId) || profiles[0]
  const base = SAMPLE_BRANDS[slug] ? slug : GROUP_SAMPLE[groupOf(slug)]
  const brand = SAMPLE_BRANDS[slug] || SAMPLE_BRANDS[base] || SAMPLE_BRAND_DEFAULT
  const creator = SAMPLE_CREATORS[slug] || SAMPLE_CREATORS[base] || SAMPLE_CREATOR_DEFAULT
  if (kind === 'brand') {
    const p = { ...profile.build(brand), secteur: slug }
    const vars = variablesOf('brand', p)
    return { kind, vars, name: [vars.prenom, vars.nom].filter(Boolean).join(' ') || p.nom, email: `contact@${brand.domaine}` }
  }
  const { tag, ...c } = profile.build({ ...creator }, brand)
  const p = { ...c, niche: slug }
  const vars = variablesOf('creator', p)
  return { kind, vars, name: vars.prenom || p.nom, email: `${creator.instagram_handle.replace(/\./g, '')}@exemple.fr` }
}

/* ───────── Bibliothèque de modèles ─────────
   Règles (rapport commercial, § 3) :
   - marques : vouvoiement, 3 emails (J0, J+4, J+14) ; créateurs : tutoiement, 2 emails (J0, J+5) ou 2 DM courts ;
   - premier message de moins de 90 mots, une seule idée propre au secteur, une seule question d'intérêt à la fin ;
   - relances courtes qui apportent quelque chose (un exemple de profil, un moment de l'année), dernier message de rupture poli ;
   - aucun tarif, aucun chiffre de résultat, aucun nom de client ; secteurs encadrés : ton prudent, aucune promesse de résultat ;
   - {accroche} n'a pas de point final : on écrit « {accroche}. » ; {ville} et {abonnes}, souvent vides, ne sont pas utilisés ;
     {domaine} est placé là où son absence ne casse pas la phrase (« des créateurs et créatrices {domaine} vérifiés ») ;
   - formulations neutres en genre : « créateurs et créatrices », « un profil », « quelqu’un » ;
   - santé : jamais un professionnel de santé présenté comme prescripteur d’un produit ; alcool : message sanitaire rappelé. */

// Apostrophes droites dans les messages, comme l'accroche et la mention ajoutées par le worker
const plain = (s) => s.replace(/’/g, "'")
const email = (subject, body, delay_days = 0) => ({ subject: plain(subject), body: plain(body), delay_days })

const ASK = 'Je vous envoie 3 profils pour {marque} ?'
const ASK_AGAIN = 'Voulez-vous que je vous en sélectionne trois ?'
const ASK_CAREFUL = 'Est-ce un sujet pour {marque} en ce moment ?'
const ASK_CAREFUL_AGAIN = 'Voulez-vous que je vous envoie deux ou trois profils de ce type ?'

/** Séquence marque : J0 accroche + problème + offre + question ; J+4 un exemple concret ; J+14 rupture avec le bon moment. */
function marque({ id, groupe, domaine, domaines, titre, court, resume, sujet, probleme, offre, exemple, moment,
  question = ASK, question2 = ASK_AGAIN, encadre = false }) {
  return {
    id, cible: 'brand', canal: 'email', groupe, domaine, domaines, encadre, titre, court, resume,
    nom: `Marques ${court} · premier contact`,
    steps: [
      email(sujet, `Bonjour {prenom},\n\n{accroche}. ${probleme}\n\n${offre}\n\n${question}`),
      email('', `Bonjour {prenom},\n\n${exemple}\n\n${question2}`, 4),
      email('', `Bonjour {prenom},\n\nJe n’insiste pas davantage. ${moment}. Si le sujet revient pour {marque}, il suffit de répondre à ce message et je vous envoie des profils.\n\nPréférez-vous que je revienne vers vous dans quelques mois ?`, 10),
    ],
  }
}

/** Invitation créateur : un email (J0) et une seule relance (J+5) qui montre une collaboration concrète. */
function createurEmail({ id, groupe, domaine, titre, court, resume, marques, concret }) {
  return {
    id, cible: 'creator', canal: 'email', groupe, domaine, titre, court, resume,
    nom: `Créateurs ${court} · invitation`,
    steps: [
      email('des marques {domaine} pour {handle}', `Salut {prenom},\n\n{accroche}. Je m’occupe des créateurs et créatrices chez Fitted : on met en relation des profils comme le tien avec des marques ${marques}.\n\nL’inscription est gratuite, tu choisis les marques avec qui tu travailles et chaque collaboration est encadrée par un contrat écrit.\n\nJe t’envoie le lien ?`),
      email('', `Salut {prenom},\n\nJe reviens vers toi une seule fois. ${concret}\n\nSi ce n’est pas le moment, aucun souci, c’est mon dernier message. Ça t’intéresse ?`, 5),
    ],
  }
}

/** DM Instagram : court, sans lien au premier message, une relance qui donne un exemple.
    Un DM ne reçoit pas le pied automatique des emails : le moyen de s'opposer (STOP) est donc écrit dans chaque message. */
function createurDm({ id, groupe, domaine, titre, court, resume, marques, exemple }) {
  return {
    id, cible: 'creator', canal: 'instagram_dm', groupe, domaine, titre, court, resume,
    nom: `Créateurs ${court} · DM Instagram`,
    steps: [
      email('', `Salut {prenom} ! {accroche}. Chez Fitted, on met en relation des profils comme le tien avec des marques ${marques}. C’est gratuit et tu choisis tes collabs. Je t’envoie le lien ?`),
      email('', `Salut {prenom}, je relance une seule fois. Une collab via Fitted, c’est par exemple ${exemple}, avec un contrat clair. Si ce n’est pas pour toi, réponds STOP et je n’insiste pas. Ça t’intéresse ?`, 5),
    ],
  }
}

/* Les 10 angles, un par groupe de domaines (rapport commercial, § 7) */
const SECTEURS = [
  {
    key: 'mode', groupe: G[0], domaine: 'mode', court: 'mode & accessoires',
    marque: {
      resume: 'L’angle : voir la pièce portée par quelqu’un qui nous ressemble. Créateurs « looks du jour », morphologies variées, gros plans pour les bijoux.',
      sujet: 'créateurs {domaine} pour {marque}',
      probleme: 'Une pièce se vend mieux quand on la voit portée par quelqu’un qui nous ressemble, ce que les photos studio montrent rarement.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés (5 000 à 100 000 abonnés) aux styles et morphologies variés, dont les contenus portés peuvent aussi servir sur vos fiches produit.',
      exemple: 'Concrètement, voici le type de profil que j’imagine pour {marque} : quelqu’un qui publie ses tenues du quotidien, filme ses essayages en Reels et dont la communauté demande la taille ou la référence en commentaire.',
      moment: 'Les collections de printemps se préparent dès janvier, et les cadeaux de fin d’année dès octobre',
    },
    createur: {
      resume: 'Des marques qui cherchent des looks portés et des essayages, avec un exemple concret de collaboration.',
      marques: 'de mode et d’accessoires qui cherchent des looks portés et des essayages',
      concret: 'Concrètement, une collaboration mode, c’est par exemple une pièce à porter et un Reel d’essayage, avec une rémunération ou des produits fixés dans le contrat avant de commencer.',
      dm: 'de mode qui cherchent des essayages', dmExemple: 'une pièce à porter et un Reel d’essayage',
    },
  },
  {
    key: 'beaute', groupe: G[1], domaine: 'beaute', court: 'beauté & bien-être',
    marque: {
      resume: 'L’angle : la confiance. Des tests sincères (texture, routine) par des créateurs vérifiés, choisis par type de peau, de cheveux ou de pratique.',
      sujet: 'des tests créateurs pour {marque}',
      probleme: 'En beauté comme en bien-être, on essaie un produit après l’avoir vu testé par quelqu’un de confiance : la texture, la routine, un avis sincère.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} dont l’audience est vérifiée, que vous pouvez choisir par type de peau, de cheveux ou de pratique.',
      exemple: 'Un exemple de profil pour {marque} : quelqu’un qui montre sa routine en Reels, détaille les textures en gros plan et répond en story aux questions de sa communauté. Nous vérifions aussi les mentions obligatoires sur chaque publication.',
      moment: 'La rentrée, les coffrets de fin d’année et janvier sont les grands moments du secteur',
    },
    createur: {
      resume: 'Des marques qui cherchent des tests sincères : routines, textures, avis détaillés.',
      marques: 'beauté et bien-être qui cherchent des tests sincères (routines, textures, avis détaillés)',
      concret: 'Concrètement, c’est par exemple un produit à tester deux semaines puis un Reel de ta routine. Tu donnes ton avis sincère, et ce que tu reçois est fixé dans le contrat avant de commencer.',
      dm: 'beauté qui cherchent des tests sincères', dmExemple: 'un produit à tester et un Reel de ta routine',
    },
  },
  {
    key: 'sante', groupe: G[2], domaine: 'pharmacie', court: 'santé', encadre: true,
    marque: {
      titre: 'Marques santé & parapharmacie',
      resume: 'Secteur encadré, ton prudent : pédagogie et prévention autour de produits sans prescription, contenus relus avant publication, aucune promesse de résultat.',
      sujet: 'contenus de prévention pour {marque}',
      probleme: 'Dans la santé, la communication est très encadrée, et c’est souvent ce qui retient les marques sur Instagram.',
      offre: 'Chez Fitted, nous travaillons avec des créateurs et créatrices {domaine} sérieux sur des contenus de pédagogie et de prévention, autour de produits sans prescription, avec un contrat écrit et une relecture avant publication.',
      question: ASK_CAREFUL, question2: ASK_CAREFUL_AGAIN,
      exemple: 'Pour préciser : nous ne faisons ni promotion d’actes médicaux ni promesse de résultat. Un exemple de format : un profil spécialisé dans la prévention qui explique en Reel comment bien utiliser un produit, sans se présenter comme prescripteur, avec la mention « Collaboration commerciale ».',
      moment: 'Les campagnes de prévention se préparent souvent pour la rentrée et pour l’hiver',
    },
    createur: {
      titre: 'Créateurs santé',
      resume: 'Des contenus de prévention pour des marques de parapharmacie, relus avant publication, sans promesse de résultat.',
      marques: 'de parapharmacie et de produits de santé grand public, pour des contenus de prévention relus avant publication',
      concret: 'Concrètement, ce sont des contenus de pédagogie (bien utiliser un produit, prévention), sans promesse de résultat et relus avant publication. Si ta profession encadre ta communication, on en tient compte dès le départ.',
      dm: 'de parapharmacie, pour des contenus de prévention', dmExemple: 'un Reel de prévention relu avant publication',
    },
  },
  {
    key: 'food', groupe: G[3], domaine: 'food', court: 'food & restauration',
    marque: {
      resume: 'L’angle : faire goûter et se faire découvrir. Créateurs locaux, dégustations filmées, recettes, et un code ou une réservation pour suivre les résultats.',
      sujet: 'faire goûter {marque}',
      probleme: 'Pour donner envie de goûter, rien ne remplace une dégustation filmée ou une recette partagée par quelqu’un que l’on suit, idéalement près de chez soi.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, y compris locaux, et un code ou une offre de réservation permet de suivre ce que chaque collaboration apporte.',
      exemple: 'Un exemple concret pour {marque} : un créateur ou une créatrice de votre région qui vient filmer une visite ou une dégustation, publie un Reel et partage un code en story pendant une semaine.',
      moment: 'Pâques, les beaux jours puis les fêtes de fin d’année arrivent vite dans ce secteur',
    },
    createur: {
      resume: 'Des marques et des adresses qui cherchent des recettes, des dégustations et des bonnes adresses.',
      marques: 'food et des adresses qui cherchent des recettes, des dégustations et des bonnes adresses près de chez toi',
      concret: 'Concrètement, c’est par exemple une visite ou une dégustation près de chez toi, un Reel et une story avec un code, et ce que tu reçois est fixé dans le contrat avant de commencer.',
      dm: 'food et des adresses près de chez toi', dmExemple: 'une dégustation près de chez toi et un Reel',
    },
  },
  {
    key: 'maison', groupe: G[4], domaine: 'maison', court: 'maison & quotidien',
    marque: {
      resume: 'L’angle : se projeter dans un vrai intérieur. Home tours, avant-après et tutos, des contenus qui restent utiles longtemps.',
      sujet: '{marque} dans de vrais intérieurs',
      probleme: 'Un meuble ou un objet se vend mieux quand on le voit dans un vrai intérieur, avec sa lumière et ses proportions, qu’en photo studio.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés qui montrent les produits chez eux, en avant-après, tutos ou visites. Ces contenus restent utiles longtemps.',
      exemple: 'Un exemple de profil pour {marque} : quelqu’un qui rénove ou décore son logement, le partage en Reels « avant-après » et dont la communauté demande d’où vient chaque objet.',
      moment: 'Le printemps (jardin, terrasse, travaux) et la rentrée (déménagements) sont les deux grands moments du secteur',
    },
    createur: {
      resume: 'Des marques qui cherchent des home tours, des avant-après et des tutos.',
      marques: 'déco, maison et jardin qui cherchent des home tours, des avant-après et des tutos',
      concret: 'Concrètement, c’est par exemple un objet ou un meuble à intégrer chez toi et un avant-après en Reel, avec ce que tu reçois fixé dans le contrat avant de commencer.',
      dm: 'déco et maison qui cherchent des avant-après', dmExemple: 'un objet à intégrer chez toi et un avant-après',
    },
  },
  {
    key: 'famille', groupe: G[5], domaine: 'famille', court: 'famille & animaux',
    marque: {
      resume: 'L’angle : la confiance entre parents ou entre propriétaires d’animaux. Tests sur la durée, cadre clair pour l’image des enfants.',
      sujet: 'créateurs {domaine} pour {marque}',
      probleme: 'Les parents, comme les propriétaires d’animaux, se recommandent beaucoup de produits entre eux, à condition de faire confiance à la personne qui en parle.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés qui testent sur la durée, et nous cadrons chaque collaboration, y compris l’image des enfants.',
      exemple: 'Un exemple de format pour {marque} : « un mois avec… », où un parent ou un propriétaire d’animal utilise le produit au quotidien et raconte en stories ce qui change vraiment.',
      moment: 'La rentrée et Noël se préparent tôt dans ce secteur, souvent dès septembre',
    },
    createur: {
      resume: 'Des tests sur la durée, et tu décides de ce que tu montres de ta famille.',
      marques: 'pour les familles et les animaux qui cherchent des tests sur la durée',
      concret: 'Concrètement, c’est par exemple un produit à utiliser un mois, puis un retour en stories. Tu décides de ce que tu montres de ta famille, et rien n’est imposé sur les enfants.',
      dm: 'pour les familles et les animaux', dmExemple: 'un produit à utiliser un mois et un retour en stories',
    },
  },
  {
    key: 'loisirs', groupe: G[6], domaine: 'sport', court: 'sport & loisirs',
    marque: {
      resume: 'L’angle : la preuve par la pratique. Des créateurs par discipline ou par passion qui testent en conditions réelles.',
      sujet: 'créateurs {domaine} pour {marque}',
      probleme: 'Dans le sport comme dans les loisirs, on fait confiance à ceux qui pratiquent : un produit testé en conditions réelles convainc plus qu’une fiche produit.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, par discipline ou par passion, qui testent sur plusieurs semaines devant une communauté de passionnés.',
      exemple: 'Un exemple de profil pour {marque} : quelqu’un qui pratique chaque semaine, montre le produit à l’entraînement, en sortie ou en session, puis fait un retour honnête après quelques semaines.',
      moment: 'Janvier, le printemps et la rentrée sont les grands moments du sport, et Noël celui des loisirs',
    },
    createur: {
      resume: 'Des tests en conditions réelles, dans sa discipline ou sa passion.',
      marques: 'de sport et de loisirs qui cherchent des tests en conditions réelles, dans ta discipline ou ta passion',
      concret: 'Concrètement, c’est par exemple du matériel à tester plusieurs semaines dans ta pratique, puis un retour honnête en Reel, avec ce que tu reçois fixé dans le contrat.',
      dm: 'de sport et de loisirs qui cherchent des tests en vrai', dmExemple: 'du matériel à tester dans ta pratique et un retour honnête',
    },
  },
  {
    key: 'voyage', groupe: G[7], domaine: 'voyage', court: 'voyage & sorties',
    marque: {
      resume: 'L’angle : inspirer avant la réservation et remplir les périodes creuses, avec un code ou un lien de réservation directe.',
      sujet: 'créateurs {domaine} pour {marque}',
      probleme: 'Avant de réserver, on cherche à se projeter : un séjour ou une sortie racontés par quelqu’un que l’on suit donnent plus envie que des photos de catalogue.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, et un code ou un lien de réservation directe permet de suivre les réservations obtenues.',
      exemple: 'Une idée concrète pour {marque} : inviter un créateur ou une créatrice trois à quatre mois avant une période creuse, pour des contenus « week-end à… » publiés au moment où l’on réserve. Le séjour offert est prévu dans un contrat écrit.',
      moment: 'Les réservations d’été se décident dès janvier, et l’arrière-saison se prépare au printemps',
    },
    createur: {
      resume: 'Des séjours et des sorties à raconter, encadrés par un contrat.',
      marques: 'de voyage, des hébergements et des lieux de sortie qui cherchent des séjours et des week-ends racontés',
      concret: 'Concrètement, c’est par exemple un séjour ou une sortie à raconter en Reels et en stories. Le séjour offert est prévu dans un contrat écrit, comme le veut la loi.',
      dm: 'de voyage et des hébergements qui cherchent des séjours racontés', dmExemple: 'un week-end à raconter en Reels et en stories',
    },
  },
  {
    key: 'services', groupe: G[8], domaine: 'tech', court: 'tech & services',
    marque: {
      resume: 'L’angle : la démonstration. Unboxing, tutos, « je teste pendant 30 jours », et des vidéos courtes réutilisables en publicité.',
      sujet: 'démos créateurs pour {marque}',
      probleme: 'Un produit ou un service se comprend mieux en démonstration : quelqu’un qui le prend en main, montre à quoi il sert et ce qu’il change au quotidien.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés pour ces démonstrations, en Reels ou en vidéos courtes que vous pouvez réutiliser dans vos publicités.',
      exemple: 'Un exemple de format pour {marque} : « je teste pendant 30 jours », où un créateur ou une créatrice utilise votre produit, montre les étapes clés et partage un code ou un lien suivi. Vous voyez ainsi ce que chaque contenu apporte.',
      moment: 'Janvier, la rentrée et la fin d’année sont les moments où l’on s’équipe et où l’on s’organise',
    },
    createur: {
      resume: 'Des démos, des tutos et des tests d’applis, avec un code ou un lien suivi.',
      marques: 'tech et de services qui cherchent des démos, des tutos et des tests d’applis',
      concret: 'Concrètement, c’est par exemple une appli ou un objet à tester un mois, puis une démo en Reel avec un code ou un lien suivi, et ce que tu reçois fixé dans le contrat.',
      dm: 'tech qui cherchent des démos', dmExemple: 'une appli à tester et une démo en Reel',
    },
  },
  {
    key: 'engage', groupe: G[9], domaine: 'artisans', court: 'engagé & local',
    marque: {
      resume: 'L’angle : raconter une démarche ou un savoir-faire, à petit budget. Créateurs locaux qui montrent les coulisses.',
      sujet: 'raconter {marque} autrement',
      probleme: 'Une démarche ou un savoir-faire se transmet mieux quand quelqu’un le raconte à sa communauté, sans gros budget publicitaire.',
      offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, souvent locaux, qui aiment montrer les coulisses : fabrication, atelier, actions sur le terrain.',
      exemple: 'Un exemple de format pour {marque} : une visite des coulisses, filmée en Reel par un créateur ou une créatrice de votre région, avec une story qui renvoie vers votre site.',
      moment: 'La fin d’année, avec les cadeaux et les dons, est le grand moment pour ce type de contenu',
    },
    createur: {
      resume: 'Des marques engagées, des artisans et des associations qui collent à ses valeurs.',
      marques: 'engagées, des artisans et des associations dont la démarche colle à tes valeurs',
      concret: 'Concrètement, c’est par exemple une visite d’atelier ou d’une action sur le terrain, racontée en Reel. On ne te propose que des projets cohérents avec ce que tu défends déjà.',
      dm: 'engagées et des artisans', dmExemple: 'une visite d’atelier à raconter en Reel',
    },
  },
]

/* Domaines encadrés hors du groupe Santé : un modèle prudent dédié, proposé avant celui du groupe */
const ENCADRES = [
  {
    id: 'marques-complements', groupe: G[1], domaine: 'nutrition', domaines: ['nutrition'], court: 'nutrition',
    titre: 'Nutrition & compléments', encadre: true,
    resume: 'Secteur encadré, ton prudent : contenus d’usage et de routine, sans allégation de santé non autorisée ni avant-après, relus avant publication.',
    sujet: 'créateurs {domaine} pour {marque}',
    probleme: 'Sur les compléments alimentaires, les allégations de santé sont strictement encadrées, et beaucoup de contenus d’influence promettent plus que ce qui est autorisé.',
    offre: 'Chez Fitted, nous travaillons avec des créateurs et créatrices {domaine} vérifiés sur des contenus d’usage et de routine, sans allégation non autorisée, avec un contrat écrit et une relecture avant publication.',
    question: ASK_CAREFUL, question2: ASK_CAREFUL_AGAIN,
    exemple: 'Pour préciser : pas d’avant-après ni de promesse de résultat. Un exemple de format : quelqu’un qui montre simplement comment le produit s’intègre dans sa journée, avec la mention « Collaboration commerciale » et les mentions obligatoires.',
    moment: 'Janvier et la rentrée sont les moments où l’on revoit ses habitudes',
  },
  {
    id: 'marques-alcool', groupe: G[3], domaine: 'vins', domaines: ['vins'], court: 'vins & spiritueux',
    titre: 'Vins & spiritueux (loi Evin)', encadre: true,
    resume: 'Secteur encadré, ton prudent : contenus informatifs (origine, savoir-faire), audience majeure uniquement, sans mise en scène festive.',
    sujet: 'créateurs {domaine} pour {marque}',
    probleme: 'Pour le vin et les spiritueux, la loi Evin limite fortement ce que l’on peut montrer sur Instagram, et beaucoup de maisons préfèrent s’abstenir.',
    offre: 'Chez Fitted, nous travaillons avec des créateurs et créatrices {domaine} à l’audience adulte, sur des contenus informatifs (origine, fabrication, accords mets et vins) relus avant publication, avec le message sanitaire obligatoire.',
    question: ASK_CAREFUL, question2: ASK_CAREFUL_AGAIN,
    exemple: 'Un exemple de format : une visite de la cave ou du domaine, filmée par un profil spécialisé dans le vin, centrée sur le savoir-faire et l’origine, sans mise en scène festive et avec la mention « L’abus d’alcool est dangereux pour la santé ».',
    moment: 'Les vendanges et la fin d’année sont les moments où l’on parle le plus de vin',
  },
  {
    id: 'marques-finance', groupe: G[8], domaine: 'finance', domaines: ['finance'], court: 'finance & assurance',
    titre: 'Finance & assurance', encadre: true,
    resume: 'Secteur encadré, ton prudent : contenus pédagogiques, acteurs autorisés uniquement, aucune promesse de rendement, relecture avant publication.',
    sujet: 'contenus pédagogiques pour {marque}',
    probleme: 'En finance et en assurance, la promotion par des créateurs est encadrée par la loi et réservée aux acteurs autorisés.',
    offre: 'Chez Fitted, nous travaillons avec des créateurs et créatrices {domaine} sérieux sur des contenus pédagogiques (budget, épargne, assurance), sans promesse de rendement, avec un contrat écrit et une relecture avant publication.',
    question: ASK_CAREFUL, question2: ASK_CAREFUL_AGAIN,
    exemple: 'Pour préciser : nous vérifions d’abord que votre activité peut être promue, puis nous proposons des formats d’explication, par exemple un Reel « comment fonctionne… » avec les mentions obligatoires.',
    moment: 'Janvier et la rentrée sont les moments où l’on revoit son budget',
  },
]

const cap = (s) => s[0].toUpperCase() + s.slice(1)

export const TEMPLATES = [
  /* ── Tous domaines ── */
  marque({
    id: 'marques-generique', groupe: null, domaine: null, court: 'tous domaines', titre: 'Marques · tous domaines',
    resume: 'Pour une marque de n’importe quel domaine : plusieurs créateurs bien choisis plutôt qu’un seul grand compte.',
    sujet: 'créateurs {domaine} pour {marque}',
    probleme: 'Pour une marque comme {marque}, plusieurs créateurs bien choisis produisent souvent plus de contenus réutilisables, sur votre site comme en publicité, qu’un seul grand compte.',
    offre: 'Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, de 5 000 à 100 000 abonnés, dont l’audience est en France et ressemble à vos clients.',
    exemple: 'Pour rendre les choses concrètes : une première opération pour {marque}, ce serait trois à cinq profils choisis avec vous, des contenus que vous pouvez réutiliser, et un suivi des publications de notre côté.',
    question2: 'Est-ce que ce serait utile pour vos prochains lancements ?',
    moment: 'Un lancement ou les fêtes de fin d’année sont souvent de bons moments pour commencer',
  }),
  /* ── Marques, un modèle par groupe, puis les domaines encadrés ── */
  ...SECTEURS.map(s => marque({
    id: `marques-${s.key}`, groupe: s.groupe, domaine: s.domaine, court: s.court, encadre: Boolean(s.encadre),
    titre: s.marque.titre || `Marques ${s.court}`, ...s.marque,
  })),
  ...ENCADRES.map(e => marque(e)),

  /* ── Créateurs ── */
  createurEmail({
    id: 'createurs-generique', groupe: null, domaine: null, court: 'tous domaines', titre: 'Créateurs · tous domaines',
    resume: 'Invite un créateur de n’importe quel domaine à s’inscrire gratuitement, avec une seule relance.',
    marques: '{domaine} qui cherchent des créateurs pour des collaborations',
    concret: 'Concrètement, tu crées ton profil en quelques minutes, on te propose des marques qui collent à ton contenu sur {handle}, et ce que tu reçois est fixé dans un contrat avant de commencer.',
  }),
  ...SECTEURS.map(s => createurEmail({
    id: `createurs-${s.key}`, groupe: s.groupe, domaine: s.domaine, court: s.court,
    titre: s.createur.titre || `Créateurs ${s.court}`, resume: s.createur.resume, marques: s.createur.marques, concret: s.createur.concret,
  })),
  createurDm({
    id: 'createurs-dm', groupe: null, domaine: null, court: 'tous domaines', titre: 'DM Instagram · tous domaines',
    resume: 'Version courte pour un message privé Instagram, sans lien au premier message.',
    marques: 'qui leur correspondent', exemple: 'un produit à tester et un Reel',
  }),
  ...SECTEURS.map(s => createurDm({
    id: `dm-${s.key}`, groupe: s.groupe, domaine: s.domaine, court: s.court,
    titre: `DM Instagram · ${s.court}`, resume: `Version courte : ${s.createur.resume.charAt(0).toLowerCase()}${s.createur.resume.slice(1)}`,
    marques: s.createur.dm, exemple: s.createur.dmExemple,
  })),

  /* ── Questionnaire : le prospect se qualifie en 2 minutes ({lien_formulaire}, lien personnel créé à l'envoi) ── */
  {
    id: 'marques-questionnaire', cible: 'brand', canal: 'email', groupe: null, domaine: null, court: 'questionnaire',
    titre: 'Marques · questionnaire 2 minutes', nom: 'Marques · questionnaire 2 minutes',
    resume: 'Courte : propose 2 minutes de questions (objectif, budget, calendrier) plutôt qu’un appel. Les réponses complètent la fiche et un lead chaud crée une tâche.',
    steps: [
      email('2 minutes pour nous dire ce que vous cherchez', 'Bonjour {prenom},\n\n{accroche}. Chez Fitted, nous sélectionnons des créateurs et créatrices {domaine} vérifiés, de 5 000 à 100 000 abonnés, pour des marques comme {marque}.\n\nPlutôt qu’un long échange, voici 2 minutes de questions sur votre objectif, votre budget et votre calendrier :\n{lien_formulaire}\n\nÀ partir de vos réponses, je vous propose trois profils adaptés. Ou préférez-vous simplement répondre à cet email ?'),
      email('', 'Bonjour {prenom},\n\nJe vous renvoie le questionnaire, il prend 2 minutes :\n{lien_formulaire}\n\nSi ce n’est pas d’actualité, un simple « non merci » suffit. Est-ce un sujet pour {marque} en ce moment ?', 5),
    ],
  },
  {
    id: 'createurs-questionnaire', cible: 'creator', canal: 'email', groupe: null, domaine: null, court: 'questionnaire',
    titre: 'Créateurs · inscription en 2 minutes', nom: 'Créateurs · inscription en 2 minutes',
    resume: 'Courte : invite le créateur à remplir le formulaire d’inscription, pré-rempli avec ce que sa fiche connaît déjà.',
    steps: [
      email('2 minutes pour nous dire ce que tu cherches', 'Salut {prenom},\n\n{accroche}. Chez Fitted, on met en relation des profils comme le tien avec des marques {domaine}.\n\nPour te proposer des collabs qui te ressemblent, dis-nous en 2 minutes ce que tu fais et ce que tu cherches :\n{lien_formulaire}\n\nC’est gratuit, et tu choisis les marques avec qui tu travailles. Ça te tente ?'),
      email('', 'Salut {prenom},\n\nJe te renvoie le lien une seule fois, ça prend 2 minutes :\n{lien_formulaire}\n\nSi ce n’est pas le moment, aucun souci, c’est mon dernier message. Ça t’intéresse ?', 5),
    ],
  },
]

/**
 * Modèles d'une cible, dans l'ordre où les proposer pour un domaine :
 * d'abord le modèle dédié au domaine (secteurs encadrés), puis ceux de son groupe, puis « tous domaines », puis les autres.
 */
export function templatesFor(target, domain) {
  const group = groupOf(domain)
  const rank = (t) => (domain && t.domaines?.includes(domain) ? 0
    : group && t.groupe === group && !t.domaines ? 1
    : !t.groupe ? 2 : 3)
  return TEMPLATES
    .filter(t => t.cible === target)
    .map((t, i) => ({ t, i, r: rank(t) }))
    .sort((a, b) => a.r - b.r || a.i - b.i)
    .map(x => ({ ...x.t, recommended: Boolean(domain) && x.r <= 1 }))
}

/**
 * Modèle par identifiant. « marques-mode~bijoux » = le modèle mode, préparé pour le domaine Bijoux
 * (nom de la séquence, domaine de l'inscription automatique et de l'aperçu).
 */
export function templateById(id) {
  const [base, slug] = String(id || '').split('~')
  const t = TEMPLATES.find(x => x.id === base)
  if (!t) return null
  if (!slug || !DOMAINS.some(d => d.slug === slug)) return t
  const label = domainLabel(slug).toLowerCase()
  const nom = t.cible === 'brand'
    ? `Marques ${label} · premier contact`
    : `Créateurs ${label} · ${t.canal === 'email' ? 'invitation' : 'DM Instagram'}`
  return { ...t, domaine: slug, nom: cap(nom) }
}

/* ───────── WhatsApp (envoi à la main, depuis le téléphone) ─────────
   Message court (moins de 60 mots), qui reprend l'accroche, une seule question à la fin ;
   vouvoiement pour une marque, tutoiement pour un créateur ; possibilité de refuser écrite dans le message.
   Aucun envoi automatique : le bouton de la fiche ouvre wa.me avec ce texte, l'humain relit et envoie. */
export const WHATSAPP_TEMPLATES = {
  brand: plain('Bonjour {prenom},\n{accroche}. Chez Fitted, nous sélectionnons pour {marque} des créateurs et créatrices {domaine} vérifiés, de 5 000 à 100 000 abonnés. Si ce n’est pas le sujet, un simple « non merci » suffit. Puis-je vous envoyer trois profils ?'),
  creator: plain('Salut {prenom} ! {accroche}. Chez Fitted, on met en relation des profils comme le tien avec des marques {domaine}. C’est gratuit et tu choisis tes collabs. Si ce n’est pas pour toi, dis-le simplement. Je t’envoie le lien ?'),
}
// Étape LinkedIn (Unipile) : court. Pas encore en relation → ce texte devient la note d'invitation (300 caractères,
// 200 sans abonnement payant). Le premier message direct reçoit une sortie polie s'il n'en a pas.
export const LINKEDIN_TEMPLATES = {
  brand: plain('Bonjour {prenom}, je travaille avec des marques {domaine} françaises et leurs créatrices. {marque} m’a tapé dans l’œil : ravie d’échanger avec vous ici.'),
  creator: plain('Salut {prenom} ! Je travaille avec des marques {domaine} françaises qui cherchent des profils comme le tien. Ravie d’échanger ici.'),
}
export const LINKEDIN_NOTE_MAX = 300
export const LINKEDIN_NOTE_FREE = 200
/** Message WhatsApp personnalisé pour une fiche (accroche de l'IA ou par règles, comme les séquences). */
export const whatsappText = (kind, p) => render(WHATSAPP_TEMPLATES[kind] || '', variablesOf(kind, p))
