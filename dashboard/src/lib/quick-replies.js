// Réponses rapides de la messagerie : « vous » pour les marques, « tu » pour les créateurs.
// Les variables ({prenom}, {marque}, {domaine}…) sont celles des modèles de séquence (templates.js).
import { render, variablesOf } from './templates'

// Lien d'inscription des créateurs (page publique Fitted)
export const SIGNUP_URL = 'https://fitted.fr'

const BRAND = [
  { id: 'creneau', label: 'Proposer un créneau',
    body: 'Bonjour {prenom},\n\nMerci pour votre retour, ravi que le sujet vous intéresse. Je vous propose un échange de 15 minutes pour comprendre vos besoins et vous présenter quelques créateurs {domaine} adaptés à {marque}.\n\nMardi à 11 h ou jeudi à 14 h, cela vous conviendrait ?' },
  { id: 'profils', label: 'Envoyer des profils',
    body: 'Bonjour {prenom},\n\nAvec plaisir. Je vous prépare une sélection de trois créateurs {domaine} vérifiés qui correspondent à l\'univers de {marque}, et je vous l\'envoie d\'ici demain.\n\nY a-t-il un produit ou une période que vous souhaitez mettre en avant ?' },
  { id: 'tarifs', label: 'Tarifs',
    body: 'Bonjour {prenom},\n\nMerci pour votre question. Le budget dépend du nombre de créateurs et des contenus attendus : nous établissons un devis clair et sans engagement après un court échange sur vos objectifs. Chaque collaboration est encadrée par un contrat écrit.\n\nSeriez-vous disponible cette semaine pour en parler 15 minutes ?' },
  { id: 'plus_tard', label: 'Pas maintenant',
    body: 'Bonjour {prenom},\n\nMerci pour votre retour, c\'est bien noté. Je reviendrai vers vous au moment indiqué, avec quelques profils adaptés à {marque}.\n\nD\'ici là, n\'hésitez pas à me répondre directement si le sujet revient plus tôt.' },
  { id: 'fonctionnement', label: 'Comment ça marche',
    body: 'Bonjour {prenom},\n\nBien sûr. Vous nous décrivez votre besoin, nous vous proposons trois à cinq créateurs vérifiés dont l\'audience ressemble à vos clients, vous choisissez, et nous encadrons chaque collaboration par un contrat écrit jusqu\'à la publication.\n\nVoulez-vous que je vous envoie une première sélection pour {marque} ?' },
]

const CREATOR = [
  { id: 'inscription', label: 'Lien d’inscription',
    body: `Salut {prenom},\n\nSuper, ravi que ça te plaise ! Voici le lien pour créer ton profil, ça prend quelques minutes : ${SIGNUP_URL}\n\nL'inscription est gratuite et tu choisis les collaborations que tu acceptes. Dis-moi si tu as la moindre question.` },
  { id: 'fonctionnement', label: 'Comment ça marche',
    body: `Salut {prenom},\n\nC'est simple : tu crées ton profil gratuitement, on te propose des collaborations avec des marques {domaine} qui collent à ton contenu, et tu choisis celles que tu acceptes. Chaque collab est encadrée par un contrat écrit.\n\nTu peux t'inscrire ici : ${SIGNUP_URL}` },
  { id: 'tarifs', label: 'Rémunération',
    body: 'Salut {prenom},\n\nBonne question ! La rémunération dépend de la marque et des contenus demandés. Elle est toujours fixée dans le contrat avant de commencer, et tu restes libre d\'accepter ou non.\n\nJe t\'envoie le lien pour créer ton profil ?' },
  { id: 'plus_tard', label: 'Pas maintenant',
    body: 'Salut {prenom},\n\nAucun souci, c\'est noté ! Je reviendrai vers toi plus tard. Si tu veux t\'inscrire avant, réponds simplement à ce message.' },
]

/** Réponses rapides d'un prospect, la plus adaptée au dernier message reçu en premier. */
export function quickReplies(kind, prospect, suggested) {
  const list = kind === 'brand' ? BRAND : CREATOR
  const vars = variablesOf(kind, prospect || {})
  const out = list.map(q => ({ ...q, text: render(q.body, vars), suggested: q.id === suggested }))
  return out.sort((a, b) => b.suggested - a.suggested)
}
