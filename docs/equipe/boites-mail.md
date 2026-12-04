# Boîtes mail : connecter plusieurs adresses au CRM

*Pour toute l'équipe. Mis à jour le 4 décembre 2026.*

Le CRM peut envoyer et lire plusieurs boîtes mail, par exemple `prenom@notre-domaine` pour chaque personne et `contact@notre-domaine`.
Tous les emails reçus par ces boîtes arrivent dans la même **Inbox** (vue « Boîte mail »). Les échanges avec les prospects arrivent aussi dans la vue « Conversations ».

## Ce qu'il faut savoir avant de commencer

- **Le CRM ne lit que les boîtes connectées, une par une.** Avoir un domaine Google Workspace ne suffit pas : le CRM ne lit pas automatiquement toutes les adresses du domaine. Chaque boîte doit être connectée une fois par la personne qui y a accès. La « délégation à l'échelle du domaine » de Google Workspace, qui permettrait à un administrateur de tout ouvrir d'un coup, n'est pas utilisée.
- **Une adresse de groupe ou un alias apparaît aussi**, à condition d'être redirigé vers une boîte connectée. Par exemple, si `hello@` est un groupe Google qui distribue ses emails à `hugo@`, et que la boîte de Hugo est connectée, les emails envoyés à `hello@` apparaissent dans l'inbox. On ne peut pas en revanche *envoyer* depuis un alias : les emails partent de l'adresse de la boîte connectée.
- **Au premier relevé**, le CRM reprend les 30 derniers jours de la boîte, dans la limite de 500 emails. Ensuite, il relève les nouveaux emails toutes les quelques minutes.
- **Le CRM ne crée jamais de fiche tout seul et n'envoie rien tout seul** depuis la boîte mail. Créer une fiche, rattacher un email ou répondre se fait toujours à la main.
- Pour chaque email, le CRM garde le texte (20 000 caractères au plus), ainsi que le nom et la taille des pièces jointes. Les fichiers eux-mêmes restent dans la messagerie.

## Connecter une boîte

Va dans **Réglages → Boîte mail**, puis clique sur **« + Ajouter une boîte »**.

### Gmail ou Google Workspace (recommandé)

1. La première fois seulement, une personne crée l'identifiant Google du CRM. Les étapes sont affichées sur la page (environ 5 minutes). Cet identifiant sert ensuite pour toutes les boîtes.
2. Choisis « Gmail / Google Workspace », puis clique sur **« Connecter Gmail »**.
3. Google demande avec quel compte se connecter : **choisis la boîte à ajouter**. Accepte les deux autorisations : envoyer des emails, et lire la boîte.
4. Tu reviens sur les Réglages : la boîte apparaît dans la liste.

Chaque personne peut connecter sa propre boîte depuis son poste. Personne n'a besoin de connaître le mot de passe d'un collègue.

### Autre boîte (OVH, Infomaniak, Outlook…)

Choisis « Autre boîte (SMTP / IMAP) ». Indique l'adresse, le mot de passe (un « mot de passe d'application » pour Gmail ou Outlook) et les serveurs ; le fournisseur les préremplit. Le CRM teste la connexion avant d'enregistrer.

Le serveur de réception (IMAP) est indispensable pour voir les emails reçus.

## Régler chaque boîte

Sur chaque boîte, le bouton **« Signature et limite »** permet de régler :
- le **nom de la boîte**, visible par l'équipe seulement (ex. « Hugo ») ;
- le **nom d'expéditeur** que voient les destinataires ;
- la **signature**, ajoutée à la fin de chaque email envoyé depuis cette boîte ;
- la **limite d'emails par jour**. Elle compte pour chaque boîte séparément : conseillé entre 20 et 50.

**« Utiliser par défaut »** choisit la boîte qui envoie quand rien d'autre n'est précisé.

## Qui envoie quoi

- **Séquences** : chaque séquence email peut choisir sa boîte d'envoi (champ « Boîte d'envoi » dans l'éditeur). Sans choix, c'est la boîte par défaut qui envoie.
- **Réponses depuis l'inbox** (conversations ou boîte mail) : la réponse part de la boîte qui a reçu ou envoyé le fil, avec sa signature. L'adresse utilisée est indiquée sous la zone de réponse (« depuis … »).
- **En cas de blocage** d'une boîte (trop d'envois, refus du serveur), seule cette boîte est mise en pause. L'alerte en haut des Réglages indique laquelle ; les autres continuent d'envoyer.

## Dans l'inbox

- Le filtre **« Boîte : toutes / chaque adresse »** existe dans les deux vues.
- Chaque email indique la boîte qui l'a reçu ou envoyé.
- Un email reçu par deux boîtes (par exemple un message envoyé à `hugo@` et `contact@`) n'apparaît qu'une fois.

## Déconnecter une boîte

**« Déconnecter »** efface ses identifiants : plus aucun envoi ni relevé depuis cette boîte. Ses emails déjà reçus restent dans l'inbox. **« Reconnecter »** la remet en service ; il faut se connecter avec la **même adresse**. Si tu te trompes de compte Google, rien ne change et un message te le signale.
