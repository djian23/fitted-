// Modèles de séquences prêts à l'emploi + aperçu des messages côté navigateur.
// L'aperçu imite le worker : worker/textutils.py (render) et worker/outreach/sequences.py
// (accroche, variables, pied de message). Si le worker change, mettre ce fichier à jour.
import { DOMAINS, VARIABLES, domainLabel } from './domains'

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

// Mention ajoutée par le worker à la fin de chaque email de séquence
export const OPT_OUT = 'Si vous ne souhaitez plus recevoir nos messages, répondez simplement STOP.'

/* ───────── Variables ───────── */
const HINTS = {
  '{accroche}': {
    brand: 'Phrase d’ouverture écrite pour chaque marque à partir de sa fiche : publicité en cours, boutique en ligne, compte Instagram ou ville.',
    creator: 'Phrase d’ouverture écrite pour chaque créateur à partir de sa fiche : collaboration repérée, communauté engagée ou type de contenu.',
  },
  '{prenom}': {
    brand: 'Prénom du contact. Vide s’il n’est pas connu : « Bonjour {prenom}, » devient « Bonjour, ».',
    creator: 'Prénom lu dans le nom du profil. Vide s’il n’est pas lisible : « Bonjour {prenom}, » devient « Bonjour, ».',
  },
  '{nom}':     { brand: 'Nom de famille du contact, s’il est connu.', creator: 'Nom affiché sur le profil Instagram.' },
  '{marque}':  { brand: 'Nom de la marque.', creator: null },
  '{domaine}': { brand: 'Domaine de la marque, en minuscules (mode, beauté…).', creator: 'Domaine du créateur, en minuscules (mode, beauté…).' },
  '{ville}':   { brand: 'Ville de la marque, si elle est connue.', creator: 'Ville du créateur, si elle est connue.' },
  '{handle}':  { brand: 'Compte Instagram de la marque, avec le @.', creator: 'Compte Instagram du créateur, avec le @.' },
  '{site}':    { brand: 'Site web de la marque (ex. marque.fr).', creator: 'Site web indiqué sur le profil.' },
  '{abonnes}': { brand: null, creator: 'Nombre d’abonnés (ex. 18 400).' },
}
const ORDER = ['{accroche}', '{prenom}', '{marque}', '{domaine}', '{ville}', '{handle}', '{site}', '{nom}', '{abonnes}']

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

/* ───────── Accroche et variables (copie de worker/outreach/sequences.py) ───────── */
export function accroche(kind, p, label) {
  if (kind === 'brand') {
    const nom = p.nom || 'votre marque'
    if (p.a_pub_meta) return `J'ai vu que ${nom} fait déjà de la publicité sur Instagram et Facebook`
    if (p.est_ecommerce && p.domaine) return `J'ai découvert votre boutique en ligne ${p.domaine}`
    if (p.instagram_handle) return `Je suis tombé sur votre compte Instagram @${p.instagram_handle}`
    return `J'ai découvert ${nom}` + (p.ville ? ` à ${p.ville}` : '')
  }
  const partners = p.marques_partenaires || []
  if (partners.length) return `J'ai vu ta collaboration avec @${partners[0]}`
  if (Number(p.engagement_rate || 0) >= 3) return "J'ai remarqué que ta communauté est vraiment engagée"
  return `J'ai découvert ton contenu ${label.toLowerCase()} sur Instagram`.replace('  ', ' ')
}

export function variablesOf(kind, p) {
  const slug = kind === 'brand' ? p.secteur : p.niche
  const label = slug ? domainLabel(slug) : ''
  const hook = accroche(kind, p, label)
  if (kind === 'brand') {
    return {
      prenom: p.prenom_decideur, nom: p.nom_decideur, marque: p.nom, domaine: label.toLowerCase(), ville: p.ville,
      site: p.domaine, accroche: hook, handle: p.instagram_handle ? `@${p.instagram_handle}` : '',
    }
  }
  const first = (p.nom || '').split(/\s+/).filter(Boolean)[0] || ''
  const prenom = /^\p{L}+$/u.test(first) && first.length >= 2 && first.length <= 15
    ? first[0].toUpperCase() + first.slice(1).toLowerCase() : ''
  return {
    prenom, nom: p.nom, marque: '', domaine: label.toLowerCase(), accroche: hook, ville: p.ville, site: p.website,
    handle: `@${p.instagram_handle}`,
    abonnes: p.followers ? String(p.followers).replace(/\B(?=(\d{3})+(?!\d))/g, ' ') : '',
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
}
const SAMPLE_CREATORS = {
  mode:      { nom: 'Léa Fontaine',   instagram_handle: 'lea.enmode',         ville: 'Lyon',        followers: 18400 },
  beaute:    { nom: 'Inès Morel',     instagram_handle: 'ines.routine',       ville: 'Nantes',      followers: 24700 },
  bijoux:    { nom: 'Chloé Garnier',  instagram_handle: 'chloe.et.ses.bijoux', ville: 'Paris',      followers: 12900 },
  lifestyle: { nom: 'Manon Leroy',    instagram_handle: 'manon.auquotidien',  ville: 'Marseille',   followers: 31200 },
  food:      { nom: 'Hugo Besson',    instagram_handle: 'hugo.cuisine',       ville: 'Bordeaux',    followers: 22100 },
  sport:     { nom: 'Sarah Colin',    instagram_handle: 'sarah.enmouvement',  ville: 'Lille',       followers: 15800 },
  maison:    { nom: 'Julie Perrin',   instagram_handle: 'julie.renove',       ville: 'Toulouse',    followers: 27500 },
  bienetre:  { nom: 'Emma Renaud',    instagram_handle: 'emma.respire',       ville: 'Montpellier', followers: 9600 },
  voyage:    { nom: 'Tom Lacroix',    instagram_handle: 'tom.enroute',        ville: 'Nice',        followers: 41300 },
  famille:   { nom: 'Pauline Roy',    instagram_handle: 'pauline.et.sa.tribu', ville: 'Rennes',     followers: 19900 },
  tech:      { nom: 'Nicolas Faure',  instagram_handle: 'nico.teste',         ville: 'Paris',       followers: 36800 },
  animaux:   { nom: 'Clara Michel',   instagram_handle: 'clara.et.pixel',     ville: 'Strasbourg',  followers: 14200 },
}
// Domaines sans fiche d'exemple dédiée : une marque et un créateur neutres (le domaine affiché reste le bon)
const SAMPLE_BRAND_DEFAULT   = { nom: 'Atelier Belvédère', domaine: 'atelier-belvedere.fr', instagram_handle: 'atelierbelvedere', ville: 'Lyon' }
const SAMPLE_CREATOR_DEFAULT = { nom: 'Camille Dubois', instagram_handle: 'camille.partage', ville: 'Lyon', followers: 21300 }

// Plusieurs fiches types : l'accroche et les variables changent selon ce que l'on sait du prospect
export const SAMPLE_PROFILES = {
  brand: [
    { id: 'pub',      label: 'Marque qui fait déjà de la publicité',
      build: b => ({ ...b, a_pub_meta: true, est_ecommerce: true, prenom_decideur: 'Camille', nom_decideur: 'Martin' }) },
    { id: 'boutique', label: 'Boutique en ligne, prénom inconnu',
      build: b => ({ ...b, est_ecommerce: true }) },
    { id: 'insta',    label: 'Compte Instagram seulement',
      build: b => ({ nom: b.nom, instagram_handle: b.instagram_handle, ville: b.ville, prenom_decideur: 'Camille' }) },
    { id: 'peu',      label: 'Fiche presque vide',
      build: b => ({ nom: b.nom, ville: b.ville }) },
  ],
  creator: [
    { id: 'collab', label: 'A déjà collaboré avec une marque',
      build: (c, b) => ({ ...c, engagement_rate: 4.1, marques_partenaires: [b.instagram_handle] }) },
    { id: 'engage', label: 'Communauté engagée',
      build: c => ({ ...c, engagement_rate: 4.6 }) },
    { id: 'peu',    label: 'Fiche presque vide, prénom illisible',
      build: c => ({ nom: c.instagram_handle, instagram_handle: c.instagram_handle, engagement_rate: 1.4 }) },
  ],
}

/** Prospect fictif pour l'aperçu : { name, email, vars }. */
export function sampleProspect(kind, domain, profileId) {
  const slug = DOMAINS.some(d => d.slug === domain) ? domain : 'mode'
  const profiles = SAMPLE_PROFILES[kind]
  const profile = profiles.find(x => x.id === profileId) || profiles[0]
  const brand = SAMPLE_BRANDS[slug] || SAMPLE_BRAND_DEFAULT, creator = SAMPLE_CREATORS[slug] || SAMPLE_CREATOR_DEFAULT
  if (kind === 'brand') {
    const p = { ...profile.build(brand), secteur: slug }
    const vars = variablesOf('brand', p)
    return { vars, name: [vars.prenom, vars.nom].filter(Boolean).join(' ') || p.nom, email: `contact@${brand.domaine}` }
  }
  const p = { ...profile.build(creator, brand), niche: slug }
  const vars = variablesOf('creator', p)
  return { vars, name: vars.prenom || p.nom, email: `${creator.instagram_handle.replace(/\./g, '')}@exemple.fr` }
}

/* ───────── Bibliothèque de modèles ─────────
   Marques : vouvoiement (comme l'accroche du worker). Créateurs : tutoiement.
   {accroche} n'a pas de point final : on écrit « {accroche}. »
   Une seule question par message, à la fin. Aucun tarif, chiffre de résultat ou nom de client. */

const FITTED_MARQUES = 'Fitted met en relation les marques avec des micro-influenceurs vérifiés (5 000 à 100 000 abonnés).'

// Apostrophes droites dans les messages, comme l'accroche et la mention ajoutées par le worker
const plain = (s) => s.replace(/’/g, "'")
const email = (subject, body, delay_days = 0) => ({ subject: plain(subject), body: plain(body), delay_days })

// Relance J+4 (marques) : on propose quelque chose de concret, des profils à regarder
const relanceMarque = (profils) => email('', `Bonjour {prenom},

Je reviens vers vous au sujet de {marque}. Pour que ce soit concret, je peux vous envoyer quelques profils de ${profils}

Souhaitez-vous que je vous les envoie ?`, 4)

// Dernier message J+8 (marques) : on ferme la porte poliment
const dernierMarque = (moment) => email('', `Bonjour {prenom},

Dernier message de ma part, je ne veux pas encombrer votre boîte mail. Si travailler avec des micro-influenceurs n’est pas d’actualité pour {marque}, aucun souci.

Si le sujet revient plus tard, par exemple pour ${moment}, il suffit de répondre à cet email. Préférez-vous que je vous recontacte dans quelques mois ?`, 4)

const relanceCreateur = (suite) => email('', `Bonjour {prenom},

Je me permets de te relancer, au cas où mon message serait passé entre deux notifications. ${suite}

Tu veux que je t’envoie le lien d’inscription ?`, 5)

const dernierCreateur = email('', `Bonjour {prenom},

Dernier message de ma part, promis. Si ce n’est pas le bon moment pour toi, aucun souci.

L’inscription sur Fitted reste gratuite, et il suffit de répondre à cet email le jour où tu veux essayer. Tu préfères que je te recontacte dans quelques mois ?`, 4)

export const TEMPLATES = [
  /* ── Marques ── */
  {
    id: 'marques-generique', cible: 'brand', canal: 'email', domaine: null,
    titre: 'Marques · tous domaines',
    resume: 'Présente Fitted à n’importe quelle marque, puis propose d’envoyer des profils de créateurs.',
    nom: 'Marques · premier contact',
    steps: [
      email('Des créateurs vérifiés pour {marque}', `Bonjour {prenom},

{accroche}. Je vous écris parce que {marque} pourrait plaire aux communautés des créateurs que nous accompagnons.

${FITTED_MARQUES} Concrètement, nous vous proposons des créateurs {domaine} dont la communauté ressemble à vos clients, et vous choisissez ceux avec qui vous avez envie de travailler.

Auriez-vous 15 minutes cette semaine pour en parler ?`),
      relanceMarque('créateurs {domaine} vérifiés qui correspondent à votre univers, sans engagement de votre part.'),
      dernierMarque('un lancement'),
    ],
  },
  {
    id: 'marques-mode', cible: 'brand', canal: 'email', domaine: 'mode',
    titre: 'Marques de mode',
    resume: 'L’enjeu : montrer les pièces portées, sur de vraies silhouettes, à chaque collection.',
    nom: 'Marques mode · premier contact',
    steps: [
      email('{marque} portée par des créateurs mode', `Bonjour {prenom},

{accroche}. En mode, on se décide plus facilement pour une pièce quand on l’a vue portée, sur une vraie silhouette et dans un style qui nous ressemble.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs mode dont la communauté correspond à votre clientèle, pour une nouvelle collection comme pour vos pièces phares.

Seriez-vous disponible 15 minutes cette semaine pour en discuter ?`),
      relanceMarque('créateurs mode vérifiés, avec leur style et le type de contenu qu’ils publient : looks portés, essayages, idées de tenues.'),
      dernierMarque('une nouvelle collection'),
    ],
  },
  {
    id: 'marques-beaute', cible: 'brand', canal: 'email', domaine: 'beaute',
    titre: 'Marques de beauté',
    resume: 'L’enjeu : la confiance. Un soin testé et montré par quelqu’un que l’on suit.',
    nom: 'Marques beauté · premier contact',
    steps: [
      email('Des créateurs beauté pour faire tester {marque}', `Bonjour {prenom},

{accroche}. En beauté, tout repose sur la confiance : on essaie un soin parce que quelqu’un que l’on suit l’a testé, a montré la texture et donné un avis sincère.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs beauté dont la communauté correspond à votre clientèle : type de peau, routine, attention portée aux compositions.

Auriez-vous 15 minutes cette semaine pour que je vous présente la démarche ?`),
      relanceMarque('créateurs beauté vérifiés, avec le type de contenu qu’ils publient : routines, tests de produits, avis détaillés.'),
      dernierMarque('un lancement de produit'),
    ],
  },
  {
    id: 'marques-bijoux', cible: 'brand', canal: 'email', domaine: 'bijoux',
    titre: 'Bijoux & accessoires',
    resume: 'L’enjeu : voir la pièce portée, au détail près, et donner des idées de cadeaux.',
    nom: 'Marques bijoux · premier contact',
    steps: [
      email('{marque} portée au quotidien par des créateurs', `Bonjour {prenom},

{accroche}. Un bijou ou un accessoire se choisit au détail près : on a besoin de le voir porté, associé à une tenue, pour s’imaginer avec ou avoir envie de l’offrir.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs dont le style met vos pièces en valeur et dont la communauté correspond à votre clientèle, y compris à l’approche des périodes de cadeaux.

Seriez-vous disponible 15 minutes cette semaine pour en parler ?`),
      relanceMarque('créateurs vérifiés dont le style s’accorde avec vos pièces : photos portées, associations avec une tenue, idées de cadeaux.'),
      dernierMarque('une période de cadeaux'),
    ],
  },
  {
    id: 'marques-food', cible: 'brand', canal: 'email', domaine: 'food',
    titre: 'Marques food',
    resume: 'L’enjeu : donner envie de goûter, avec des recettes, des dégustations et des créateurs locaux.',
    nom: 'Marques food · premier contact',
    steps: [
      email('Faire goûter {marque} à de nouvelles communautés', `Bonjour {prenom},

{accroche}. En food, tout part de l’envie : une recette, une dégustation filmée ou une adresse partagée par quelqu’un que l’on suit, et on a envie d’essayer à son tour.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs food dont la communauté correspond à vos clients, y compris des créateurs locaux si vous cherchez à toucher une ville précise.

Auriez-vous 15 minutes cette semaine pour en discuter ?`),
      relanceMarque('créateurs food vérifiés, avec le type de contenu qu’ils publient : recettes, dégustations, bonnes adresses.'),
      dernierMarque('une nouveauté à faire goûter'),
    ],
  },
  {
    id: 'marques-sport', cible: 'brand', canal: 'email', domaine: 'sport',
    titre: 'Sport & fitness',
    resume: 'L’enjeu : la preuve par la pratique. Un produit testé à l’entraînement.',
    nom: 'Marques sport · premier contact',
    steps: [
      email('{marque} testée par des créateurs sport', `Bonjour {prenom},

{accroche}. Dans le sport, on fait confiance à ceux qui pratiquent : un produit testé à l’entraînement, séance après séance, parle davantage qu’une fiche produit.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs sport et fitness dont la discipline et la communauté correspondent à vos clients : running, musculation, yoga, selon votre univers.

Seriez-vous disponible 15 minutes cette semaine pour en parler ?`),
      relanceMarque('créateurs sport vérifiés, avec leur discipline et le type de contenu qu’ils publient : séances, tests de matériel, conseils d’entraînement.'),
      dernierMarque('une nouvelle gamme'),
    ],
  },
  {
    id: 'marques-maison', cible: 'brand', canal: 'email', domaine: 'maison',
    titre: 'Maison & déco',
    resume: 'L’enjeu : aider à se projeter, en montrant l’objet dans un vrai intérieur.',
    nom: 'Marques maison · premier contact',
    steps: [
      email('{marque} dans de vrais intérieurs', `Bonjour {prenom},

{accroche}. En déco, on a besoin de se projeter : voir un objet ou un meuble dans un vrai intérieur, avec sa lumière et ses proportions, aide à se décider.

${FITTED_MARQUES} Pour {marque}, nous sélectionnons des créateurs maison et déco dont le style d’intérieur et la communauté correspondent à votre clientèle.

Auriez-vous 15 minutes cette semaine pour en discuter ?`),
      relanceMarque('créateurs maison et déco vérifiés, avec leur style d’intérieur et le type de contenu qu’ils publient : avant/après, visites, idées d’aménagement.'),
      dernierMarque('une nouvelle collection'),
    ],
  },

  /* ── Créateurs ── */
  {
    id: 'createurs-generique', cible: 'creator', canal: 'email', domaine: null,
    titre: 'Créateurs · tous domaines',
    resume: 'Invite un créateur à s’inscrire gratuitement, avec une relance et un dernier message.',
    nom: 'Créateurs · invitation',
    steps: [
      email('Des collaborations avec des marques qui te correspondent', `Bonjour {prenom},

{accroche}. Je te contacte de la part de Fitted : on met en relation des marques avec des micro-influenceurs vérifiés, entre 5 000 et 100 000 abonnés.

L’inscription est gratuite. Une fois ton profil créé, on te propose des collaborations avec des marques qui correspondent à ton univers {domaine}, et tu choisis celles qui te plaisent.

Tu veux que je t’envoie le lien d’inscription ?`),
      relanceCreateur('L’inscription sur Fitted est gratuite, et les collaborations proposées sont choisies pour correspondre à ton univers.'),
      dernierCreateur,
    ],
  },
  {
    id: 'createurs-mode', cible: 'creator', canal: 'email', domaine: 'mode',
    titre: 'Créateurs mode',
    resume: 'Parle de looks portés, d’essayages et de marques qui collent à son style.',
    nom: 'Créateurs mode · invitation',
    steps: [
      email('Des marques de mode à te présenter', `Bonjour {prenom},

{accroche}. Chez Fitted, on met en relation des créateurs mode vérifiés (5 000 à 100 000 abonnés) avec des marques qui cherchent des looks portés, des essayages et des idées de tenues.

L’inscription est gratuite. On te propose des marques qui correspondent à ton style, et tu choisis celles avec lesquelles tu as envie de travailler.

Tu veux que je t’envoie le lien d’inscription ?`),
      relanceCreateur('L’inscription sur Fitted est gratuite, et les marques de mode proposées sont choisies pour correspondre à ton style.'),
    ],
  },
  {
    id: 'createurs-beaute', cible: 'creator', canal: 'email', domaine: 'beaute',
    titre: 'Créateurs beauté',
    resume: 'Parle de routines, de tests de produits et d’avis sincères.',
    nom: 'Créateurs beauté · invitation',
    steps: [
      email('Des marques beauté à te présenter', `Bonjour {prenom},

{accroche}. Chez Fitted, on met en relation des créateurs beauté vérifiés (5 000 à 100 000 abonnés) avec des marques qui cherchent des avis sincères : routines, tests de produits, retours détaillés.

L’inscription est gratuite. On te propose des marques qui correspondent à ton univers et à ce que tu as envie de tester, et tu restes libre d’accepter ou de refuser chaque collaboration.

Tu veux que je t’envoie le lien d’inscription ?`),
      relanceCreateur('L’inscription sur Fitted est gratuite, et les marques beauté proposées sont choisies pour correspondre à ton univers.'),
    ],
  },
  {
    id: 'createurs-lifestyle', cible: 'creator', canal: 'email', domaine: 'lifestyle',
    titre: 'Créateurs lifestyle',
    resume: 'Parle de marques qui s’intègrent naturellement dans son quotidien.',
    nom: 'Créateurs lifestyle · invitation',
    steps: [
      email('Des marques qui collent à ton quotidien', `Bonjour {prenom},

{accroche}. Chez Fitted, on met en relation des créateurs lifestyle vérifiés (5 000 à 100 000 abonnés) avec des marques qui trouvent naturellement leur place dans un quotidien : maison, bien-être, mode, bonnes adresses.

L’inscription est gratuite. On te propose des marques qui correspondent à ton univers, pour que tes collaborations restent cohérentes avec ce que tu partages déjà.

Tu veux que je t’envoie le lien d’inscription ?`),
      relanceCreateur('L’inscription sur Fitted est gratuite, et les marques proposées sont choisies pour rester cohérentes avec ce que tu partages déjà.'),
    ],
  },
  {
    id: 'createurs-dm', cible: 'creator', canal: 'instagram_dm', domaine: null,
    titre: 'Créateurs · DM Instagram',
    resume: 'Version courte pour un message privé Instagram, avec une relance.',
    nom: 'Créateurs · DM Instagram',
    steps: [
      email('', 'Bonjour {prenom} ! {accroche}. Avec Fitted, on met en relation des créateurs vérifiés avec des marques qui leur correspondent, et l’inscription est gratuite. Je t’envoie le lien ?'),
      email('', 'Bonjour {prenom}, je me permets de te relancer au sujet de Fitted : des collaborations avec des marques qui correspondent à ton univers, et une inscription gratuite. Ça te dit que je t’envoie le lien ?', 5),
    ],
  },
]

export const templateById = (id) => TEMPLATES.find(t => t.id === id) || null
