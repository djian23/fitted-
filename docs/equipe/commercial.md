# Fitted : comment prospecter marques et créateurs (point de vue commercial)

*Rapport rédigé par un head of sales B2B et partenariats créateurs, le 4 décembre 2026. Les sources (2025-2026) sont citées en lien. Les chiffres viennent souvent d'éditeurs d'outils qui ont intérêt à les présenter sous un bon jour : ils donnent un ordre de grandeur, pas une promesse. Ce rapport n'est pas un avis juridique.*

---

## 0. Ce qu'il faut retenir

1. **Le timing vend plus que le fichier.** Une marque qui vient de lancer des pubs Meta, de recruter un·e chargé·e d'influence ou de publier une collection répond beaucoup plus qu'une marque prise au hasard dans le même secteur. Le score doit donc mêler l'**adéquation** (le profil de la marque) et l'**intention** (des signaux récents qui perdent de la valeur avec le temps).
2. **Petits envois, très ciblés, sur plusieurs canaux.** Sur l'email à froid, les moyennes du marché vont de 0,5 % à 4,5 % de réponses selon les études. Les campagnes de moins de 50 destinataires très ciblés atteignent environ 3 fois la moyenne. Combiner email, LinkedIn et téléphone réduit le nombre de contacts nécessaires pour obtenir une réponse positive (3,6 au lieu de 5,8 chez lemlist).
3. **Premier message : moins de 90 mots, aucun pitch, une demande d'intérêt.** Par exemple « Je vous envoie 3 profils ? » plutôt que « 15 minutes cette semaine ? ». Chez Gong, cette forme d'appel à l'action réussit deux fois mieux à froid.
4. **Côté créateurs, l'offre fait le travail.** Le marché va bien (587 M€ investis en France en 2025, +13,1 %) et le décret du 28 novembre 2025 impose un contrat écrit au-delà de 1 000 € HT. Fitted peut donc vendre de la **sécurité** (contrat, paiement, marques sérieuses) en plus des collaborations.
5. **Le cadre légal est plus large qu'il n'y paraît.** En B2B, l'intérêt légitime suffit si le message concerne le métier de la personne, avec information et opposition. Pour une adresse gmail personnelle, la prudence s'impose. Fitted, qui met en relation des influenceurs et des marques contre rémunération, entre probablement dans la définition de l'**agent d'influenceur** de la loi du 9 juin 2023 : contrat écrit et responsabilité solidaire.

---

## 1. Les signaux d'achat côté marques

### 1.1 Ce que le CRM sait déjà mesurer

Le score sur 100 existe déjà : fonction `brand_score_base` dans `api/schema.sql`, appelée par `worker/enrichment/scoring.py`, avec 40 % d'avis de l'IA quand `score_ia` est rempli (`worker/enrichment/ai.py`). Il mesure surtout l'adéquation et la joignabilité, à partir des éléments suivants :
- email (20 ou 12 points), Instagram, téléphone, prénom ;
- boutique en ligne et plateforme (Shopify…), relevées par `worker/enrichment/website.py` ;
- pub Meta active et nombre de pubs (`from_meta_ads` dans `worker/sources/brands.py`) ;
- abonnés Instagram ;
- chiffre d'affaires et effectif, issus du registre ;
- note Google.

**Ce qui manque**, c'est la **fraîcheur** (depuis quand la marque fait de la pub, a recruté, a levé des fonds) et plusieurs signaux d'intention forts que les données déjà collectées permettent de calculer.

### 1.2 Les signaux, où les détecter et leur poids proposé

Proposition : un score sur 100 en deux parties, **adéquation sur 45 points** et **intention sur 55 points**. Les points d'intention diminuent avec l'âge du signal : 100 % jusqu'à 30 jours, 50 % de 30 à 90 jours, 0 au-delà.

| # | Signal | Pourquoi c'est un signal d'achat | Où le détecter (gratuit ou bas coût) | Poids /100 | Déjà dans le code ? |
|---|---|---|---|---|---|
| I1 | **Pubs Meta lancées récemment** (au moins une pub active dont `ad_delivery_start_time` a moins de 30 jours, ou au moins 5 pubs actives) | La marque a un budget d'acquisition et a besoin de créations. Les contenus de créateurs (UGC, partnership ads) en fournissent. | API Meta Ad Library (`ads_archive`). Les pubs commerciales diffusées dans l'UE sont accessibles, et `ad_delivery_start_time` est renseigné pour chaque pub ([doc Meta](https://developers.facebook.com/docs/graph-api/reference/ads_archive/), [guide champs](https://www.shortsintel.com/guides/meta-ad-library-api)). | **15** (10 si la pub est plus ancienne) | Partiel : `a_pub_meta` et `nb_pubs_meta` existent. Il faut ajouter `ad_delivery_start_time` dans `META_FIELDS` et stocker la date de la première et de la dernière pub. |
| I2 | **Travaille déjà avec des créateurs** : des posts de créateurs taguent ou mentionnent la marque, avec « partenariat rémunéré » ou un code promo | Le canal est déjà validé en interne. Il reste à vendre la méthode (sélection, vérification, contrat), pas l'idée. | Inverser les données créateurs : `marques_partenaires` est déjà rempli par `partnerships()` dans `worker/sources/creators.py`. Toute marque dont le handle y figure a ce signal. On peut compléter avec la page « Identifié(e) » de la marque via HikerAPI. | **12** | Partiel : la donnée est collectée côté créateurs, mais elle n'alimente ni le score ni l'accroche de la marque. `match_score` ne l'utilise que pour un couple marque-créateur. |
| I3 | **Recrute en marketing** : chargé·e d'influence, social media, community manager, growth, alternance comprise | Le besoin est reconnu et budgété. Un poste vacant est aussi une douleur immédiate (« en attendant votre recrutement… »). | API Offres d'emploi de France Travail, gratuite sous licence, via [francetravail.io](https://www.data.gouv.fr/dataservices/api-offres-demploi/). À compléter par une veille Welcome to the Jungle ou Indeed (alerte manuelle) et LinkedIn Jobs. | **10** | Non |
| I4 | **Levée de fonds, prêt BPI ou subvention** de moins de 6 mois | L'argent frais sert souvent à la croissance et à la notoriété. Les fondateurs doivent montrer de la traction vite. | Récapitulatifs hebdomadaires de Maddyness ([exemple](https://www.maddyness.com/2026/01/23/les-startups-francaises-ont-leve-223-millions-deuros-cette-semaine/)), [French Tech Journal funding wire](https://www.frenchtechjournal.com/french-tech-funding-wire-december-8-vc-deals-fall-techbio-rises-eu175-35m-raised-in-18-rounds/), LinkedIn, et les augmentations de capital dans le BODACC. | **8** | Non |
| I5 | **Lancement** : nouvelle collection ou nouveau produit, campagne Ulule ou KissKiss, ouverture de boutique ou d'établissement | Le besoin de visibilité est daté, donc l'échéance est naturelle. | Posts Instagram récents de la marque (« nouvelle collection », « précommande », « bientôt »), déjà accessibles via HikerAPI. Nouveaux établissements dans le [BODACC, API gratuite de la DILA](https://www.data.gouv.fr/dataservices/api-bulletin-officiel-des-annonces-civiles-et-commerciales-bodacc). Pages projets Ulule et KissKiss (manuel). | **8** | Non |
| I6 | **Exposant à un salon** : Who's Next, Maison&Objet, MIF Expo, Cosmetic 360… | La marque investit déjà dans sa distribution, est en mode croissance, et le salon donne un prétexte de contact. | Listes d'exposants publiques, à importer en CSV. Prochaines dates : Maison&Objet du 14 au 18 janvier 2027 ([Team France Export](https://www.teamfrance-export.fr/in/evenements/business-meetings-maison-objet-2027)), Who's Next du 16 au 18 janvier 2027 à confirmer ([fibre2fashion](https://www.fibre2fashion.com/trade-fairs/who-s-next-2027-66848)), MIF Expo en novembre ([organisateur](https://cdn.mifexpo.fr/wp-content/uploads/2026/06/MIF-Expo-Le-Salon-du-Made-in-France-edition-2026.pdf)), Cosmetic 360 en octobre ([Premium Beauty News](https://www.premiumbeautynews.com/en/the-cosmetic-360-trade-show,28205)). | **2** | Non (il faut un import CSV avec une source « salon ») |
| A1 | **Boutique en ligne active**, avec bonus pour Shopify | Lien de suivi ou code promo faciles à mettre en place, ROI mesurable. Shopify représente 48,8 % des nouveaux sites e-commerce français en 2025 ([ShopRank via Ecommerce Nation](https://www.ecommerce-nation.fr/etude-shoprank-shopify-nouveaux-sites-europe-prestashop/)). | `website.py` (`ECOMMERCE`, `PLATFORMS`) | **10** | Oui |
| A2 | **Taille PME** : 2 à 50 salariés ou 200 k€ à 20 M€ de chiffre d'affaires | Assez de budget, et un cycle de décision court, puisque le fondateur décide souvent seul. | Registre (`from_registre`) | **8** | Oui, en partie (bornes 100 k€ à 50 M€) |
| A3 | **Instagram actif** entre 2 000 et 200 000 abonnés | La marque comprend le canal mais n'a pas encore de notoriété massive. | HikerAPI | **7** | Oui (`instagram_followers`) |
| A4 | **Décideur nominatif joignable** : prénom et email nominatif | Le taux de réponse est bien meilleur qu'avec un contact@. | Registre (dirigeant), site (mentions légales), LinkedIn | **12** | Oui (bloc « joignable ») |
| A5 | **Secteur cible**, avec des produits physiques B2C photogéniques | Les secteurs où la micro-influence convertit le mieux : mode, beauté, food, maison, enfant, sport. | `domains.py` | **8** | Oui (`secteur`) |
| E | **Éliminatoires** : secteur interdit par la loi influence (chirurgie ou médecine esthétique, nicotine, etc.), procédure collective au BODACC, marque déclarée perdue il y a moins de 6 mois, inscription dans la liste d'opposition, plus de 250 salariés (cycle trop long, à traiter à part) | On évite de perdre du temps et de prendre un risque juridique. | BODACC, `domains.py` (`avertissement`), statut `lost` | **Score à 0** ou exclusion | Partiel : `avertissement` est affiché à l'utilisateur, mais il n'y a ni exclusion automatique ni liste d'opposition. |

Total : intention 15 + 12 + 10 + 8 + 8 + 2 = 55 ; adéquation 10 + 8 + 7 + 12 + 8 = 45.

**Seuils de pilotage proposés :**
- plus de 70 : séquence multicanal avec appel ;
- 50 à 70 : séquence email seule ;
- moins de 50 : on garde la fiche pour une veille de signaux (recontact automatique quand un signal apparaît).

**Calibrage :** au bout de 300 à 500 contacts, comparer le taux de réponse positive par signal. Si un signal ne prédit rien, on baisse son poids.

---

## 2. Les canaux, classés pour une petite équipe

### 2.1 Côté marques (une à trois personnes)

| Rang | Canal | Taux réalistes | Cadence recommandée | Pour qui chez Fitted | Commentaire |
|---|---|---|---|---|---|
| 1 | **Email à froid ciblé par signal**, suivi d'une relance multicanal | Moyennes : 0,45 % ([Belkins](https://belkins.io/blog/cold-email-response-rates)), 0,74 % en médiane ([Smartlead](https://www.smartlead.ai/benchmarks)), 3,43 % ([Instantly](https://instantly.ai/cold-email-benchmark-report-2026)), 4,5 % ([Saleshandy](https://saleshandy.com/blog/cold-email-statistics/)). **Visez 5 à 8 % de réponses et 2 à 4 % de réponses positives** sur des listes filtrées par signal. Moins de 50 destinataires très ciblés : environ 5,8 % contre 2,1 % en envoi de masse ([Woodpecker](https://woodpecker.co/blog/cold-email-statistics/)). | 4 emails sur environ 14 jours. 25 à 40 envois par jour et par boîte, du mardi au jeudi en priorité, entre 8 h et 12 h ([Belkins](https://belkins.io/blog/cold-email-response-rates)). | Toutes les marques avec email | Le moteur existe déjà (`sequences.py`). C'est le canal le plus rentable s'il est nourri par les signaux. |
| 2 | **LinkedIn**, en complément de l'email (demande de connexion puis message) | Environ 28,5 % d'acceptation et 10,4 % de réponse aux messages ([Expandi, 13,2 M demandes](https://expandi.io/state-of-linkedin-outreach-h2-2026/)). En France, 8 à 18 % de réponse en B2B contre 1,8 à 6,8 % pour l'email à froid ([Overloop FR, T1 2026](https://overloop.com/fr/blog/linkedin-vs-email-prospection-b2b)). Note de connexion : effet incertain selon les études ([Belkins](https://belkins.io/blog/linkedin-outreach-study)). | 15 à 25 demandes par jour à la main. Visite de profil à J+1, connexion à J+2, message à l'acceptation. | Fondateurs et responsables marketing des DNVB | À faire à la main (pas d'automatisation sur un compte personnel). C'est un très bon second contact. |
| 3 | **Téléphone** (commerces locaux, et marques qui ont réagi) | Environ 9,6 % d'appels à froid aboutis, 21,4 % pour un appel chaud après une acceptation LinkedIn ([lemlist](https://lemlist.com/blog/multichannel-outbound-strategy-best-practices-that-actually-scale)). | 1 à 2 créneaux d'une heure par jour, de 10 h à 12 h et de 16 h à 18 h. | Restaurants, boutiques, instituts, et les marques au-dessus de 70 points | En B2B, le consentement préalable du 11 août 2026 ne s'applique pas, mais le RGPD (information, opposition) s'applique ([actu-juridique](https://www.actu-juridique.fr/affaires/droit-economique/reforme-du-demarchage-telephonique-mise-en-pratique-depuis-le-11-aout-2026/)). |
| 4 | **Partenariats prescripteurs** : agences web Shopify et WooCommerce, photographes produit, agences social media sans offre influence, incubateurs DNVB, CCI, plateformes de financement participatif | Faible volume, mais la conversion est souvent 3 à 5 fois meilleure qu'à froid. C'est une estimation de terrain, non sourcée. | 2 à 3 rendez-vous partenaires par mois. Commission de 10 à 20 % ou offre en marque blanche. | Toutes | C'est le canal le plus sous-estimé : un partenaire apporte la confiance. |
| 5 | **Salons** (Who's Next, Maison&Objet, MIF Expo, Cosmetic 360) | Une journée de salon bien préparée donne environ 10 à 30 conversations qualifiées (estimation de terrain). | Email J-10 aux exposants (« je passe sur votre stand »), visite le jour J, relance à J+2 avec photo et rappel. | Mode, bijoux, maison, made in France, beauté | Les listes d'exposants sont aussi un excellent fichier, même sans y aller. |
| 6 | **DM Instagram aux marques** (à la main) | Non mesuré de façon fiable. C'est bon pour les petites marques dont le fondateur gère le compte. | 10 à 20 par jour, uniquement à la main, depuis le compte Fitted. | Créateurs de marques à moins de 10 000 abonnés | Ne pas automatiser : risque vis-à-vis des conditions d'Instagram (voir § 4.4). |
| 7 | **Contenu et inbound** : études de cas, posts LinkedIn du fondateur, pages SEO « micro-influenceurs [secteur] [ville] », calculateur de budget, newsletter « loi influence » | Effet lent (3 à 6 mois), mais un prospect entrant convertit beaucoup mieux qu'un prospect à froid. | 2 posts LinkedIn par semaine, 1 étude de cas par mois. | Toutes | Le contrat obligatoire au-delà de 1 000 € HT ([BDM](https://www.blogdumoderateur.com/partenariats-marques-influenceurs-nouvelles-regles-2026/)) est un sujet d'actualité idéal. |
| 8 | **Parrainage clients** | Faible volume, très forte conversion. | Demande systématique 30 jours après la première campagne réussie. Un mois de frais offert ou une remise. | Clients existants | À outiller : code de parrainage sur la fiche marque. |
| 9 | **Réseaux d'agences** (marque blanche pour agences de communication) | Contrats moins nombreux mais récurrents. | 1 partenaire par trimestre | Agences locales | À lancer une fois les premières études de cas en main. |

**Contexte marché utile pour l'argumentaire :**
- 587 M€ investis dans l'influence en France en 2025, +13,1 % ([La Réclame, ARPP et France Pub](https://lareclame.fr/arpp-francepub-influence-332618)) ;
- budget médian de 144 k€ en 2026, et environ 87 à 89 % des marques prévoient une hausse ([Kolsquare 2026/2027](https://www.kolsquare.com/fr/etudes-et-livres-blancs/futur-marketing-influence-france-2026-2027)) ;
- 69 % des entreprises prévoient d'augmenter leurs investissements en 2026 ([Siècle Digital, Reech](https://siecledigital.fr/2026/01/22/marketing-dinfluence-des-budgets-en-hausse-et-des-pratiques-plus-matures-en-france/)) ;
- prix médian des collaborations en hausse de 30 % ([CB News](https://www.cbnews.fr/node/102945)). C'est un argument pour un intermédiaire qui négocie et vérifie.

### 2.2 Côté créateurs

| Rang | Canal | Taux réalistes | Cadence | Commentaire |
|---|---|---|---|---|
| 1 | **Email pro indiqué en bio** (« contact pro », « collab ») | 10 à 25 % de réponse en pratique. Les éditeurs annoncent 15 à 30 % ([InfluencerFee](https://influencerfee.com/blog/influencer-outreach-strategy/)), sans méthode publiée. | 3 messages sur 10 jours | La meilleure base légale (adresse publiée pour être contacté pour des collaborations, voir § 4.2) et le canal privilégié des marketeurs ([Modash](https://modash.io/blog/influencer-outreach-survey)). |
| 2 | **DM Instagram envoyé à la main** depuis un compte Fitted vérifié, avec photo et bio claires | 10 à 20 % ([InfluencerFee](https://influencerfee.com/blog/influencer-outreach-strategy/)), voire 15 à 25 % selon [StarNgage](https://starngage.pro/blog/email-vs-dm-vs-creator-marketplaces-analyzing-outreach-response-rates-for-maximum-campaign-success). Les sources se contredisent. | 20 à 30 par jour, en espaçant les envois | Les DM non sollicités arrivent dans « Demandes » : un message court et un compte crédible font la différence. |
| 3 | **Programme de parrainage créateurs** (lien unique, bonus) | Effet boule de neige. Exemple : ShopMy verse au parrain 10 % des gains du filleul pendant 6 mois ([Creator Hero](https://www.creator-hero.com/fr/blog/shopmy-referral-program-in-depth-review-pros-and-cons)). | Proposé juste après la première collaboration réussie | Pour Fitted : mise en avant prioritaire ou prime fixe par filleul actif. |
| 4 | **Programme ambassadeurs** (10 à 30 créateurs par ville ou par niche) | Recrute et rassure (preuve sociale). | Groupe privé, rencontre trimestrielle, contenu commun | Les ambassadeurs parlent de Fitted dans leurs stories. |
| 5 | **Effet marques** : chaque campagne signée attire des créateurs | Très forte conversion (« une marque X cherche 5 créateurs à Lyon ») | À chaque nouvelle campagne | C'est le meilleur message de recrutement : une offre concrète, pas une plateforme. |
| 6 | **Hashtags et recherche Instagram** (sourcing) | Il s'agit d'une source, pas d'un canal de contact. | Recherches récurrentes | Existe déjà (`collect_candidates`, `search_creators`). Ajouter TikTok. |
| 7 | **Contenu pour créateurs** : guide « loi influence et contrat obligatoire », simulateur de tarif, posts « combien facturer » | Inbound lent mais qualifié | 1 contenu toutes les 2 semaines | Les créateurs cherchent de l'aide sur le contrat écrit et les mentions obligatoires. |
| 8 | **Places de marché officielles** (Creator Marketplace d'Instagram, ouverte en France depuis mai 2024) | Source complémentaire | Ponctuel | Accès par Meta Business Suite ([TechCrunch](https://techcrunch.com/2024/05/13/instagram-expands-its-creator-marketplace-to-10-new-countries)). |

**Équilibre de l'offre et de la demande :** le recrutement de créateurs doit suivre les campagnes vendues, par niche et par ville. Visez 10 à 20 créateurs qualifiés et inscrits pour chaque campagne active dans une niche et une ville. Inutile de recruter 500 créateurs food à Lille sans marque food lilloise.

---

## 3. Les messages

### 3.1 Premier email B2B qui obtient des réponses en France

**Objet.** 2 à 5 mots, en minuscules hormis les noms propres. Pas de chiffres, pas de jargon (« partenariat », « opportunité », « gratuit »), pas de question. Les études divergent (1 à 4 mots chez [Gong et Prospeo](https://prospeo.io/s/cold-emailing-best-practices), 5 à 7 chez [Saleshandy](https://saleshandy.com/blog/cold-email-statistics/)). Le nom de la marque dans l'objet fonctionne bien : « créateurs mode pour {marque} ».

**Longueur.** 50 à 90 mots, 3 à 4 phrases. Moins de 80 mots selon [Instantly](https://instantly.ai/cold-email-benchmark-report-2026), 100 au maximum selon [Gong](https://www.gong.io/blog/does-cold-email-even-work-any-more-heres-what-the-data-says). Les modèles actuels de `templates.js` font environ 90 à 110 mots et décrivent Fitted. **Gong mesure jusqu'à 57 % de réponses en moins quand on pitche dans le corps du message.**

**Structure en 4 temps :**
1. **Accroche factuelle sur un signal** (`{accroche}`) : « J'ai vu que {marque} a lancé de nouvelles publicités ce mois-ci ».
2. **Hypothèse sur le problème**, une phrase : « Les marques qui font de la pub ont souvent besoin de beaucoup de contenus vidéo frais ».
3. **Preuve ou concret**, une phrase : ce que Fitted fait, avec un chiffre vérifiable ou un livrable (« j'ai repéré 3 créateurs {domaine} dont l'audience est en France »). Ne jamais inventer de client ni de résultat.
4. **Appel à l'action d'intérêt**, une seule question : « Je vous les envoie ? ». À froid, les demandes d'intérêt réussissent environ deux fois mieux qu'une demande de rendez-vous précise (30 % contre 15 % de réussite chez [Gong](https://www.gong.io/blog/this-surprising-cold-email-cta-will-help-you-book-a-lot-more-meetings)). Le créneau précis fonctionne mieux plus tard, une fois l'échange lancé.

**Signature :** prénom, nom, fonction, téléphone, fitted.fr. Pas d'image ni de lien de suivi au premier message.

**Pied de message :** identité de l'expéditeur, origine de l'adresse, moyen simple de s'opposer (voir § 4).

**Relances.**
- 3 à 4 relances. 42 % des réponses arrivent sur les relances ([Instantly](https://instantly.ai/cold-email-benchmark-report-2026)), et la première relance est la plus rentable ([Prospeo](https://prospeo.io/s/cold-emailing-best-practices)).
- Délais : J+3, J+7, J+14 (dernier message). Le tout sur 14 à 21 jours ([Sendspark](https://blog.sendspark.com/cold-email-best-practices)).
- Chaque relance apporte **un angle nouveau** (un profil concret, puis la conformité légale, puis le message de fin), jamais « je me permets de vous relancer » seul.

**Erreurs à éviter :**
- pièces jointes et liens multiples au premier message ;
- pixel de suivi d'ouverture (inutile, voir § 5, et nuisible à la délivrabilité) ;
- envoyer depuis le domaine principal fitted.fr sans échauffement ;
- dépasser 40 envois par jour et par boîte ;
- plusieurs questions dans un même message ;
- flatterie creuse (« j'adore votre marque ») ;
- tutoiement d'un dirigeant ;
- variables vides qui cassent la phrase (« à . ») ;
- relancer après un « non » ;
- contacter trois personnes d'une même PME le même jour.

### 3.2 DM à un créateur

- 30 à 60 mots, tutoiement, un prénom si on le connaît, sinon « Salut ».
- Accroche sur **son contenu** (un post, une collab, sa ville), pas sur ses chiffres seuls.
- Une proposition concrète si possible (« une marque {domaine} cherche des créateurs comme toi »), sinon la plateforme.
- Une seule question à la fin. Pas de lien au premier DM : les liens dans les demandes de message font fuir et déclenchent des filtres. On envoie le lien quand la personne répond oui.
- Au maximum 2 relances. Arrêt immédiat au moindre refus.
- Erreurs : copier-coller visible, « cher influenceur », promettre une rémunération non garantie, demander des statistiques dès le premier message.

### 3.3 Séquence prête à l'emploi : marques (vouvoiement)

Règles du moteur : `{accroche}` sans point final, une variable vide disparaît. Les étapes « tâche » (LinkedIn, appel) n'existent pas encore dans `sequences.py`. En attendant, on les crée à la main dans les tâches (`api/routers/tasks.py`).

**Étape 1, J0 : email**
Objet : `créateurs {domaine} pour {marque}`
```
Bonjour {prenom},

{accroche}. Pour une marque comme {marque}, plusieurs micro-influenceurs bien choisis produisent souvent plus de contenus réutilisables, en publicité comme sur votre site, qu'un seul grand compte.

Fitted sélectionne des créateurs {domaine} vérifiés, de 5 000 à 100 000 abonnés, dont l'audience est en France et ressemble à vos clients.

Je peux vous préparer trois profils adaptés à votre univers. Voulez-vous que je vous les envoie ?
```
(Environ 75 mots. `{site}` est volontairement absent du texte : il apparaît déjà dans `{accroche}` pour les boutiques en ligne. S'il était vide, il casserait la phrase. Si `{domaine}` est vide, « créateurs vérifiés » reste correct.)

**Tâche J+2 : LinkedIn**, demande de connexion sans note au décideur.

**Étape 2, J+3 : email** (sans objet, part en « Re: »)
```
Bonjour {prenom},

Pour rendre les choses concrètes : une première opération pour {marque}, ce serait trois à cinq créateurs {domaine}, choisis avec vous, des contenus que vous pouvez réutiliser, et un suivi des publications de notre côté.

Vous ne validez que les profils qui vous plaisent. Est-ce que ce serait utile pour vos prochains lancements ?
```

**Étape 3, J+7 : email**
```
Bonjour {prenom},

Un point qui revient souvent chez les marques que nous rencontrons : depuis le 1er janvier 2026, toute collaboration avec un créateur qui dépasse 1 000 euros HT sur l'année, produits offerts compris, doit faire l'objet d'un contrat écrit avec des mentions précises.

Chez Fitted, nous préparons ces contrats et vérifions les mentions sur chaque publication. Est-ce un sujet chez {marque} ?
```

**Tâche J+9 : appel** si un téléphone est connu, sinon message LinkedIn si la connexion est acceptée : « Je vous ai écrit au sujet de créateurs {domaine} pour {marque}, je peux vous envoyer trois profils si c'est utile. »

**Étape 4, J+14 : email de fin**
```
Bonjour {prenom},

Je n'insiste pas davantage. Si les créateurs deviennent un sujet pour {marque}, pour une nouvelle collection ou les fêtes par exemple, il suffit de répondre à ce message et je vous envoie des profils dans la journée.

Préférez-vous que je revienne vers vous dans quelques mois ?
```

### 3.4 Séquence prête à l'emploi : créateurs (tutoiement)

**Étape 1, J0 : DM Instagram ou email** (objet si email : `des marques {domaine} pour {handle}`)
```
Salut {prenom}, {accroche}. Je m'occupe des créateurs chez Fitted : on met en relation des micro-influenceurs comme toi avec des marques {domaine} françaises qui cherchent des créateurs pour des collaborations. L'inscription est gratuite et tu choisis les marques avec qui tu travailles. Je t'envoie le lien ?
```

**Étape 2, J+4 : relance**
```
Salut {prenom}, je relance une seule fois au cas où mon message se serait perdu. Concrètement : tu crées ton profil en quelques minutes, on te propose des marques {domaine} qui collent à ton contenu sur {handle}, et chaque collaboration est encadrée par un contrat clair. Ça t'intéresse ?
```

**Étape 3, J+10 : dernier message** (email de préférence)
```
Salut {prenom},

Dernier message de ma part. Si ce n'est pas le moment, aucun souci, l'inscription restera gratuite.

Et si tu connais un ou une créatrice {domaine} qui cherche des collaborations, tu peux lui transférer ce message.

Tu préfères que je revienne vers toi dans quelques mois ?
```

Variante utilisant `{abonnes}` et `{ville}`, à réserver aux fiches où ces champs sont remplis : « Une marque {domaine} basée près de {ville} cherche des créateurs de ta taille, autour de {abonnes} abonnés. » `{ville}` vide casserait la phrase. Il faut donc filtrer l'inscription, ce qui demande d'ajouter `auto_ville` ou une condition « champ requis » à l'inscription automatique.

**Mention d'opposition en tutoiement** : « Si tu ne veux plus recevoir de messages de ma part, réponds simplement STOP. » Aujourd'hui, `OPT_OUT` dans `sequences.py` vouvoie aussi les créateurs.

---

## 4. Le cadre légal en France (factuel et prudent)

### 4.1 Email aux professionnels (B2B)

- **Règle CNIL** : la prospection électronique d'un professionnel peut reposer sur l'**intérêt légitime** si l'objet du message est en rapport avec sa profession, s'il a été informé de l'utilisation de ses coordonnées et s'il peut s'y opposer simplement ([CNIL, prospection par courrier électronique](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel) ; [CNIL, communications électroniques, page datée du 10 juin 2026](https://www.cnil.fr/fr/communication-electronique-quelles-regles)). Pour Fitted, proposer des créateurs au fondateur ou au responsable marketing d'une marque est clairement lié à sa fonction.
- **Adresses génériques** (contact@, info@) : la CNIL indique qu'elles concernent des personnes morales et « ne sont pas soumises » à ces principes ([CNIL](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel)).
- **Chaque message** doit permettre d'identifier l'expéditeur et de refuser simplement de nouvelles sollicitations. La CNIL recommande une **liste d'opposition (« liste repoussoir »)** prise en compte durablement, et une information sur l'origine des données en B2B ([CNIL](https://www.cnil.fr/fr/communication-electronique-quelles-regles)).
- **Reconstitution d'adresses** (prenom.nom@domaine) : admise sur la même base d'intérêt légitime si l'organisme a un intérêt réel à contacter la personne ([CNIL](https://www.cnil.fr/fr/reconstitution-adresses-professionnelles-quel-cadre)).
- **Données collectées en ligne** (sites, réseaux sociaux) : leur réutilisation à des fins de prospection, sans consentement, n'est possible que si les personnes peuvent raisonnablement s'y attendre. La CNIL apprécie cela selon plusieurs indices : nature du site, conditions d'utilisation, objet de la prospection ([CNIL, juin 2024](https://cnil.fr/fr/ouverture-et-reutilisation-de-donnees-personnelles-sur-internet-la-cnil-publie-ses-recommandations) ; [focus moissonnage](https://www.cnil.fr/fr/focus-interet-legitime-collecte-par-moissonnage)). L'exemple à éviter : **KASPR, sanctionnée de 240 000 €** pour avoir aspiré des coordonnées sur LinkedIn ([CNIL](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000)).
- **Conservation** : 3 ans à compter de la collecte ou du dernier contact venant du prospect. Une simple ouverture d'email ne compte pas ([Lefebvre Dalloz, référentiel CNIL de gestion commerciale](https://open.lefebvre-dalloz.fr/droit-affaires/protection-donnees-personnelles/duree-conservation-donnees-personnelles_a93003) ; [référentiel CNIL](https://cnil.fr/fr/la-gestion-commerciale)).
- **Risque réel** : 83 sanctions CNIL en 2025, dont 10 pour prospection ([bilan CNIL, février 2026](https://cnil.fr/fr/bilan-sanctions-2025)). Exemples : Solocal, 900 000 € en mai 2025 pour démarchage sans consentement ([CNIL](https://cnil.fr/fr/cloture-injonction-solocal-marketing-services)) ; 6 organismes sanctionnés pour prospection entre juin et octobre 2026 ([CNIL](https://cnil.fr/fr/node/169161)).
- **Délivrabilité** (règles des messageries, pas la loi) :
  - Gmail et Yahoo exigent SPF ou DKIM pour tous, plus SPF, DKIM et DMARC, un taux de plaintes inférieur à 0,3 % et le désabonnement en un clic au-delà de 5 000 messages par jour ;
  - Microsoft applique des règles proches depuis mai 2025 ([Red Sift](https://redsift.com/guides/bulk-email-sender-requirements), [Mailgun](https://mailgun.com/resources/research/yahoogle-bulk-senders)) ;
  - Fitted est loin de ces volumes, mais respecter ces règles protège la boîte de réception.

### 4.2 Créateurs (adresse gmail, DM)

- Pour un particulier, la prospection électronique exige en principe un **consentement préalable** ([CNIL](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel)). Inviter un créateur sur une plateforme est bien de la prospection, même si l'inscription est gratuite : la CNIL qualifie un message selon son objectif, pas seulement selon son contenu ([CNIL](https://www.cnil.fr/fr/communication-electronique-quelles-regles)).
- **Zone grise et lecture prudente** : un créateur qui publie une adresse « contact pro / collab » sur un compte professionnel exerce une activité (souvent en micro-entreprise), et un message sur des collaborations concerne cette activité. Le régime B2B (intérêt légitime, information, opposition) est alors défendable. **Une adresse personnelle sans mention professionnelle, ou un compte privé ou non professionnel, relève plutôt du régime des particuliers : on s'abstient.**
- **Règles pratiques recommandées :**
  - ne contacter que les créateurs avec un compte professionnel ou créateur et une invitation explicite à la collaboration en bio ;
  - indiquer dans chaque message d'où vient l'adresse et comment s'opposer ;
  - 3 messages au maximum ;
  - liste d'opposition commune email et handle.
- **DM** : plusieurs juristes estiment que les messages sur les réseaux sociaux suivent le régime de l'email (article L.34-5 du CPCE) dès qu'ils ont un but commercial ([CMS](https://cms.law/fr/fra/legal-updates/prospection-commerciale-et-rgpd-vers-un-durcissement-du-cadre-juridique)). La CNIL ne le dit pas expressément sur ses pages. Il faut appliquer les mêmes précautions qu'à l'email.
- **Conditions d'utilisation d'Instagram** : Instagram ne publie pas de plafond officiel de DM, et les outils qui demandent un mot de passe ou simulent un navigateur sont considérés comme contraires aux conditions ([Metricool](https://metricool.com/is-instagram-dm-automation-safe/), [Superprofile](https://superprofile.bio/guides/instagram-dm-limits)). `worker/outreach/instagram_dm.py` utilise instagrapi, une API privée non officielle : **le compte risque d'être restreint.**
- **Mineurs** : exclure les comptes de mineurs. Le travail des enfants influenceurs est encadré par la loi du 19 octobre 2020, et la loi de 2023 renforce cette protection.

### 4.3 Loi influence du 9 juin 2023 (n° 2023-451), modifiée par l'ordonnance du 6 novembre 2024

- **Interdits** pour les influenceurs : promotion de la chirurgie et de la médecine esthétiques, de l'abstention thérapeutique, des produits de nicotine, des animaux non domestiques (hors établissements autorisés), entre autres ([vie-publique](https://www.vie-publique.fr/loi/288793-loi-influenceurs-proposition-de-loi-delaporte-vojetta), [Fnac Le Claireur](https://leclaireur.fnac.com/article/304790-images-retouchees-publicites-interdites-ce-que-change-la-premiere-loi-sur-les-influenceurs/)).
- **Encadrés** :
  - jeux d'argent : uniquement sur des plateformes capables d'exclure les mineurs ;
  - produits financiers et crypto-actifs : acteurs autorisés uniquement ;
  - alcool : loi Evin ;
  - produits de santé et dispositifs médicaux : code de la santé publique ;
  - compléments alimentaires et allégations santé : réglementés ;
  - formations : promotion encadrée ([Centre Inffo](https://www.centre-inffo.fr/site-droit-formation/actualites-droit/influenceurs-la-loi-encadre-la-promotion-dactions-de-formation)).
- **Mentions obligatoires** sur les contenus : « Publicité » ou « Collaboration commerciale », et « Images retouchées » ou « Images virtuelles » le cas échéant.
- **Contrat écrit** : obligatoire entre l'influenceur, son agent et l'annonceur, sous peine de nullité, au-delà d'un seuil. Le **décret n° 2025-1137 du 28 novembre 2025** fixe ce seuil à **1 000 € HT** par an et par objectif promotionnel, **avantages en nature compris** (produits offerts), à compter du 1er janvier 2026. Mentions requises :
  - identité et coordonnées des parties, pays de résidence fiscale ;
  - missions, plateformes ;
  - rémunération ou valeur des produits ;
  - droits et obligations, propriété intellectuelle ;
  - droit français applicable ([BDM, janvier 2026](https://www.blogdumoderateur.com/partenariats-marques-influenceurs-nouvelles-regles-2026/), [De Gaulle Fleurance](https://www.degaullefleurance.com/en/actualites/commercial-influence-france-the-decree-of-28th-november-2025-finally-renders-article-8-of-the-french-influencers-act-operational/), [Légifrance](https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000052950561)).
- **Fitted est probablement un « agent d'influenceur »**, défini comme la personne qui représente ou met en relation, contre rémunération, des influenceurs et des annonceurs ([Univ. Lille, synthèse](https://master-droitdeladistribution.univ-lille.fr/fileadmin/user_upload/master-droitdeladistribution/Documents/BLOG_JURIDIQUE_INFLUENCEURS.pdf)). Conséquences :
  - contrat écrit avec le créateur, avec la commission et son mode de calcul ;
  - **responsabilité solidaire** de l'annonceur, de l'influenceur et de l'agent envers les tiers ([DAJ Bercy](https://www.economie.gouv.fr/node/3222759)).
- **Sanctions** : jusqu'à 300 000 € d'amende et une interdiction d'exercer pour les manquements les plus graves.
- **À faire valider par un avocat** : la qualification exacte de Fitted et ses contrats types.

---

## 5. KPIs et objectifs réalistes

Le **taux d'ouverture n'est plus fiable** : Apple Mail précharge les pixels, ce qui compte des ouvertures fantômes ([Twilio](https://www.twilio.com/en-us/resource-center/apple-mail-privacy-protection-email-senders-adapt), [Instantly](https://instantly.ai/blog/email-open-tracking-how-it-works-accuracy-rates-and-why-your-open-metrics-may-be-wrong)). On pilote donc par les réponses, les rendez-vous et les signatures.

### Marques

| KPI | Définition | Objectif réaliste (premiers mois) | Déjà mesuré ? |
|---|---|---|---|
| Taux de rebond | rejets ÷ envois | inférieur à 2 % | Oui (`bounce_rate`, `stats.py`) |
| Taux de réponse | prospects ayant répondu ÷ contactés | 5 à 8 % (au-delà de 10 % : excellent) | Oui (`reply_rate`) |
| Réponses positives | positives ÷ contactés | 2 à 4 % | Oui (`positive_rate`) |
| Taux de rendez-vous | rendez-vous ÷ contactés | 1,5 à 3 % (environ 40 à 60 % des réponses positives) | Partiel : le statut `meeting` existe, mais il n'y a pas de taux dans `email_stats` |
| Présence aux rendez-vous | rendez-vous tenus ÷ pris | au moins 80 % | Non |
| Signature | signées ÷ rendez-vous | 20 à 35 % | Partiel (entonnoir `signed`) |
| Cycle de vente | du premier contact à la signature | 2 à 6 semaines pour une PME | Non |
| Délai de réponse à une réponse positive | du message reçu à notre réponse | moins de 2 h ouvrées | Non. C'est pourtant le facteur le plus simple à améliorer. |
| Part des réponses par étape | réponses à l'étape n ÷ total des réponses | environ 55 à 60 % à l'étape 1, le reste en relance | Non (`messages.step` existe) |
| Réponses par signal, source, accroche, variante | pour recalibrer le score | à comparer entre eux | Partiel : par source (`/stats/sources`) et par séquence |
| Plaintes ou « STOP » | désinscriptions ÷ contactés | inférieur à 1 % | Partiel (sentiment `negative`) |

**Calcul de l'entonnoir d'une boîte mail :**
- 40 emails par jour sur une séquence de 4 étapes, soit environ 10 nouveaux prospects par jour, donc environ 200 par mois ;
- avec 6 % de réponses, cela fait 12 réponses ;
- avec 3 % de positives, 6 réponses positives, donc 3 à 4 rendez-vous ;
- soit **environ une signature par mois et par boîte mail**.

C'est pour cela qu'il faut 2 à 3 boîtes d'envoi, le téléphone, les partenaires et les salons pour viser 4 à 6 marques par mois.

### Créateurs

| KPI | Objectif |
|---|---|
| Taux de réponse (DM ou email) | 10 à 20 % |
| Inscription ÷ contactés | 5 à 12 % |
| Activation (profil complet et première candidature) ÷ inscrits | 40 à 60 % |
| Première collaboration sous 60 jours ÷ inscrits actifs | au moins 30 % |
| Parrainage | au moins 0,2 filleul actif par créateur actif |
| Liquidité | 10 à 20 créateurs qualifiés par campagne active (niche et ville) |
| Note des créateurs par les marques | au moins 4,5 sur 5 |

---

## 6. Top 10 des recommandations pour le CRM (impact et effort)

| # | Recommandation | Impact | Effort | Existe déjà ? / À ajouter |
|---|---|---|---|---|
| 1 | **Signal « travaille déjà avec des créateurs »** : croiser `creators.marques_partenaires` avec `brands.instagram_handle`. Bonus dans le score, et accroche du type « J'ai vu que @x a présenté {marque} ». Proposer ensuite ce créateur ou des profils proches. | Très fort | Faible | La donnée existe (`partnerships()` dans `worker/sources/creators.py`). Seul `match_score` l'utilise (`api/routers/matching.py`). À ajouter : une colonne `nb_createurs_cites` et une branche de `accroche()` dans `worker/outreach/sequences.py`. |
| 2 | **Premier message plus court, avec une demande d'intérêt** : moins de 90 mots, sans pitch, en remplaçant « 15 minutes cette semaine ? » par « Je vous envoie 3 profils ? ». Joindre les 3 meilleurs profils issus de `suggest` à la réponse positive. | Très fort | Faible | Modèles dans `dashboard/src/lib/templates.js`, à réécrire (voir § 3.3). Matching dans `api/routers/matching.py` (`suggest`, `pitch`). |
| 3 | **Liste d'opposition globale** (email, domaine, handle) vérifiée avant toute inscription et tout envoi. Pied de message avec identité, origine de la donnée et lien vers la politique de confidentialité. Mention STOP en tutoiement pour les créateurs. En-tête `List-Unsubscribe`. Exclusion automatique des domaines interdits. | Fort (risque juridique) | Faible | Partiel. `OPT_OUT` est dans `sequences.py`. `replies.py` passe la fiche en `lost`, mais une même marque réimportée sous une autre fiche peut être recontactée. `compose()` dans `worker/outreach/mailer.py` n'a pas de `List-Unsubscribe`. Le champ `avertissement` de `worker/domains.py` n'est qu'informatif. |
| 4 | **Ajouter la fraîcheur des signaux au score** : date de début des pubs (`ad_delivery_start_time`), date du signal, et décote après 30 ou 90 jours. Rééquilibrer en adéquation (45) et intention (55). | Fort | Moyen | Le score sur 100 existe (`brand_score_base` dans `api/schema.sql`, `worker/enrichment/scoring.py`). Il faut ajouter des colonnes `signal_*_at` et le champ dans `META_FIELDS` (`worker/sources/brands.py`). |
| 5 | **Séquences multicanal** : étapes de type « tâche » (LinkedIn, appel, DM manuel) qui créent une tâche datée et mettent la séquence en pause jusqu'à ce qu'elle soit faite. | Fort | Moyen | Les tâches existent (`api/routers/tasks.py`, créées par `replies.py`). `process_sequences` ne connaît que `email` et `instagram_dm`. |
| 6 | **Nouvelles sources de signaux** : France Travail (offres marketing et influence), BODACC (créations d'établissements, et procédures collectives pour exclure), import CSV d'exposants de salons, posts « nouvelle collection » via HikerAPI. | Fort | Moyen | Non. Sources actuelles : Instagram, Maps, Meta Ads, registre (`worker/sources/brands.py`). |
| 7 | **Délivrabilité** : domaine d'envoi secondaire échauffé, vérification SPF, DKIM et DMARC dans les réglages, 25 à 40 envois par boîte, plusieurs boîtes en rotation, aucun pixel. | Fort | Faible à moyen | Partiel : plafond `daily_limit` (`worker/config.py`, réglages), créneaux du lundi au vendredi de 9 h à 18 h (`scheduler.py`), pause aléatoire. Ni rotation ni vérification DNS. |
| 8 | **KPIs manquants** : taux de rendez-vous, part des réponses par étape, réponses par signal et par accroche (IA ou règle), test A/B de deux variantes par étape, délai de réponse aux réponses positives, activation des créateurs. | Moyen à fort | Moyen | Partiel : `api/routers/stats.py` (réponses, positives, rebonds, par séquence, par source). Il faut stocker la variante et l'accroche utilisée dans `messages`. |
| 9 | **DM Instagram en mode assisté** : préparer le message dans le CRM, puis l'envoyer à la main depuis l'application (copier, ouvrir le profil). Sinon, 15 par jour au maximum sur un compte dédié. | Moyen (protège le compte) | Faible | Envoi automatique via instagrapi (`worker/outreach/instagram_dm.py`, `MAX_DMS_PER_DAY = 20`). |
| 10 | **Boucle de croissance côté créateurs** : code de parrainage (`referred_by`), statut « ambassadeur », recrutement déclenché par campagne (« une marque {domaine} cherche 5 créateurs à {ville} »), et filtre de séquence sur les champs requis (`{ville}`, `{abonnes}`). | Moyen à fort | Moyen | Non. Les séquences créateurs existent (`templates.js`, `sequences.py`) mais restent génériques. L'inscription automatique ne filtre que par domaine et score (`auto_enroll`). |

---

## 7. Angles par domaine

Les domaines de `worker/domains.py` sont regroupés en 10 groupes. Les mots-clés de recherche (`hashtags`, `ig`, `maps`, `ads`, `naf`) y sont déjà définis. Ci-dessous, l'angle commercial de chaque groupe, pour écrire les accroches et les relances. Le groupe « Engagé & local » est traité avec Tech & services.

### Mode & accessoires
(mode, mode homme, chaussures, maroquinerie, lingerie, lunettes, bijoux, montres, seconde main, luxe)
- **Problème business** : beaucoup de références, des collections qui tournent vite, des retours produits coûteux. La cliente veut voir la pièce portée sur une silhouette qui lui ressemble. Les coûts d'acquisition Meta montent.
- **Argument Fitted** : des contenus portés par 5 à 10 morphologies et styles différents à chaque collection, réutilisables en publicité (partnership ads) et sur les fiches produit. Moins de retours grâce à des essayages réels.
- **Saisonnalité** :
  - prospecter en **janvier** (soldes, Who's Next, préparation printemps-été) ;
  - **mars-avril** (fête des mères, mariages, printemps) ;
  - **juin** (soldes d'été) ;
  - **fin août à septembre** (rentrée, Who's Next de septembre, automne-hiver) ;
  - **octobre-novembre** (Black Friday, cadeaux de Noël, surtout bijoux et maroquinerie).
- **Créateurs à proposer** : mode « looks du jour », grande taille ou morphologie (lingerie, prêt-à-porter), seconde main et mode durable, mode homme ; pour les bijoux, créateurs aux contenus très détaillés (gros plans, mains).
- **Vigilance** : mention « Images retouchées » pour les photos de silhouette modifiées (filtre, IA). Pour la lingerie, vérifier l'âge du créateur et du public. Contrefaçon : refuser les revendeurs de « dupes ». Allégations écologiques (« éco-responsable ») à justifier.

### Beauté & bien-être
(beauté, parfums, coiffure, ongles, bien-être, yoga, nutrition, spa)
- **Problème business** : un marché saturé où la confiance décide. Il faut des tests sincères (texture, avant-après, routine) et de la preuve sociale pour lancer un produit.
- **Argument Fitted** : des créateurs vérifiés (vraie audience française, pas de faux abonnés), filtrés par type de peau, de cheveux ou de pratique, pour des tests et des avis détaillés. Les mentions légales sont vérifiées.
- **Saisonnalité** :
  - **janvier** (bonnes résolutions, détox, sport, yoga) ;
  - **mars-avril** (solaire, fête des mères) ;
  - **mai-juin** (été, solaire, minceur à cadrer) ;
  - **septembre** (rentrée, routine cheveux et peau) ;
  - **octobre-novembre** (coffrets de Noël, Cosmetic 360 en octobre).
  Pour les instituts, spas et onglerie, prospecter avant les fêtes et la Saint-Valentin.
- **Créateurs à proposer** : skincare et « ingrédients », make-up tuto, cheveux texturés ou bouclés, nail art local, yoga et méditation, coiffeurs et coiffeuses créateurs.
- **Vigilance** :
  - **médecine et chirurgie esthétiques interdites** (injections, épilation laser médicale, certains soins « médicaux » d'instituts : à exclure) ;
  - allégations cosmétiques contrôlées : pas d'effet thérapeutique ;
  - compléments alimentaires et nutrition : allégations santé strictement encadrées (avertissement `AVERT_COMPLEMENTS` déjà présent) ;
  - « Images retouchées » pour les avant-après filtrés.

### Santé & médical
(pharmacie et parapharmacie, dentaire, audition, kiné et ostéo, cliniques, matériel médical, santé mentale)
- **Problème business** : pharmacies, parapharmacies et fabricants de dispositifs grand public (brosses électriques, aligneurs, protections auditives, orthèses de confort) cherchent à se différencier en ligne. Les professionnels de santé, eux, ont des règles de communication très strictes.
- **Argument Fitted** : de la pédagogie et de la prévention par des créateurs « santé » sérieux (pharmaciens, kinés créateurs), sur des **produits sans prescription**, avec des contrats et des contenus relus avant publication.
- **Saisonnalité** : **septembre-octobre** (rentrée, prévention de l'hiver, Octobre rose, Movember en novembre) ; **janvier** (bonnes résolutions) ; **mai-juin** (solaire, allergies) ; Mois sans tabac en novembre : la nicotine est interdite, mais l'arrêt du tabac relève de la prévention, à cadrer.
- **Créateurs à proposer** : professionnels de santé créateurs (pharmaciens, kinés, dentistes) dont l'ordre professionnel le permet ; créateurs handicap et autonomie (matériel médical) ; santé mentale, avec beaucoup de prudence.
- **Vigilance (forte)** :
  - la publicité des professionnels de santé est réglementée ;
  - médicaments et dispositifs médicaux : code de la santé publique ;
  - abstention thérapeutique interdite ;
  - médecine esthétique interdite ;
  - aucune promesse de guérison.
  **Recommandation** : ne prospecter que les marques de parapharmacie et de produits grand public, jamais les cabinets et cliniques pour de la promotion d'actes. Les avertissements existent déjà (`AVERT_SANTE`, `AVERT_PHARMACIE`, `AVERT_DISPOSITIFS`, `AVERT_SOIGNANTS`).

### Alimentation & restauration
(food, restaurants, boulangerie, épicerie fine, café, vins et spiritueux, bio, traiteur)
- **Problème business** : les commerces locaux doivent remplir la salle en semaine et se faire découvrir. Les marques food en ligne doivent faire goûter et justifier un prix premium.
- **Argument Fitted** : des créateurs **locaux** (même ville, `match_score` donne déjà +15) pour des visites, des dégustations filmées et des recettes. Un code promo ou une offre de réservation rend le résultat mesurable.
- **Saisonnalité** : **janvier** (Veganuary, galettes) ; **février** (Saint-Valentin, Chandeleur) ; **mars-avril** (Pâques, chocolat) ; **mai-juin** (terrasses, barbecue, fête des pères) ; **septembre** (rentrée, Fête de la gastronomie) ; **octobre-décembre** (vendanges, Noël, coffrets, épicerie fine, traiteurs). Pour les restaurants, éviter le coup de feu et appeler entre 15 h et 17 h.
- **Créateurs à proposer** : food locaux (« bonnes adresses [ville] »), recettes faciles, healthy et vegan, pâtisserie ; pour le vin, uniquement des créateurs à l'audience majeure.
- **Vigilance** :
  - **alcool : loi Evin** (avertissement `AVERT_ALCOOL`) : contenu informatif, pas de lien avec la fête ou la séduction, audience majeure ;
  - aliments gras, sucrés, salés : vérifier les mentions sanitaires obligatoires pour la publicité alimentaire ;
  - allégations « bio » ou « local » à prouver.

### Maison & quotidien
(lifestyle, maison, mobilier, jardin, bricolage, cuisine, électroménager…)
- **Problème business** : panier moyen élevé, décision longue. Il faut se projeter dans un vrai intérieur. Les catalogues sont larges et les photos studio peu inspirantes.
- **Argument Fitted** : des créateurs déco, rénovation ou jardin qui montrent le produit dans de vrais intérieurs (avant-après, tutos). Leurs contenus restent pertinents longtemps, sur Pinterest comme sur YouTube Shorts.
- **Saisonnalité** : **janvier** (Maison&Objet du 14 au 18 janvier 2027, soldes, rangement) ; **mars-mai** (jardin, bricolage, terrasse : le pic du secteur) ; **août-septembre** (rentrée, déménagements, Maison&Objet de septembre) ; **octobre-novembre** (déco de Noël, Black Friday électroménager).
- **Créateurs à proposer** : déco et home tour, rénovation et DIY, jardin et potager, cuisine et ustensiles, organisation et rangement.
- **Vigilance** : allégations énergétiques ou écologiques (électroménager) à justifier ; sécurité des tutos de bricolage ; garanties et SAV clairement indiqués.

### Famille & animaux
(famille, bébé, jouets, animaux)
- **Problème business** : des parents très prescripteurs entre eux, qui ont besoin de confiance (sécurité, composition). Pour les animaux, une communauté passionnée et fidèle.
- **Argument Fitted** : des créateurs parents ou propriétaires d'animaux vérifiés, avec des tests longs (« 1 mois avec… »), et une conformité gérée (images d'enfants, mentions).
- **Saisonnalité** : **janvier-février** (listes de naissance, salon Baby) ; **avril-mai** (fête des mères, beaux jours) ; **août** (rentrée scolaire : le pic) ; **octobre-novembre** (jouets de Noël : prospecter dès **septembre**) ; pour les animaux, **printemps** (antiparasitaires, adoptions) et Noël.
- **Créateurs à proposer** : parents (« momfluenceuses » et « dadfluenceurs »), éducation et Montessori, familles nombreuses, créateurs animaux (chiens, chats, NAC domestiques).
- **Vigilance** :
  - **enfants influenceurs** : loi du 19 octobre 2020 (autorisations, revenus consignés) ; à éviter, ou faire cadrer par contrat ;
  - promotion d'**animaux non domestiques interdite** ;
  - jouets : normes de sécurité, pas d'incitation directe des enfants à l'achat ;
  - aucune donnée sur les enfants dans le CRM.

### Sport & loisirs
(sport, fitness, outdoor, vélo, glisse, jeux vidéo, livres, musique, photo, loisirs créatifs)
- **Problème business** : des pratiquants exigeants, qui font confiance à ceux qui pratiquent. Des produits techniques difficiles à expliquer par une fiche produit. Des pics saisonniers marqués.
- **Argument Fitted** : des créateurs par discipline (running, trail, muscu, yoga, vélo, ski, surf), qui testent en conditions réelles sur plusieurs semaines. Les niches loisirs (livres, jeux vidéo, loisirs créatifs) ont des communautés très engagées.
- **Saisonnalité** : **janvier** (résolutions fitness) ; **mars-avril** (préparation des courses, vélo, outdoor) ; **juin** (été, glisse) ; **septembre** (rentrée sportive, rentrée littéraire) ; **octobre-novembre** (ski, jeux vidéo et livres de Noël).
- **Créateurs à proposer** : coachs, sportifs amateurs, outdoor et rando, bookstagram et booktok, gaming, DIY et crochet.
- **Vigilance** :
  - compléments sportifs : allégations santé ;
  - promotion de **pronostics sportifs ou jeux d'argent** interdite ou encadrée ;
  - jeux vidéo : public mineur et loot boxes ;
  - sécurité des pratiques (pas de « défis » dangereux).

### Voyage & sorties
(voyage, hôtels, événementiel, mariage)
- **Problème business** : remplir les basses saisons, se démarquer des plateformes de réservation, inspirer avant la décision.
- **Argument Fitted** : des créateurs voyage et locaux pour des séjours ou des visites, avec réservation directe (code ou lien), et des contenus « inspiration » réutilisables. Pour le mariage et l'événementiel, des créateurs « préparatifs ».
- **Saisonnalité** : **janvier-février** (réservations d'été, salons du mariage) ; **mars-avril** (ponts de mai, été) ; **septembre** (arrière-saison, séminaires) ; **octobre-novembre** (marchés de Noël, réveillons, ski). Pour les hôtels, prospecter **3 à 4 mois avant** la saison creuse à remplir.
- **Créateurs à proposer** : voyage en couple ou en famille, road trip France, « week-end à [ville] », mariage et préparatifs, sorties culturelles locales.
- **Vigilance** : un séjour offert est un **avantage en nature qui compte dans le seuil de 1 000 € HT** (contrat écrit) ; pratiques commerciales trompeuses (prix « à partir de ») ; animaux sauvages (excursions) interdits en promotion.

### Tech & services (et e-commerce, finance, formation, emploi, engagé & local)
(tech, applications, e-commerce, immobilier, auto, finance, formation, emploi, écologie, associations, artisans)
- **Problème business** : produits immatériels à expliquer, coût d'acquisition élevé, besoin de démonstrations et de preuves d'usage. Pour les e-commerçants généralistes, besoin de volume de contenus pour la publicité.
- **Argument Fitted** : des créateurs qui font la démo (unboxing, tutoriel, « je teste pendant 30 jours ») ; des contenus UGC pour la publicité ; un résultat mesurable (téléchargements, codes). Pour les artisans et associations, de la visibilité locale à petit budget.
- **Saisonnalité** : **janvier** (résolutions, budget, formation) ; **septembre** (rentrée, nouvelles applis, emploi) ; **novembre** (Black Friday, tech de Noël) ; pour l'immobilier et l'auto, **printemps** ; pour les associations, **fin d'année** (dons).
- **Créateurs à proposer** : tech et gadgets, productivité, finance personnelle (à cadrer), éco-responsable, artisans et savoir-faire, créateurs « carrière ».
- **Vigilance (forte pour la finance)** :
  - produits financiers et **crypto-actifs : acteurs autorisés uniquement** (avertissement `AVERT_FINANCE`) ;
  - promotion des formations encadrée ([Centre Inffo](https://www.centre-inffo.fr/site-droit-formation/actualites-droit/influenceurs-la-loi-encadre-la-promotion-dactions-de-formation)) ;
  - crédit : mentions obligatoires ;
  - applis : pas d'avis fictifs ;
  - écologie : allégations environnementales à prouver.

---

## 8. Signaux dans une bio ou sur un site

À intégrer comme règles simples, en complément de l'IA (`worker/enrichment/ai.py`). Le texte est normalisé en minuscules et sans accents avant comparaison, comme le fait déjà `textutils`.

### 8.1 Marques : mots qui trahissent un bon prospect

| Signal | Exemples de mots ou motifs | Ce que ça dit | Effet proposé |
|---|---|---|---|
| Vend en ligne | « livraison offerte », « livraison gratuite dès », « e-shop », « boutique en ligne », « shop now », « lien en bio », « click & collect », « paiement en 3x » | E-commerce actif, ROI mesurable | +5 (s'ajoute à `est_ecommerce`) |
| Utilise déjà des codes | « code promo », « -10 % avec le code », « offre de bienvenue », « parrainage » | Culture de l'acquisition, codes créateurs faciles | +4 |
| Ouvert aux créateurs | « collab », « collaboration », « ambassadeur », « ambassadrice », « devenir ambassadeur », « influenceurs », « UGC », « créateurs bienvenus », « programme ambassadeur » | Le canal est déjà pensé | +8 |
| Lancement | « nouvelle collection », « nouveauté », « précommande », « bientôt disponible », « drop », « édition limitée », « lancement » | Échéance naturelle | +6, avec décote dans le temps |
| Identité forte | « made in France », « fabriqué en France », « artisanal », « fait main », « atelier », « slow fashion », « éco-responsable », « bio », « vegan », « Ulule », « KissKiss » | Histoire à raconter, adapté à la micro-influence | +3 |
| Croissance | « nous recrutons », « on recrute », « rejoignez l'équipe », « nouvelle boutique », « ouverture », « levée de fonds » | Budget et dynamique | +5 |
| Contact presse ou partenariats | « presse@ », « partenariat@ », « collab@ », « marketing@ », « contact pro » | Bonne adresse à cibler | Priorité d'email (déjà en partie dans `PRIORITY`, `website.py`) |

### 8.2 Marques : mots qui l'éliminent ou le déclassent

| Signal | Exemples | Raison | Effet |
|---|---|---|---|
| Revendeur ou dropshipping | « revendeur officiel », « distributeur », « grossiste », « dropshipping », « multimarques » (à nuancer pour les concept stores) | Pas de marque propre, budget et décision ailleurs | -15, ou exclusion pour le dropshipping |
| Concurrent ou intermédiaire | « agence », « agence d'influence », « agence de communication », « régie », « talent management », « plateforme d'influence » | Concurrent, ou partenaire potentiel à traiter à part | Exclusion de la prospection marque, avec un tag « partenaire potentiel » |
| Média ou compte non commercial | « média », « magazine », « actu », « compte fan », « fan page », « humour », « citations », « repost » | Pas d'acheteur | Exclusion |
| Secteur interdit | « chirurgie esthétique », « injections », « botox », « acide hyaluronique », « laser médical », « puff », « vape », « e-cigarette », « sachets de nicotine », « paris sportifs », « pronostics », « crypto », « trading », « forex » | Loi influence | Exclusion (domaines interdits), ou avertissement pour les secteurs encadrés |
| Refus explicite | « pas de collab », « no collab », « pas de démarchage », « no DM », « pas de sollicitations » | Opposition affichée | Exclusion et ajout à la liste d'opposition |
| Inactif | dernier post de plus de 6 mois, site en erreur, « fermé définitivement » sur Google, procédure collective au BODACC | Pas de budget ou plus d'activité | Exclusion (statut opérationnel déjà filtré dans `from_google_maps`) |

### 8.3 Créateurs : mots qui trahissent un bon prospect

| Signal | Exemples | Effet proposé |
|---|---|---|
| Ouvert aux collaborations | « collab », « DM pour collab », « pour toute collaboration », « partenariats », « contact pro », « booking », « business inquiries », « kit média », « media kit » | +10, et base légale plus solide pour un email (adresse publiée pour cela) |
| Professionnalisé | adresse email en bio, « contact@ » à son nom, lien vers un kit média, statut de compte créateur ou professionnel, agence non mentionnée | +5 |
| Déjà en collaboration, et conforme | « #collaborationcommerciale », « partenariat rémunéré », « produit offert », codes promo à son nom | +5 (`partnerships()` existe déjà) |
| Local et niche | ville en bio (« Lyon », « Bordeaux »), niche claire (« maman de 3 », « runneuse », « skincare ») | +3, et utile au matching par ville |
| Langue et pays | bio en français, ville française, drapeau FR | `french_signal` existe déjà |

### 8.4 Créateurs : mots qui l'éliminent

| Signal | Exemples | Raison |
|---|---|---|
| Déjà représenté | « représenté par », « agence : », « management : », « booking via @agence » | Passer par l'agent. Ne pas exclure, mais changer d'interlocuteur et de message. |
| Pas un créateur | « boutique », « shop », « marque », « restaurant », « institut » (c'est une marque : à basculer en prospect marque), « média », « compte fan », « repost », « citations » | Mauvaise cible, à requalifier |
| Refus explicite | « pas de collab », « no collab », « pas de DM pro », « pas de sollicitation » | Opposition : exclusion et liste d'opposition |
| Mineur | « 15 ans », « 16 ans », « collégienne », « lycéen », « 2010 » en bio | Exclusion (protection des mineurs) |
| Contenus incompatibles | promotion répétée de secteurs interdits (pronostics, crypto, injections), contenu adulte | Risque de responsabilité solidaire : exclusion |
| Audience suspecte | ratio abonnements sur abonnés supérieur à 1, engagement inférieur à 0,5 % avec plus de 20 000 abonnés, pics d'abonnés, commentaires génériques | Faux abonnés probables : à vérifier avant de proposer |

---

## Sources principales (rappel)

- CNIL :
  - [Prospection par courrier électronique](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel)
  - [Communications électroniques (2026)](https://www.cnil.fr/fr/communication-electronique-quelles-regles)
  - [Reconstitution d'adresses](https://www.cnil.fr/fr/reconstitution-adresses-professionnelles-quel-cadre)
  - [Réutilisation des données en ligne](https://cnil.fr/fr/ouverture-et-reutilisation-de-donnees-personnelles-sur-internet-la-cnil-publie-ses-recommandations)
  - [KASPR](https://www.cnil.fr/en/data-scraping-kaspr-fined-eu240000)
  - [Bilan des sanctions 2025](https://cnil.fr/fr/bilan-sanctions-2025)
- Loi influence et décret de 2025 :
  - [DAJ Bercy](https://www.economie.gouv.fr/node/3222759)
  - [BDM, règles 2026](https://www.blogdumoderateur.com/partenariats-marques-influenceurs-nouvelles-regles-2026/)
  - [Légifrance, décret n° 2025-1137](https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000052950561)
  - [De Gaulle Fleurance](https://www.degaullefleurance.com/en/actualites/commercial-influence-france-the-decree-of-28th-november-2025-finally-renders-article-8-of-the-french-influencers-act-operational/)
- Démarchage téléphonique (août 2026) : [actu-juridique](https://www.actu-juridique.fr/affaires/droit-economique/reforme-du-demarchage-telephonique-mise-en-pratique-depuis-le-11-aout-2026/), [Club des juristes](https://www.leclubdesjuristes.com/en-bref/demarchage-telephonique-le-consentement-prealable-devient-obligatoire-a-partir-du-11-aout-2026-17147/)
- Benchmarks : [Instantly 2026](https://instantly.ai/cold-email-benchmark-report-2026), [Belkins](https://belkins.io/blog/cold-email-response-rates), [Smartlead](https://www.smartlead.ai/benchmarks), [Saleshandy](https://saleshandy.com/blog/cold-email-statistics/), [Gong](https://www.gong.io/blog/does-cold-email-even-work-any-more-heres-what-the-data-says), [Gong CTA](https://www.gong.io/blog/this-surprising-cold-email-cta-will-help-you-book-a-lot-more-meetings), [Expandi LinkedIn](https://expandi.io/state-of-linkedin-outreach-h2-2026/), [Overloop FR](https://overloop.com/fr/blog/linkedin-vs-email-prospection-b2b), [lemlist multicanal](https://lemlist.com/blog/multichannel-outbound-strategy-best-practices-that-actually-scale)
- Marché : [ARPP et France Pub via La Réclame](https://lareclame.fr/arpp-francepub-influence-332618), [Kolsquare 2026/2027](https://www.kolsquare.com/fr/etudes-et-livres-blancs/futur-marketing-influence-france-2026-2027), [Siècle Digital, Reech](https://siecledigital.fr/2026/01/22/marketing-dinfluence-des-budgets-en-hausse-et-des-pratiques-plus-matures-en-france/)
- Données : [Meta ads_archive](https://developers.facebook.com/docs/graph-api/reference/ads_archive/), [API BODACC](https://www.data.gouv.fr/dataservices/api-bulletin-officiel-des-annonces-civiles-et-commerciales-bodacc), [API Offres d'emploi](https://www.data.gouv.fr/fr/dataservices/api-offres-demploi/), [TikTok Commercial Content API](https://developers.tiktok.com/products/commercial-content-api)

## Revue de la vague 2 (4 décembre 2026)

Fichiers relus :
- `dashboard/src/lib/templates.js` ;
- `accroche`, `footer` et `with_footer` dans `worker/outreach/sequences.py` ;
- `pitch()` dans `api/routers/matching.py` ;
- `worker/domains.py`.

Questions posées à chaque texte :
- Décroche-t-il un échange ?
- Est-il crédible pour une marque de 5 à 50 personnes ?
- Le ton est-il juste (vous ou tu) et le texte neutre en genre ?
- Respecte-t-il les règles : moins de 90 mots, une seule question, ni emoji ni chiffre invérifiable ?
- Est-il conforme au droit : loi influence, CNIL, loi Evin, allégations santé ?

### Ce qui est bon

- **Structure.** Le premier email reste court (72 à 81 mots selon le domaine). Il part d'une observation réelle, l'`{accroche}`, puis donne un problème métier propre au domaine, une offre et une seule question d'intérêt. Cette question (« Je vous envoie 3 profils ? ») est le meilleur choix d'après les benchmarks.
- **Relances.** Elles apportent un exemple concret au lieu de « je me permets de relancer », et la dernière ferme la porte proprement.
- **Domaines réglementés.** Santé, compléments, alcool et finance ont des modèles prudents : la question ne demande pas de rendez-vous, il n'y a pas de promesse de résultat et la relecture avant publication est explicite.
- **Accroche.** L'ordre de priorité est bon : « cité par des créateurs », puis publicité Meta, puis signaux, puis e-commerce. La phrase est factuelle et n'invente rien.
- **Pied d'email.** Il donne l'origine des données et un moyen simple de s'opposer, et il tient la liste repoussoir à jour. C'est exactement ce que demande la CNIL en B2B.
- **`pitch()`.** Le texte est neutre en genre (le test le vérifie), garde « sans promesse de résultat » et réutilise les marques déjà citées par le profil. C'est le meilleur argument pour les deux côtés.
- **Domaines.** Les 70 domaines sont cohérents entre Python et JS. Les domaines interdits (médecine esthétique, nicotine) ou encadrés (jeux, crypto, alcool) sont bien isolés par les négatifs et les avertissements.

### Ce que j'ai corrigé

Dans `templates.js` :
- « créateurs {domaine} » devient « créateurs et créatrices {domaine} » dans les dix angles marque et l'email créateur.
- Beauté : « vérifiés, sans faux abonnés » devient « dont l'audience est vérifiée ». Ce n'est plus une promesse absolue qu'on ne peut pas prouver.
- Santé : l'exemple ne présente plus un professionnel de santé comme prescripteur. Une publicité grand public ne peut pas s'appuyer sur la recommandation d'un professionnel de santé. L'exemple ajoute aussi la mention « Collaboration commerciale ».
- Alcool : ajout de l'audience adulte et du message sanitaire obligatoire, et l'exemple exclut toute mise en scène festive (loi Evin).
- Générique : « créateurs choisis avec vous » devient « profils choisis avec vous ».
- DM, relance : ajout de « Si ce n'est pas pour toi, réponds STOP et je n'insiste pas ». Un DM n'a pas de pied automatique : sans cette phrase, il n'y avait aucun moyen de s'opposer.
- Ajout des règles correspondantes dans le commentaire d'en-tête.

Dans `pitch()` :
- « J'ai une marque {domaine} » laissait croire que la marque était déjà cliente. La phrase devient « Je pense à une marque {domaine} ».
- La phrase sur la publicité Meta dit maintenant ce que cela apporte au profil : la marque sait ce qu'un contenu peut lui apporter.
- « Le format qui marche bien » était une affirmation invérifiable : il devient « Le format que je te proposerais ».
- La question finale est plus directe : « Ça te dit que je présente ton profil à la marque ? »

Dans `domains.py`, négatifs trop larges resserrés :
- mode : « arrivage » excluait les boutiques multimarques locales, qui sont de bons prospects. Remplacé par « contrefaçon » (mode et mode homme).
- montres : « rachat » devient « rachat de montres|rachat cash|achat cash ».
- électroménager : « pièces détachées » devient « vente de pièces détachées » et ses variantes.
- voyage : « visa » devient « demande de visa en ligne|visa express|obtention de visa ».

Dans `domains.py`, négatifs ajoutés pour les animaux :
- chiots ou chatons à vendre ou disponibles ;
- portée disponible ;
- élevage et éleveur ;
- animaux exotiques et NAC exotiques (la promotion d'animaux non domestiques est interdite).

Dans `domains.py`, signaux ajoutés :
- beauté : routine ;
- food : dégustation, coffret ;
- maison : showroom, petites séries, pièces uniques, matières naturelles ;
- sport : running, trail, « testé par des athlètes », réparable, garantie à vie.

Vérifications :
- tests de `test_messages.py` : verts ;
- `check_domains_v2.py` : OK ;
- `vite build` : OK.

Il reste trois échecs dans `test_reliability.py::test_mailbox_errors_stop_the_pass_without_penalty`. Ils viennent du traitement des erreurs de boîte mail dans `process_sequences` et `mailer.py`, que quelqu'un modifiait pendant ma revue. Ces fichiers sont hors de mon périmètre et le texte des messages n'y est pour rien.

### La phrase « Vos coordonnées proviennent de votre site ou de vos pages publiques »

**Mon avis : il faut la changer.** Elle est exacte pour un contact@ ou une adresse affichée sur le site. Elle est inexacte quand l'adresse a été reconstituée (prenom.nom@domaine) : l'adresse elle-même ne figure nulle part.

**Ce que dit le droit.** La CNIL admet l'intérêt légitime pour une adresse déduite, si le message concerne le métier de la personne. Mais l'information sur l'origine des données doit être loyale (RGPD, art. 14). Annoncer une source fausse est précisément ce qu'un destinataire agacé signalera, et c'est ce qui affaiblit la défense en cas de plainte.

**Ce que je recommande, par ordre de préférence :**
1. **Pied adapté à la source.** Stocker la source de l'adresse pour chaque prospect (`email_source` : site, réseaux, déduite, annuaire) et choisir le pied en fonction. Pour une adresse déduite : « Votre adresse a été déduite du format des adresses de {marque} ; votre nom et votre fonction proviennent de pages publiques. » C'est le plus honnête, et c'est aussi plus crédible.
2. **À défaut, une formule unique vraie dans tous les cas** : « Votre adresse professionnelle a été trouvée ou déduite à partir de sources publiques (site, réseaux sociaux, registre des entreprises). »

**Ce que le changement implique :**
- La phrase est dupliquée dans `ORIGIN` (`sequences.py`) et dans `templates.js`, et un test l'affirme mot pour mot. Il faut donc changer les trois ensemble.
- Il faut vérifier que la nouvelle formule ne déclenche pas les expressions de `replies.py` qui détectent les réponses positives ou négatives.

Je ne l'ai pas modifiée moi-même, pour ces raisons et parce que le choix entre les deux options revient au produit.

### Ce qui reste à décider

1. **Pied d'email pour les adresses reconstituées.** Voir la section précédente.
2. **STOP dans le premier DM.** Je l'avais ajouté, puis je l'ai retiré : il fait dépasser 60 mots au DM loisirs, et un test fixe le texte du DM food mot pour mot. Il faut choisir : soit on garde le STOP seulement dans la relance (état actuel), soit on raccourcit le premier DM et on met à jour le test.
   - Les DM relèvent probablement de l'article L34-5 du CPCE. Les mettre dans les deux messages est le plus sûr.
3. **Accroche « diffuse N publicités ».** Le nombre est ce que notre recherche a trouvé, pas forcément le total. « J'ai repéré N publicités… » serait plus juste, et la marque ne pourrait pas nous contredire sur le chiffre.
4. **Avertissements manquants.** Il manque un `avertissement` pour plusieurs domaines :
   - bébé, jouets et famille : enfants, laits infantiles dont la publicité est interdite ;
   - animaux : animaux non domestiques ;
   - jeux vidéo : public mineur ;
   - formation : CPF, démarchage interdit ;
   - écologie : allégations environnementales, loi Climat.

   Il faut les ajouter en miroir dans `dashboard/src/lib/domains.js`, qui n'était pas dans mon périmètre.
5. **Négatifs globaux trop larges dans `worker/keywords.py`** (hors périmètre) :
   - « community manager|smm » côté créateurs : beaucoup de micro-influenceurs et micro-influenceuses sont aussi CM indépendants ;
   - « actu|actualité|citations » : ces mots excluent des profils légitimes ;
   - « injection » : il exclut des profils sur le diabète et l'injection plastique ;
   - « casino » : il touche l'enseigne Géant Casino.

   Pour chacun, il faut une expression plus précise.
6. **Écart dans le texte.** Le dernier email marque part à J+10, alors que ce document recommande J+14. C'est acceptable, mais à mesurer.
7. **Libellés avec « & ».** Ils donnent « créateurs et créatrices vins & spiritueux ». C'est lisible, mais un libellé court par domaine serait plus naturel.
8. **Tâches multicanales.** Il n'y a pas encore d'étapes de tâche dans les séquences : visite du profil Instagram, appel. Elles sont prévues dans ce document (§3).
