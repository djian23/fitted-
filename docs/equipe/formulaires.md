# Formulaires de qualification

*Note de conception du module Formulaires du CRM, 4 décembre 2026. Ce document n'est pas un avis juridique.*

---

## 1. Pourquoi un formulaire qualifie mieux qu'un email

Une réponse à un email de prospection est une phrase libre : « pourquoi pas, appelez-moi », « quels sont vos tarifs ? ». Il faut ensuite un appel pour savoir s'il y a un budget, une date, un décideur. Un formulaire court règle trois problèmes à la fois.

1. **Moins d'effort pour répondre.** Cliquer sur « Dans les 3 mois » demande moins d'effort que de rédiger un email. Sur mobile, une question par écran se remplit au pouce en deux minutes. La marque n'a pas à se demander quoi écrire.
2. **Des réponses structurées.** Le budget arrive dans une tranche connue et le délai dans une liste fermée. Le CRM peut alors remplir seul le montant estimé de l'affaire, la date de signature prévue, le téléphone et le site, sans ressaisie.
3. **Un score immédiat.** Chaque réponse rapporte des points. Une marque qui veut lancer ce mois-ci avec 8 000 € et 6 créateurs remonte tout de suite en tête de la liste « À faire », avec une tâche « Rappeler sous 24 h ». Le délai de rappel est le premier facteur de conversion d'un lead entrant.

Le formulaire ne remplace pas l'email : l'email ouvre la conversation, le formulaire la qualifie. On l'envoie quand le prospect a montré un intérêt (« dites-m'en plus ») ou dans une relance courte (« 2 minutes pour nous dire ce que vous cherchez »).

## 2. Les parcours

### Marque prospectée (lien personnel)
1. Dans la fiche, « Envoyer le formulaire » propose un email déjà rédigé, au vouvoiement, modifiable. Il part par la file d'envoi habituelle, avec la signature de la boîte et sans pied STOP, comme un email écrit à la main. Une relance de séquence peut aussi contenir `{lien_formulaire}`.
2. La marque ouvre un lien personnel `/f/<jeton>`. Ce qu'on sait déjà est pré-rempli : nom, email, téléphone, site.
3. À l'envoi des réponses, la fiche est mise à jour, le score est calculé, les relances s'arrêtent et, si le score est élevé, une tâche et une alerte sont créées.

### Créateur (lien personnel ou public)
Même parcours au tutoiement, avec le formulaire « Inscription créateur » : niche, ville, réseaux et abonnés, contenus, tarifs indicatifs, disponibilités, kit média, consentement.

### Lead entrant (lien public)
Le lien générique `/f/public/marques` (ou `/f/public/createurs`) se met sur fitted.fr ou dans la bio Instagram. À l'envoi des réponses :
- le CRM cherche une fiche existante, par email, puis par domaine du site ou de l'adresse (hors messageries grand public), puis par compte Instagram ;
- s'il en trouve une, il complète cette fiche ; sinon, il crée un prospect avec la source « formulaire » ;
- si le contact est dans la liste d'exclusion, la réponse est gardée et signalée, mais rien n'est automatisé (ni fiche, ni tâche, ni séquence). Quelqu'un décide à la main.

### Client (brief de campagne)
Une marque cliente reçoit le « Brief de campagne » : produit, messages clés, dates, livrables, budget. Il n'y a pas de score. Une tâche « Lire le brief » est créée à chaque réponse.

## 3. Questions et score

Chaque question a un type : texte court, texte long, choix unique, choix multiple, nombre, tranche, date, email, téléphone, URL ou case de consentement. Elle peut aussi avoir :
- une option « obligatoire » ;
- une **correspondance** vers un champ du CRM ;
- des **points** par réponse.

Le score est la somme des points obtenus divisée par le maximum possible, ramenée sur 100. Au-dessus du seuil du formulaire (60 par défaut), le lead est « chaud ».

Qualification marque (9 écrans, environ 2 minutes) :

| Question | Réponses et points | Champ du CRM |
|---|---|---|
| Objectif (+ produit à mettre en avant) | ventes, lancement, contenus pour pubs 3 · notoriété 2 | journal |
| Budget par campagne | < 1 000 € 0 · 1-3 k€ 2 · 3-8 k€ 4 · 8-20 k€ 5 · > 20 k€ 5 · ne sait pas 1 | `montant_estime` (milieu de la tranche) |
| Délai | ce mois-ci 5 · 3 mois 3 · plus tard 1 · pas de date 0 | `signature_prevue` (aujourd'hui + 15, 60 ou 150 jours) |
| Nombre de créateurs | 1-2 1 · 3-5 3 · 6-10 4 · > 10 4 | |
| Déjà travaillé avec des influenceurs | régulièrement 2 · une fois 2 · jamais 1 | |
| Plateformes | 1 point par plateforme, 2 au plus | |
| Rôle | dirigeant 3 · marketing 2 · autre 1 | journal (et contact) |
| Coordonnées | nom de la marque, prénom et nom, email, téléphone, site | `nom`, `prenom_decideur`/`nom_decideur`, `email_decideur`, `telephone`, `domaine` |
| Préférence de contact et créneau, consentement | | titre de la tâche de rappel |

Les points sont modifiables dans l'éditeur. Ils pèsent surtout le **budget** et le **délai** (10 points sur 25), parce que ce sont les deux informations qui manquent le plus après un premier échange.

**Mise à jour de la fiche sans écraser une saisie manuelle.** Un champ du CRM n'est rempli que s'il est vide. S'il contient déjà une autre valeur, elle est conservée et l'écart est écrit dans le journal de la fiche (« budget indiqué 5 500 €, montant saisi 4 500 € conservé »).

**Effets d'une réponse :**
- les séquences en cours passent à « A répondu », comme pour une réponse par email ;
- le statut passe au moins à « Répondu » (un client signé ou inscrit garde son statut) ;
- si le lead est chaud : une tâche « Rappeler sous 24 h » avec la préférence et le créneau indiqués, un badge sur le menu Formulaires et une ligne dans la Vue d'ensemble jusqu'à ce que quelqu'un la marque comme vue.

## 4. Cadre RGPD

- **Base légale.** Pour une marque, c'est l'intérêt légitime : prospection B2B en rapport avec le métier de la personne. Pour un créateur et pour un lead entrant, c'est le consentement, donné par une case obligatoire non pré-cochée.
- **Information.** Chaque page de formulaire indique :
  - la finalité : qualifier le projet et recontacter ;
  - la durée de conservation : 3 ans après le dernier échange ;
  - le droit d'opposition, d'accès et d'effacement, en répondant STOP ou en écrivant à l'adresse de la boîte connectée.
- **Minimisation.**
  - L'adresse IP n'est pas conservée : on garde seulement son empreinte salée, qui sert à limiter les envois par adresse.
  - Le lien personnel n'est jamais stocké : seule l'empreinte SHA-256 du jeton est en base. Dans la copie des emails envoyés, le jeton est masqué une fois l'email parti.
- **Effacement.** Supprimer une fiche supprime ses liens et ses réponses. La liste d'exclusion est vérifiée avant chaque envoi, et à chaque lead entrant.
- **Formulaires de contact des sites.** On n'y envoie **jamais** rien automatiquement : c'est du spam, ces formulaires sont protégés par des captchas et leurs conditions d'utilisation l'interdisent. La fiche propose seulement d'ouvrir la page contact et de copier un message déjà rédigé ; c'est une personne qui l'envoie.

## 5. Indicateurs suivis

- Pour chaque formulaire, l'entonnoir :
  - envoyés ;
  - ouverts ;
  - commencés ;
  - complétés.

  On suit aussi le taux de complétion (complétés sur envoyés) et le score moyen.
- Le nombre de leads entrants par le lien public, et la part de leads chauds.
- La durée de remplissage, qui sert à repérer une question qui bloque.
- À suivre ensuite :
  - délai entre la réponse et le rappel ;
  - part des leads chauds qui obtiennent un rendez-vous ou signent.

  Ce dernier chiffre sert à recalibrer les points.

## 6. Limites

- **Le score est déclaratif.** Une marque peut cocher « plus de 20 000 € » par optimisme. Le score trie les rappels ; il ne remplace pas l'appel.
- **Le suivi d'ouverture ne voit que le lien.** Il compte les visites de la page, pas les ouvertures de l'email. Un antivirus de messagerie qui visite les liens peut aussi compter une ouverture.
- **L'anti-spam est volontairement simple.** Il repose sur un champ piège, 5 envois par heure et par adresse IP, et 3 secondes minimum de remplissage. Un robot motivé passera ; un captcha serait l'étape suivante, mais il ajoute une dépendance et de la friction.
- **Les correspondances couvrent les champs actuels des fiches.** Le rôle de la personne va dans le journal de la fiche, en attendant la table des contacts.
- **Un lien personnel ne sert qu'une fois et expire après 60 jours.** Après, la page propose le lien public du même formulaire s'il est ouvert.
- **Le lien d'une relance de séquence est créé au moment de l'envoi.** Pour un même prospect, chaque relance qui contient `{lien_formulaire}` crée donc son propre lien.
