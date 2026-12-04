# TikTok · créateurs

Fitted trouve des créateurs sur TikTok comme sur Instagram. Ils arrivent dans **Prospects → Influenceurs** et sont notés, dédoublonnés et contactés comme les autres. Un créateur présent sur les deux plateformes n'a qu'**une seule fiche**.

## 1. Mettre en route

1. Crée un compte sur [console.apify.com](https://console.apify.com) (le plan gratuit donne 5 $ de crédit par mois).
2. Copie ton jeton d'API dans **Settings → API & Integrations** sur Apify.
3. Colle-le dans Fitted : **Réglages → Outils de recherche → Apify (TikTok)**. Il est chiffré comme la clé HikerAPI et n'est plus jamais réaffiché.
4. Si besoin, ajuste le **plafond par jour** juste en dessous : 5 $ par défaut, 0 pour couper TikTok.

Apify est **payé à l'usage**. Une recherche coûte au plus 1,60 $ environ (détail au §4). Sans jeton, la case TikTok de la Recherche affiche un lien vers Réglages, et le serveur refuse toute recherche TikTok.

## 2. Comment se passe une recherche

Dans **Recherche → Influenceurs**, coche **TikTok** (seul ou avec Instagram). Le nombre de résultats visés est alors partagé entre les deux plateformes.

1. **Découverte** (acteur `clockworks/tiktok-scraper`). Fitted lit les vidéos récentes d'au plus 3 hashtags du domaine et de tes mots-clés, et d'au plus 2 recherches par mot-clé. Cela fait 25 vidéos par mot-clé, vues depuis la France si « France seulement » est choisi. Chaque vidéo donne son auteur, avec ses abonnés, sa bio et son lien en bio.
2. **Premier tri, sans rien payer de plus.** Fitted écarte :
   - les comptes privés ;
   - les comptes hors de la tranche d'abonnés ;
   - les comptes déjà analysés depuis moins de 30 jours (14 jours pour un compte qui a déjà une fiche) ;
   - les comptes de la liste d'opposition ;
   - les bios écartées par les règles habituelles des créateurs : refus des collaborations, mineur, hors France, média ou hors cible.
3. **Profils** (acteur `clockworks/tiktok-profile-scraper`). Pour les 40 meilleurs candidats au plus, Fitted lit les 8 dernières vidéos (hors vidéos épinglées), puis calcule l'engagement, les vues moyennes, le rythme de publication et la date de la dernière vidéo.
4. **Filtres finaux**, puis enregistrement dans le CRM (§5).

Le détail de chaque recherche s'affiche sous sa carte : comptes repérés, fiches Instagram complétées, résultats Apify et coût estimé.

## 3. Filtres

| Filtre | Par défaut | Détail |
|---|---|---|
| Abonnés TikTok | 5 000 à 100 000 | Même tranche que pour Instagram, réglable. |
| Pays | France seulement | Fitted regarde d'abord la région du compte, puis le pays de publication des vidéos, puis la langue des légendes et de la bio. « Tous pays » lève ce filtre. |
| Activité | Dernière vidéo il y a moins de 60 jours | Choix possible : 30, 60 ou 90 jours. |
| Compte | Public | Un compte privé n'a pas de chiffres exploitables. |
| Opposition | Respectée | La liste d'exclusion accepte maintenant les comptes TikTok (`@pseudo` ou lien `tiktok.com/@pseudo`). Une bio qui refuse les collaborations ajoute le compte à la liste. |

En plus des chiffres, Fitted relève dans la bio ou le lien en bio deux éléments :
- **l'email**, utilisé pour le contact ;
- **le compte Instagram cité** (par exemple « insta : @lea.mode » ou un lien instagram.com), utilisé pour la fusion.

## 4. Engagement TikTok : la formule

> **Engagement = médiane, sur les 8 dernières vidéos, de (j'aime + commentaires + partages) ÷ vues, en %.**

- Le calcul se fait **par vue, pas par abonné**. Sur TikTok, la plupart des vues viennent du fil « Pour toi » et non des abonnés : rapporté aux abonnés, le chiffre ne voudrait rien dire.
- Fitted prend la **médiane** plutôt que la moyenne pour qu'une vidéo virale isolée ne gonfle pas le résultat.
- Les vidéos sans vues et les vidéos épinglées sont ignorées.
- Repère : 5 à 10 % est courant, au-delà de 10 % c'est très bon. Le chiffre ne se compare donc pas à l'engagement Instagram (par abonné, souvent 1 à 3 %).

La formule s'affiche dans la Recherche, sur la fiche (lien « Comment est calculé l'engagement ? ») et au survol du chiffre dans la liste.

**Score.** La partie « audience » du score (taille, engagement, vues, activité) est calculée deux fois : une fois avec les chiffres Instagram, une fois avec les chiffres TikTok. Fitted retient la meilleure des deux.
- Côté TikTok, l'engagement rapporte 2,5 points par point, plafonné à 25 points à partir de 10 %.
- Les vues moyennes rapportent 10 points si elles atteignent au moins la moitié des abonnés.
- Le reste du score est commun aux deux plateformes : email, partenariats, France, niche, signaux.

Un créateur sans TikTok garde exactement son score d'avant.

## 5. Doublons et fusion

Pour chaque créateur trouvé, Fitted cherche une fiche existante dans cet ordre :

1. **Même compte TikTok** : la fiche est mise à jour.
2. **Compte Instagram cité dans la bio** : les infos TikTok sont ajoutées à la fiche Instagram. Elle garde sa source d'origine et devient « Instagram et TikTok ».
3. **Même email** : même fusion.

Sinon, une nouvelle fiche est créée **sans compte Instagram**. Elle s'affiche « @pseudo · TikTok ».

À chaque fusion, Fitted applique trois règles :
- il ne remplit que les champs vides ;
- il ne touche jamais un champ modifié à la main (`champs_manuels`) ;
- il ne remplace jamais un autre compte TikTok déjà présent sur la fiche.

À l'inverse, quand la recherche Instagram trouve un créateur dont la bio cite un TikTok déjà en base, les deux fiches n'en font qu'une.

## 6. Contacter un créateur TikTok

TikTok n'a pas d'API de messages privés. L'ordre conseillé est le suivant :

1. **Email** s'il y en a un (séquences email, « Écrire un email »).
2. **DM Instagram** si la fiche a aussi un compte Instagram.
3. Sinon, **Écrire sur TikTok** sur la fiche :
   - **Ouvrir sur TikTok** ouvre le profil dans l'appli ou le navigateur ;
   - **Copier le message** copie un message court et personnalisé (tutoiement, sans lien) ;
   - **Message TikTok envoyé**, à cliquer une fois le message envoyé depuis l'appli. Fitted enregistre alors un message « DM TikTok » dans la conversation et passe la fiche en **Contacté**, comme pour WhatsApp.

Les DM TikTok apparaissent dans Messages (canal « DM TikTok ») et sont comptés dans les DM de la Vue d'ensemble. Ils n'entrent pas dans le quota d'emails du robot. Une fiche exclue ne peut pas être marquée comme contactée.

## 7. Où retrouver TikTok dans le CRM

- **Prospects → Influenceurs** :
  - filtre **Plateforme** : Instagram, TikTok, les deux, TikTok seulement ;
  - abonnés et engagement TikTok dans chaque ligne ;
  - export CSV avec les colonnes `tiktok_*`.
- **Fiche créateur** : bloc TikTok (abonnés, engagement, vues par vidéo, nombre de vidéos, dernière vidéo, formule) et bouton « Écrire sur TikTok ».
- **Vue d'ensemble** : source « TikTok · créateurs » dans le graphique et dans le tableau « Ce que ramène chaque outil ».
- **Matching** :
  - l'engagement TikTok compte autant que celui d'Instagram (12 % sur TikTok vaut 5 % sur Instagram) ;
  - le message à la marque parle de la chaîne TikTok du créateur.
- **Contrats** : `{{createur.reseau}}` vaut « TikTok » pour un créateur sans Instagram.
- **Réglages** : jeton Apify, plafond du jour, dépense du jour, opposition TikTok.

## 8. Limites

- Les chiffres viennent de ce que TikTok montre publiquement au moment de la recherche. Ils ne sont pas rafraîchis automatiquement. Relancer une recherche met à jour les comptes revus.
- Le pays est déduit (région, lieu de publication, langue). Un créateur francophone belge ou suisse peut passer, et un créateur français qui publie en anglais peut être écarté.
- Un compte déjà analysé n'est pas repayé pendant 30 jours (14 jours s'il a une fiche), même s'il ne passait pas les filtres.
- Le coût est estimé au tarif le plus cher (plan gratuit). La facture réelle se lit dans la console Apify.
