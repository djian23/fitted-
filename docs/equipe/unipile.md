# Messageries LinkedIn, Instagram et WhatsApp (Unipile)

*Guide d'équipe, 4 décembre 2026. Il décrit ce que fait le CRM avec Unipile, ce qu'il faut régler, et ce qui reste manuel.*

---

## 0. En bref

- **Unipile** est un service payant qui relie au CRM un compte LinkedIn, un compte Instagram et un numéro WhatsApp. Le CRM s'en sert pour envoyer des messages depuis les séquences, recevoir les réponses dans la boîte de réception et chercher des marques et leurs décideurs sur LinkedIn.
- **Coût** : 49 € HT par mois jusqu'à 10 comptes connectés. Une personne avec LinkedIn, Instagram et WhatsApp compte pour 3 comptes. Un compte déconnecté compte quand même. Essai gratuit de 7 jours, sans carte bancaire. Tarifs relevés sur la page officielle le 4 décembre 2026 : https://www.unipile.com/pricing-api/
- **Risque** : LinkedIn, Instagram et WhatsApp interdisent l'automatisation dans leurs conditions d'utilisation. Un compte peut être restreint ou bloqué. Le CRM limite les volumes, mais le risque n'est jamais nul. Utilise un compte que tu peux te permettre de perdre quelques jours.
- **Rien ne part sans toi** : aucun message n'est envoyé tant qu'une séquence n'est pas lancée sur un prospect. WhatsApp reste manuel par défaut.

---

## 1. Mise en place (une seule fois)

### 1.1 Créer le compte Unipile

1. Va sur https://dashboard.unipile.com et crée un compte. L'essai de 7 jours démarre.
2. Dans le tableau de bord Unipile, relève :
   - le **DSN**, de la forme `apiXX.unipile.com:PORT` ;
   - une **clé d'API** (menu « Access Tokens »).
3. Le CRM utilise l'**API v1** d'Unipile (`https://{DSN}/api/v1/...`, en-tête `X-API-KEY`).

### 1.2 Enregistrer le DSN et la clé dans le CRM

Réglages → **Messageries (Unipile)** → carte « Clé Unipile » :

1. colle le DSN et la clé, puis **Enregistrer** ;
2. le CRM vérifie la clé (lecture de la liste des comptes). Si elle est refusée, rien n'est enregistré ;
3. il crée ensuite **trois webhooks** chez Unipile, sans doublon si tu enregistres plusieurs fois :
   - `messaging` : nouveaux messages ;
   - `users` : invitation LinkedIn acceptée ;
   - `account_status` : compte déconnecté, à reconnecter, etc.

Chaque webhook envoie l'en-tête `Content-Type: application/json` et un en-tête secret `Unipile-Auth`, généré par le CRM. Les appels qui n'ont pas ce secret sont refusés (401).

Les clés sont chiffrées dans la base, comme les autres clés du CRM. En dépannage, le CRM lit aussi les variables d'environnement `UNIPILE_DSN` et `UNIPILE_API_KEY`.

**Adresse publique** : Unipile doit pouvoir joindre l'API du CRM. Sur Railway, c'est automatique (`RAILWAY_PUBLIC_DOMAIN`). En local, les webhooks ne peuvent pas arriver. Le CRM relève alors les messages tout seul toutes les 10 minutes (voir § 3.2).

### 1.3 Connecter les comptes

Même page, carte « Connecter un compte » : un bouton par réseau (**LinkedIn**, **Instagram**, **WhatsApp**).

1. Le bouton ouvre la page de connexion d'Unipile (lien hébergé, valable 1 heure). Tu y saisis tes identifiants, ou tu scannes le QR code pour WhatsApp. Le CRM ne voit jamais ton mot de passe.
2. À la fin, tu reviens sur Réglages → Messageries. Le compte apparaît avec son état.
3. Un compte à la fois par réseau : connecte d'abord LinkedIn, vérifie qu'il est « Connecté », puis passe au suivant.

Si un compte passe en « À reconnecter » (mot de passe changé, vérification demandée par LinkedIn…), clique **Reconnecter** sur sa carte. Pendant ce temps, ses envois sont en pause.

**Synchroniser** relit la liste des comptes chez Unipile, par exemple si tu as connecté un compte directement depuis leur tableau de bord.

---

## 2. Envois depuis les séquences

### 2.1 Choisir le canal d'une étape

Dans l'éditeur de séquence, chaque étape a un canal : email, **LinkedIn**, **Instagram** (séquences créateurs) ou **WhatsApp**. Une séquence peut mélanger les canaux, par exemple « invitation LinkedIn, message LinkedIn, puis email ».

### 2.2 LinkedIn

À chaque étape LinkedIn, le CRM procède ainsi :

1. Il lit le profil de la personne : le contact principal de la marque, ou à défaut le lien LinkedIn de la fiche.
2. **Relation de 1er niveau** : il envoie un message.
3. **Sinon** : il envoie une **invitation avec une note**. La note fait 300 caractères au plus, ou 200 sans abonnement LinkedIn payant. L'éditeur affiche un compteur.
4. L'étape LinkedIn suivante **attend l'acceptation**, pendant « Attendre l'acceptation » jours au plus (14 par défaut, réglable de 1 à 30). Si l'invitation n'est pas acceptée à temps, l'étape est passée et une note l'indique dans l'historique du prospect. Les étapes email continuent normalement.
5. Pas d'InMail : le CRM n'en envoie jamais.

L'acceptation est détectée par le webhook `users`. À défaut, le CRM relit les relations LinkedIn toutes les 3 à 7 heures, à un moment tiré au hasard.

### 2.3 Instagram

Les DM des séquences créateurs passent par Unipile si un compte Instagram y est connecté. Sinon, l'ancien envoi par instagrapi reste utilisé, avec ses propres limites.

### 2.4 WhatsApp

- **Par défaut, WhatsApp reste manuel.** Le CRM prépare le message et le bouton ouvre WhatsApp sur ton téléphone. C'est toi qui envoies.
- Une étape WhatsApp peut être cochée « Envoyer automatiquement ». Ce n'est possible que dans une **séquence marques**, et l'envoi ne part que vers un **numéro publié par la marque** (sur son site ou sa fiche). Jamais vers un numéro personnel.
- Aucun envoi automatique dans les 24 heures qui suivent la connexion du numéro.

### 2.5 Quotas par compte et par jour

| Action | Par défaut | Plafond |
|---|---|---|
| Invitations LinkedIn | 20 / jour | 80 |
| Messages LinkedIn | 40 / jour | 100 |
| DM Instagram | 20 / jour et 8 / heure | 80 / jour, 10 / heure |
| Nouvelles conversations WhatsApp | 10 / jour | 30 |

- Les quotas se règlent sur la carte de chaque compte, sans jamais dépasser le plafond.
- **Montée en charge** : pendant les 7 jours qui suivent la connexion d'un compte, ses quotas sont divisés par deux.
- Consultations LinkedIn : 80 profils et 80 pages entreprise par jour au plus. Recherches : 1 000 résultats par jour, 2 500 avec Sales Navigator.
- Quand un quota est atteint, les envois reprennent le jour ouvré suivant, sans rien perdre.

### 2.6 Quand les messages partent

- **Jours ouvrés seulement, de 9 h à 18 h, heure de Paris.** Les jours fériés sont exclus.
- Quelques envois par passage et par compte, espacés au hasard de 20 à 90 secondes. Entre deux passages d'un même compte : 4 à 15 minutes.
- La **liste d'exclusion** est relue juste avant chaque envoi : adresse, domaine, compte Instagram, profil LinkedIn ou numéro WhatsApp.
- Le premier message de chaque canal reçoit une phrase de sortie polie s'il n'en contient pas déjà une : « Si ce n'est pas le bon moment, dites-le-moi simplement. » aux marques, « dis-le-moi » aux créateurs.
- Écris des messages courts : 2 à 4 phrases, une seule question.

### 2.7 Pauses automatiques

| Ce qui arrive | Ce que fait le CRM |
|---|---|
| Compte déconnecté, mot de passe changé, vérification demandée | Pause du compte, alerte dans Réglages, bouton **Reconnecter** |
| LinkedIn signale une restriction | Pause de 72 heures |
| Quota du réseau atteint (invitations de la semaine, etc.) | L'action attend le lendemain ou la semaine suivante |
| Destinataire introuvable ou qui refuse les messages | Étape passée pour ce prospect, note dans son historique |
| Erreur passagère (réseau, serveur Unipile) | Nouvel essai au passage suivant |

Une pause se lève toute seule à son échéance. Tu peux aussi la lever avec **Reprendre** sur la carte du compte.

---

## 3. Réponses dans la boîte de réception

### 3.1 Ce qui arrive

- Une réponse sur LinkedIn, Instagram ou WhatsApp est **rattachée au prospect connu** : la conversation déjà ouverte, sinon le profil LinkedIn, le compte Instagram ou le numéro WhatsApp.
- **Un message d'un inconnu est ignoré.** Le CRM ne crée jamais de fiche à partir d'un message reçu.
- Les messages envoyés par ton propre compte (depuis ton téléphone par exemple) ne sont pas pris pour des réponses.
- Une réponse est traitée comme une réponse à un email :
  - la séquence s'arrête ;
  - le message est classé (intéressé, pas maintenant, refus…) ;
  - une tâche « Répondre à X (LinkedIn) » est créée.
- Une réponse **STOP**, ou une demande de ne plus être contacté, ajoute le profil LinkedIn ou le numéro WhatsApp à la liste d'exclusion.

### 3.2 Si les webhooks n'arrivent pas

Toutes les 10 minutes environ, le CRM relit chez Unipile les messages reçus depuis le dernier passage. Il relit aussi les relations LinkedIn toutes les 3 à 7 heures. Les doublons sont écartés.

### 3.3 Répondre

Dans la boîte de réception, filtre **LinkedIn** pour ne voir que ces fils. Le fil d'un prospect mélange email, LinkedIn, Instagram et WhatsApp. Quand tu réponds, le CRM propose par défaut la conversation où la personne t'a écrit. Le message part par Unipile dans la minute.

---

## 4. Prospecteur LinkedIn

### 4.1 Recherche de marques

Recherche → source **LinkedIn**. Elle n'est jamais cochée par défaut.

- Options :
  - **effectif** : de 1 à 10 salariés jusqu'à 501 à 1 000 ;
  - « **Chercher aussi les décideurs** ».
- Le CRM cherche des entreprises avec les mots-clés du domaine et la ville. Il utilise Sales Navigator si ton compte l'a, sinon la recherche classique.
- Il lit la page entreprise : site, secteur, effectif, siège.
- **Dédoublonnage** : par domaine du site, puis par URL LinkedIn de l'entreprise, puis par nom. Une fiche déjà connue est complétée. Un champ que tu as rempli à la main n'est jamais remplacé.
- La liste d'exclusion est respectée.

### 4.2 Décideurs

- Sur la fiche d'une marque, bloc Contacts : bouton **Trouver les décideurs LinkedIn**. Le CRM cherche les fondateurs, CEO, responsables marketing, communication, partenariats et influence de l'entreprise, et les ajoute comme contacts (source LinkedIn). Le plus pertinent devient contact principal s'il n'y en a pas.
- En lot : coche « Chercher aussi les décideurs » dans la recherche LinkedIn.
- Les plafonds du jour (pages profil et recherches) s'appliquent. Une fois atteints, le bouton répond « Réessaie demain ».

---

## 5. Bonnes pratiques

- Commence avec les quotas par défaut, et n'augmente qu'après deux semaines sans alerte.
- Un profil LinkedIn complet et ancien (photo, poste, plus de 100 relations) supporte mieux les invitations.
- Personnalise la note d'invitation : une phrase sur la marque, aucun lien, aucun pitch.
- Retire les invitations restées sans réponse depuis plus d'un mois, directement sur LinkedIn : un grand nombre d'invitations en attente ressemble à de l'automatisation.
- Ne te connecte pas au même compte depuis plusieurs outils d'automatisation à la fois.
- Garde WhatsApp en manuel, sauf pour les numéros professionnels publiés par les marques.

---

## 6. Ce qui reste manuel

- créer le compte Unipile et payer l'abonnement après l'essai ;
- connecter et reconnecter les comptes, valider les vérifications demandées par LinkedIn, Instagram ou WhatsApp ;
- les messages WhatsApp, sauf étapes cochées « Envoyer automatiquement » ;
- retirer les vieilles invitations LinkedIn en attente ;
- répondre aux messages (le CRM crée la tâche, il ne répond jamais seul).

---

## 7. Mode démo

En mode démo, trois comptes fictifs sont connectés (LinkedIn, Instagram, WhatsApp, en `.demo`). Le mode démo contient aussi :

- la séquence « Décideurs · LinkedIn puis email » ;
- le fil LinkedIn de Maison Albâtre : invitation acceptée, message, réponse positive ;
- une invitation en attente pour Atelier Ondine.

Les boutons « Connecter » et « Trouver les décideurs » répondent avec des données fictives. Rien n'est envoyé et aucun appel n'est fait à Unipile.

---

## 8. Pour les développeurs

| Fichier | Rôle |
|---|---|
| `worker/unipile.py` = `api/unipile.py` (copies identiques, vérifiées par un test) | Client HTTP API v1, tri des erreurs (compte / quota / destinataire / passagère), quotas, lecture des webhooks, recherche des décideurs |
| `worker/outreach/unipile_send.py` | Envois des séquences (LinkedIn, Instagram, WhatsApp), réponses de la boîte de réception, pauses |
| `worker/outreach/unipile_inbox.py` | File des webhooks, rattachement des réponses, invitations acceptées, état des comptes, relevé de secours |
| `worker/sources/linkedin.py` | Source « linkedin » du prospecteur de marques |
| `api/routers/unipile.py` | Réglages, lien hébergé, webhooks publics (`/api/unipile/webhook`, `/api/unipile/notify`), décideurs |
| `dashboard/src/components/settings/MessagingSection.jsx` | Réglages → Messageries |
| `tests/test_unipile.py` | Tests, HTTP simulé |

Tâches du worker : traitement des webhooks toutes les 15 s, relevé de secours toutes les 10 min, envois toutes les 6 min. Ces deux dernières tâches démarrent avec un décalage aléatoire.

Points non confirmés par la documentation Unipile, codés de façon défensive :
- présence de `is_sender` dans le webhook de message ;
- contenu du `notify_url` en cas d'échec ;
- format exact des identifiants WhatsApp (numéro ou `@lid`) : le rattachement se fait d'abord par conversation ;
- sens de l'erreur `limit_exceeded`, traitée comme un quota.

L'API v2 d'Unipile n'est pas utilisée.
