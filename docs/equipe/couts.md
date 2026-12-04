# Fitted : quels outils de prospection payer, recréer ou ignorer

*Responsable coûts et rapport qualité-prix. Rapport du 4 décembre 2026.*

**Périmètre.** Équipe de 1 à 3 personnes. Objectif : 1 000 à 3 000 prospects par mois (marques et micro-influenceurs de 5 000 à 100 000 abonnés) et environ 40 emails par jour et par boîte.

**Méthode.**
- J'ai lu le CRM `/home/user/fitted-` sans rien modifier.
- J'ai relevé les prix sur les pages officielles des éditeurs le 4 décembre 2026. Quand la page officielle était illisible ou absente, j'ai pris des agrégateurs datés de 2026, et je le signale à chaque fois.
- Les prix sont hors taxes, sauf mention contraire.
- Conversion utilisée : **1 $ ≈ 0,86 €**. C'est une hypothèse, à recaler sur le taux du jour.

---

## 0. Ce que fait déjà le CRM (vérifié dans le code)

| Brique | Fichier | Coût | Remarque importante |
|---|---|---|---|
| Recherche de créateurs Instagram par hashtags, puis fiche et 12 à 18 derniers posts | `worker/sources/creators.py`, `worker/sources/hiker.py` | HikerAPI, payé à l'appel | Les comptes déjà vus sont mis en cache : 14 jours en base, 30 jours dans `instagram_checked` (`known_handles`, l. 103). L'appel « pays » n'est fait que s'il n'y a aucun signal français (l. 143-151). |
| Marques Instagram (comptes pro) | `worker/sources/brands.py` → `from_instagram` | HikerAPI | Les comptes déjà connus ou écartés ne sont pas repayés. |
| Google Maps | `brands.py` → `from_google_maps` | Outscraper | Pas de pagination (`skip`) : une recherche récurrente rachète les mêmes résultats chaque nuit (voir §4). |
| Meta Ad Library | `brands.py` → `from_meta_ads` | Gratuit (jeton Meta) | — |
| Registre des sociétés (data.gouv) | `brands.py` → `from_registre` | Gratuit, sans clé | Fournit déjà le dirigeant, l'effectif et le chiffre d'affaires, soit l'essentiel de Pappers et Societeinfo. |
| Analyse des sites (email, téléphone, réseaux, e-commerce, CMS) | `worker/enrichment/website.py` | Gratuit | Requêtes HTTP simples, 5 en parallèle. |
| Email trouvé dans le lien en bio | `worker/enrichment/profiles.py` → `enrich_creator_links` | Gratuit | Chaque créateur n'est essayé qu'une fois. |
| Score sur 5 et qualification | `worker/enrichment/scoring.py` | Gratuit | Qualifié si score ≥ 3. |
| Séquences email (Gmail API ou SMTP), plafond 40 par jour | `worker/outreach/sequences.py`, `mailer.py`, `config.py` | Gratuit, hors boîte Workspace | **Une seule boîte d'envoi** (`load_config`), pas de rotation, pas de pixel de suivi (bon pour la délivrabilité). |
| Lecture des réponses, rebonds et STOP | `worker/outreach/replies.py` | Gratuit | Classement par expressions régulières, sans LLM. |
| DM Instagram (instagrapi), 20 par jour | `worker/outreach/instagram_dm.py` | Gratuit mais risqué | API privée d'Instagram, en étant connecté. |
| Rapprochement marque ↔ créateur et pitch | `api/routers/matching.py` | Gratuit | Score déterministe sur 100. |
| Statistiques | `api/routers/stats.py` | Gratuit | Taux de rebond et de réponse. |

**Écarts entre la demande et le code :**
1. **Aucun appel à un LLM ni à OpenRouter dans le code** du dépôt (`grep openrouter|llm` ne renvoie rien dans `worker/` ni `api/`). Le classement des réponses et les accroches sont déterministes (`replies.py`, `sequences.py::accroche`). La partie LLM ci-dessous est donc une prospective.
2. Le champ `email_decideur` n'est **jamais rempli automatiquement**. On ne peut que l'éditer à la main (`api/crm.py`). Les noms des dirigeants arrivent bien du registre (`prenom_decideur`, `nom_decideur`), mais personne ne cherche leur email nominatif. **C'est le seul vrai trou fonctionnel face à Dropcontact, Hunter ou Kaspr.**
3. `email_1` d'Outscraper est lu (`brands.py` l. 157), mais la requête ne demande pas l'enrichissement payant. Le champ reste donc vide, et c'est très bien : `website.py` fait le même travail gratuitement. **Il ne faut pas activer l'option « emails & contacts » d'Outscraper.**

---

## 1. Tableaux par catégorie

### 1.a Bases de données B2B et outils de recherche d'emails

| Outil | Prix d'entrée réel par mois | Apport | Qualité en France pour nos cibles (petites marques, TPE e-commerce) | Verdict | Pourquoi |
|---|---|---|---|---|---|
| **Apollo** | Gratuit (limité). Basic 49 $/siège en annuel, 65 $ en mensuel. Pro 79 $ / 99 $. 2 500 crédits/mois sur Basic ([eesel.ai, 2026](https://www.eesel.ai/blog/apollo-pricing) ; [snov.io, 2026](https://snov.io/blog/apollo-io-pricing/) ; page officielle sans chiffres : [apollo.io/pricing](https://www.apollo.io/pricing)) | Base mondiale plus séquences | Moyenne à faible sur les TPE françaises de mode, beauté ou food. Bonne sur les PME tech. | **IGNORER** (le plan gratuit peut dépanner ponctuellement) | Nos marques sont trouvées par le registre, Maps, Meta Ads et Instagram. Apollo double nos séquences. |
| **Lemlist + base** | Email 55 $/mois en annuel, 69 $ en mensuel. Multicanal 87 $ / 109 $. Lead data : +16 à 20 $/mois pour 2 000 crédits, soit environ 400 emails ([lemlist.com/pricing](https://www.lemlist.com/pricing), relevé le 04/12/2026) | Séquences, lemwarm inclus, base de 650 M de contacts | Moyenne | **IGNORER** | Revient à payer 55 à 69 $ pour des séquences qu'on a déjà, et la base est petite (400 emails). |
| **Kaspr** | Gratuit (15 emails/mois). Starter 45 €/utilisateur en annuel, 59 € en mensuel, emails B2B illimités. Business 79 € / 99 € ([kaspr.io/pricing](https://www.kaspr.io/pricing), 04/12/2026) | Email et téléphone à partir d'un profil LinkedIn | Bonne en France pour les profils LinkedIn | **IGNORER** pour l'instant. Éventuellement PAYER un mois si on vise des marques de plus de 20 salariés. | Nos fondateurs de petites marques sont joignables via le site. Kaspr a pris une **amende CNIL de 240 000 €** en déc. 2024 pour la collecte de coordonnées LinkedIn ([cnil.fr](https://www.cnil.fr/fr/aspiration-de-donnees-sanction-de-240-000-euros-lencontre-de-la-societe-kaspr)) : risque de réputation pour nos données. |
| **Lusha** | Gratuit (40 crédits). Starter 37 $ en annuel, 50 $ en mensuel, pour 400 crédits (email = 1, téléphone = 5) ([lusha.com/pricing](https://www.lusha.com/pricing/), 04/12/2026) | Emails et téléphones | Faible sur les TPE françaises | **IGNORER** | Environ 0,12 $ par email, sur une couverture peu adaptée. |
| **Dropcontact** | Starter à partir de 79 €/mois pour 500 emails trouvés (non facturé si rien n'est trouvé) ([dropcontact.com/pricing](https://www.dropcontact.com/pricing)) | Email nominatif à partir de prénom + nom + domaine, sans base stockée, approche RGPD | **Très bonne** (outil français) | **RECRÉER** (version simple, §2.1). PAYER seulement si l'email du décideur devient le goulot. | Environ 0,16 € par email. Le principe (motifs d'adresse + validation) se reproduit en grande partie, et on a déjà prénom, nom et domaine. |
| **Hunter** | Gratuit 50 crédits/mois. Starter 34 $ en annuel, 49 $ en mensuel, pour 2 000 crédits (vérification = 0,5 crédit) ([hunter.io/pricing](https://hunter.io/pricing), 04/12/2026) | Recherche et vérification d'emails | Correcte sur les domaines `.fr` | **PAYER** : plan gratuit d'abord, Starter au palier 150 € | C'est la **vérification** que Railway nous empêche de faire nous-mêmes (pas de SMTP sortant, voir §2.1). Coût : environ 0,017 à 0,025 $ par vérification. |
| **Pappers** (API) | Jetons à l'usage, 100 crédits offerts, grille non lisible publiquement (page 403 ; [pappers.fr/api](https://www.pappers.fr/api) ; [digitiz.fr](https://digitiz.fr/api-sirene-pappers-insee/)) | Fiches d'entreprise, dirigeants, comptes | Excellente | **RECRÉER (déjà fait)** | `from_registre` donne déjà dirigeant, effectif, chiffre d'affaires et date de création gratuitement, via recherche-entreprises.api.gouv.fr. |
| **Societeinfo** | 1 000 crédits pour 99 € (abonnement). Crédits à l'unité : 147 € les 1 000 ([societeinfo.com/tarifs](https://societeinfo.com/tarifs)) | Données SIRENE + web + contacts | Bonne | **IGNORER** | Registre + `website.py` couvrent environ 80 % du besoin, pour 0 €. |
| **La Growth Machine** | Basic 50 €/identité en annuel, 60 € en mensuel, 1 250 crédits (environ 250 emails) ([lagrowthmachine.com/pricing](https://lagrowthmachine.com/pricing/), 04/12/2026) | Séquences LinkedIn + email | Bonne (outil français) | **IGNORER** | LinkedIn n'est pas notre canal (les créateurs sont sur Instagram et TikTok). Ce serait payer deux fois les séquences. |
| **Phantombuster** | Start 56 $ en annuel, 69 $ en mensuel, 20 h d'exécution ([joinvalley.co, 2026](https://www.joinvalley.co/blog/phantombuster-pricing-2026) ; [support Phantombuster](https://support.phantombuster.com/hc/en-us/articles/4494623647250)) | Extraction LinkedIn et Instagram, automatisations | Ça dépend de la source | **IGNORER** | HikerAPI et Apify coûtent 10 à 50 fois moins par profil, sans risquer notre compte LinkedIn. |
| **Waalaxy** | Pro 19 €/utilisateur (300 invitations/mois). Business 69 € avec cold email ([waalaxy.com/fr/pricing](https://www.waalaxy.com/fr/pricing), 04/12/2026) | Automatisation LinkedIn | — | **IGNORER** (Pro 19 € seulement si le fondateur veut tester LinkedIn sur les marques) | Ce n'est pas notre canal, et il y a un risque de restriction du compte LinkedIn. |

### 1.b Outils d'influence et de découverte de créateurs

| Outil | Prix d'entrée réel par mois | Apport | Qualité en France | Verdict | Pourquoi |
|---|---|---|---|---|---|
| **Favikon** | Gratuit 15 crédits. Core 159 €/mois pour 500 crédits (1 crédit par résultat, 3 par email). Pro 239 € ([favikon.com/pricing-favikon](https://www.favikon.com/pricing-favikon), 04/12/2026) | Recherche multiplateforme, sosies (lookalikes), classements | Bonne (outil français, inclut les créateurs LinkedIn) | **IGNORER** (le plan gratuit sert aux vérifications ponctuelles) | Environ **0,95 € par email** (3 crédits à 0,32 €). Avec HikerAPI au tarif Standard, on paie environ 0,02 € par créateur qualifié (§4). |
| **Upfluence** | Prix non publié : environ 478 $/mois minimum, **contrat de 12 mois** ([G2](https://www.g2.com/products/upfluence/pricing) ; [archive.com](https://archive.com/blog/upfluence-pricing)) | Suite complète (CRM d'influence, e-commerce, paiements) | Bonne | **IGNORER** | Plus de 5 700 $ par an d'engagement pour ce qu'on fait déjà. |
| **Modash** | Essentials 199 $/mois en annuel, 299 $ en mensuel. 300 profils ouverts, **150 emails par mois** ([modash.io/pricing](https://www.modash.io/pricing), 04/12/2026) | Base de plus de 250 M de profils, filtres d'audience | Bonne | **IGNORER**, et RECRÉER les filtres clés (§2.3) | **2 $ par email** débloqué. Nos filtres taille / engagement / pays / partenariats existent déjà dans `creators.py`. |
| **HypeAuditor** | À partir de 299 $/mois (souvent cité 399 $/utilisateur) ([hypeauditor.com/pricing](https://www.hypeauditor.com/pricing) ; [Capterra](https://www.capterra.com/p/178954/HypeAuditor/pricing/)) | Audit de qualité d'audience (faux abonnés) | Bonne | **IGNORER**, et RECRÉER une heuristique de faux abonnés (§2.3) | La seule vraie valeur ajoutée est l'audit d'audience. Une approximation suffit pour du micro-influence. |
| **Kolsquare** | Discovery à partir de **750 €/mois** (annuel) ([kolsquare.com/fr/produits/tarifs](https://www.kolsquare.com/fr/produits/tarifs)) | Plateforme complète | Très bonne | **IGNORER** | 9 000 € par an et plus. |
| **Influence4You** | Modules à partir d'environ 970 à 1 990 €/mois, ou environ 150 à 190 € HT par vidéo ([logiciels.pro](https://www.logiciels.pro/influence4you/) ; [influencer-hero.com](https://www.influencer-hero.com/fr/blogs/influence4you-pricing)) | Agence plus plateforme | Bonne | **IGNORER** | C'est un concurrent ou un partenaire potentiel, pas un outil. |
| **HikerAPI** | Paiement à l'usage. **Start : 0,02 $/requête** tant que le solde déposé reste sous 100 $. **Standard : 0,001 $/requête** à partir d'un dépôt de 100 $ (palier débloqué définitivement). Business : 0,00069 $ (300 $). Ultra : 0,0006 $ (599 $). 100 requêtes offertes ([hikerapi.com/pricing.md](https://hikerapi.com/pricing.md), 04/12/2026) | API Instagram sans compte de notre côté | Données Instagram brutes, parfaites | **PAYER**, au palier **Standard** | Notre source principale. **Dépenser sous 100 $ coûte 20 fois plus cher** (voir §4). |
| **Apify** (acteurs Instagram et TikTok, compte déjà connecté) | Gratuit : 5 $ de crédit/mois. Starter 19 $/mois (19 $ inclus). Instagram Profile Scraper : 2,60 $ les 1 000 (plan gratuit), 2,30 $ (Starter). Hashtag Scraper : 2,60 $ / 2,30 $. TikTok Scraper : à partir de 1,70 $ les 1 000 ([apify.com/pricing](https://apify.com/pricing) ; [instagram-profile-scraper](https://apify.com/apify/instagram-profile-scraper) ; [instagram-hashtag-scraper](https://apify.com/apify/instagram-hashtag-scraper) ; [tiktok-scraper](https://apify.com/clockworks/tiktok-scraper), 04/12/2026) | Profils avec leurs derniers posts, hashtags, TikTok | Bonne | **PAYER** (plan gratuit en palier 0 €, Starter seulement pour TikTok) | Les 5 $ gratuits par mois donnent environ **1 900 profils gratuits par mois**. C'est la seule voie raisonnable vers TikTok. |
| **Outscraper** | Google Maps : **500 lieux gratuits par mois**, puis 3 $ les 1 000 (jusqu'à 100 000), puis 1 $ les 1 000. Extracteur emails & contacts : 3 $ les 1 000 domaines ([outscraper.com/pricing](https://outscraper.com/pricing/), 04/12/2026) | Commerces locaux avec site, note et avis | Très bonne (Google) | **PAYER** (rester proche du gratuit) | 0,003 $ par lieu. Ne jamais payer l'extracteur d'emails : `website.py` le remplace. |

### 1.c Envoi et délivrabilité

| Outil | Prix d'entrée réel par mois | Apport | Verdict | Pourquoi |
|---|---|---|---|---|
| **Lemlist** | 55 $ en annuel, 69 $ en mensuel (lemwarm inclus) ; lemwarm seul environ 29 $/boîte ([mailreach.co](https://www.mailreach.co/blog/lemwarm-pricing)) | Séquences + préchauffage (warm-up) | **IGNORER** | On a déjà les séquences. |
| **La Growth Machine** | 50 à 60 €/identité | Multicanal | **IGNORER** | Même raison. |
| **Instantly** | Growth 37,60 $ en annuel, 47 $ en mensuel : 5 000 emails/mois, **boîtes illimitées, préchauffage illimité** ([instantly.ai/pricing](https://instantly.ai/pricing), 04/12/2026) | Préchauffage en réseau, rotation des boîtes | **PAYER au palier 150 €**, seulement comme moteur de préchauffage multi-boîtes | Avec 3 boîtes, c'est moins cher que 3 × 25 à 29 $ chez MailReach ou lemwarm. L'envoi reste dans notre CRM. |
| **Smartlead** | Base 32 $ en annuel, 39 $ en mensuel : 6 000 emails/mois, boîtes illimitées, réseau de préchauffage ([smartlead.ai/pricing](https://www.smartlead.ai/pricing), 04/12/2026) | Équivalent d'Instantly | **Alternative à Instantly** (en choisir un seul) | Légèrement moins cher. Interface moins simple. |
| **Brevo** (exclu par le fondateur, pour comparaison) | Gratuit : 300 emails/jour. Starter environ 7 €/mois (6,33 € en annuel) pour 5 000 emails ([emailtooltester.com](https://www.emailtooltester.com/fr/logiciels-emailing/brevo/tarifs/) ; [brevo.com/fr/tarifs](https://www.brevo.com/fr/tarifs/)) | Emailing de masse | **IGNORER** | Imbattable sur le prix, mais conçu pour des contacts consentants (opt-in). Le cold email y expose à une suspension du compte. L'exclusion par le fondateur est justifiée. |
| **Google Workspace** | Business Starter **6,80 €/utilisateur/mois** avec engagement annuel, **8,10 €** sans engagement ([workspace.google.com/intl/fr/pricing](https://workspace.google.com/intl/fr/pricing) ; [Google, formules de paiement](https://knowledge.workspace.google.com/admin/billing/compare-flexible-and-annual-fixed-term-payment-plans?hl=fr)) | Une boîte = environ 40 emails froids/jour en sécurité (la limite technique est de 2 000/jour) | **PAYER** : 1 boîte par tranche de 40 emails par jour | La meilleure délivrabilité par euro. Le CRM parle déjà Gmail API. |
| **Domaines secondaires** | `.fr` environ 4,99 € HT la 1re année, 7,79 € HT ensuite. `.com` 7,99 € puis 13,49 € HT ([lafabriquedunet.fr, juillet 2026](https://www.lafabriquedunet.fr/logiciels/tendances/quel-est-le-prix-dun-nom-de-domaine) ; [ovhcloud.com](https://www.ovhcloud.com/fr/domains/tld/fr/)) | Protège fitted.fr | **PAYER** (1 domaine pour 2 ou 3 boîtes) | Environ 1 €/mois. Jamais de cold email depuis fitted.fr. |
| **Préchauffage seul** | MailReach 25 $/boîte (16 $ au-delà de 50). Warmup Inbox environ 19 $. lemwarm 29 $ ([emelia.io, oct. 2026](https://emelia.io/software/mailreach/pricing) ; [mailreach.co](https://www.mailreach.co/blog/lemwarm-pricing)) | — | **RECRÉER** une montée en charge progressive (§2.4) avec 1 ou 2 boîtes. **PAYER** Instantly ou Smartlead à partir de 3 boîtes. | Un vrai réseau de préchauffage ne se recrée pas : il faut des milliers de boîtes. Une rampe de volume, si. |

### 1.d LLM

| Option | Prix | Coût pour 1 000 prospects analysés* | Verdict |
|---|---|---|---|
| OpenRouter, modèles `:free` | 0 $. **20 requêtes/min. 50 requêtes/jour** si moins de 10 $ de crédits achetés au total, **1 000/jour** au-delà ([openrouter.ai/docs/api-reference/limits](https://openrouter.ai/docs/api-reference/limits)) | 0 $ (mais 50 par jour = 1 500 par mois au maximum) | Possible si on achète **10 $ de crédits une seule fois** (1 000 requêtes/jour). Fiabilité variable : modèles retirés, limites 429. Certains fournisseurs gratuits peuvent conserver les prompts : un souci RGPD pour des données personnelles. |
| Gemini 2.5 Flash-Lite | 0,10 $ en entrée / 0,40 $ en sortie par million de jetons. Batch -50 % ([aistudio.google.com/docs/pricing](https://aistudio.google.com/docs/pricing)) | 1,5 × 0,10 + 0,15 × 0,40 = **0,21 $** (0,105 $ en batch) | **PAYER** : le meilleur rapport qualité-prix pour le FR |
| GPT-5 nano | 0,05 / 0,40 $ par million ([developers.openai.com](https://developers.openai.com/api/docs/models/gpt-5-nano)) | 0,075 + 0,06 = **0,135 $** (plus d'éventuels jetons de raisonnement) | PAYER (alternative) |
| GPT-5 mini | 0,25 / 2,00 $ par million ([developers.openai.com](https://developers.openai.com/api/docs/models/gpt-5-mini)) | 0,375 + 0,30 = **0,68 $** | Pour la rédaction d'accroches seulement |
| Claude Haiku 5.5 | 0,10 / 0,50 $ par million (prompts de moins de 100 000 jetons), batch -50 % (grille Anthropic, cache du 03/11/2026) | 0,15 + 0,075 = **0,23 $** | PAYER (alternative, bon en français) |
| Claude Haiku 4.5 | 1 / 5 $ par million | 1,5 + 0,75 = **2,25 $** | Trop cher pour ce besoin |
| Gemini 3 Flash (preview) | 0,50 / 3,00 $ par million | 0,75 + 0,45 = **1,20 $** | Inutile ici |

\* Hypothèse par prospect : bio + 12 légendes de posts + description du site, soit environ **1 500 jetons en entrée et 150 en sortie** (JSON : niche, ton, accroche, détection de faux comptes).

**Quand payer ?** Dès qu'on dépasse 50 analyses par jour. Pour 3 000 prospects par mois, un petit modèle payant coûte **0,40 à 0,70 $ par mois**, et le classement des réponses environ 0,05 $. Maintenir une rotation de modèles gratuits coûte plus cher en temps qu'1 $ par mois. La seule raison de rester sur du gratuit serait le principe ; dans ce cas, achetez les 10 $ de crédits OpenRouter (dépense unique) pour passer à 1 000 requêtes par jour.

### 1.e CRM : ce que coûterait l'équivalent de notre outil

| Outil | Prix | Équivalent pour 2 utilisateurs avec séquences | Verdict |
|---|---|---|---|
| **HubSpot** Sales Hub | Starter environ 20 € (sans séquences). **Pro 90 €/siège en annuel, 100 € en mensuel, plus 1 470 € de mise en service** ([hubspot.com/pricing/sales?currencyCode=EUR](https://www.hubspot.com/pricing/sales?currencyCode=EUR) ; [eesel.ai](https://www.eesel.ai/fr/blog/tarifs-hubspot)) | 2 × 90 × 12 + 1 470 = **3 630 € la 1re année** | IGNORER |
| **Pipedrive** | Growth 39 $/siège en annuel, + Campaigns dès 13,33 $, + LeadBooster dès 32,50 $ ([pipedrive.com/fr/pricing](https://www.pipedrive.com/fr/pricing)) | Environ 2 × 39 + 13 + 32 ≈ **123 $/mois** | IGNORER |
| **folk** | Standard 24 $/utilisateur en annuel (pas de séquences). **Premium 48 $** (séquences, 1 000 enrichissements) ([folk.app/pricing](https://www.folk.app/pricing)) | 2 × 48 = **96 $/mois** | IGNORER (le meilleur des trois si l'on devait abandonner notre CRM) |
| **Notion** | Plus 10 $ en annuel, 12 $ en mensuel. Business 20 à 24 $ ([notion.com/pricing](https://www.notion.com/pricing)) | 20 à 24 $/mois, **mais sans envoi ni enrichissement** | IGNORER |
| **Notre CRM** | Railway Hobby 5 $ (5 $ d'usage inclus) ou Pro 20 $ (20 $ inclus) ([docs.railway.com/pricing/plans](https://docs.railway.com/pricing/plans)) | Abonnement déjà payé | **RECRÉER (fait)**. Aucun outil du marché ne fait la découverte de créateurs FR + le rapprochement marque/créateur sous 100 $/mois. |

---

## 2. Comment recréer chaque outil marqué « RECRÉER »

### 2.1 Email du décideur (en remplacement de Dropcontact / Kaspr)
- **Existant :** `from_registre` remplit `prenom_decideur` et `nom_decideur`. `website.py::pick_email` trouve les emails publiés sur le site (le plus souvent `contact@`). `email_decideur` reste vide.
- **À faire (1,5 à 2 jours) :**
  1. Déduire le motif d'adresse de la société : si le site expose `jean@marque.fr` ou `j.dupont@`, en tirer le motif (`prenom@`, `prenom.nom@`, `p.nom@`, `prenomnom@`).
  2. Sans motif connu, prendre `prenom@domaine` : c'est le motif le plus fréquent dans les TPE françaises. C'est une hypothèse à mesurer avec le taux de rebond.
  3. Vérifier gratuitement l'enregistrement MX par DNS (`dnspython`), refuser les domaines jetables, ne pas toucher aux adresses génériques.
  4. Vérifier avec Hunter : 50 crédits gratuits par mois, soit 100 vérifications à 0,5 crédit. Ne vérifier que les marques qualifiées (score ≥ 3).
  5. Exploiter les rebonds déjà détectés (`replies.py` : un rebond passe le message en `bounced`) pour invalider le motif et retomber sur `email_contact`.
- **Limite à accepter :** pas de vérification SMTP maison. Railway bloque le SMTP sortant hors offre Pro (commentaire de `mailer.py`), et le port 25 est de toute façon bloqué chez presque tous les hébergeurs. Il faut aussi accepter les domaines « catch-all » et un taux de rebond de 3 à 8 % sur les adresses devinées (estimation) : **ne jamais envoyer d'adresse devinée depuis une boîte qui n'a pas plus de 3 semaines.**

### 2.2 Données d'entreprise (en remplacement de Pappers / Societeinfo) : **déjà fait**
- `brands.py::from_registre` : codes NAF, forme juridique, département, dirigeant, effectif, chiffre d'affaires et année.
- Ajout possible en 0,5 jour : un appel `recherche-entreprises` par nom ou domaine pour rattacher un SIREN aux marques trouvées via Instagram ou Maps (aujourd'hui seules les marques issues du registre en ont un). Limite : les comptes annuels détaillés et les documents (PDF) restent chez Pappers. On n'en a pas besoin.

### 2.3 Découverte de créateurs (en remplacement de Modash / HypeAuditor / Favikon)
- **Existant :** recherche par hashtag, filtre de taille, signal français, engagement sur 12 posts, partenariats et marques citées, rythme de publication, part de Reels, email dans la bio ou le lien en bio (`creators.py`, `profiles.py`).
- **À ajouter :**
  - *Sosies (lookalikes)* (1 jour) : partir des créateurs qui ont répondu positivement, et explorer leurs `marques_partenaires`, puis les comptes tagués par ces marques (onglet « identifié », via HikerAPI ou Apify). On trouve des créateurs qui travaillent déjà avec des marques du domaine, sans repasser par des hashtags génériques.
  - *Heuristique de faux abonnés* (0,5 jour) : signaler un profil si l'engagement est sous 0,5 % avec plus de 20 000 abonnés, si le rapport abonnements/abonnés dépasse 1, si les likes varient très peu d'un post à l'autre, ou si les vues des Reels sont inférieures à 5 % des abonnés. Toutes ces données sont déjà en base (`avg_likes`, `avg_views`, `following`).
  - *TikTok* (1 jour) : une source Apify `clockworks/tiktok-scraper` (1,70 à 2,30 $ les 1 000) qui remplit le `tiktok_handle` déjà prévu dans le schéma.
- **Limite à accepter :** pas de données démographiques sur l'audience (âge, pays des abonnés). Seul HypeAuditor ou Modash les fournissent, à partir de 199 à 299 $ par mois. Pour du micro-influence en France, le signal « créateur français + légendes en français » suffit.

### 2.4 Préchauffage et rotation des boîtes (en remplacement de lemwarm / Instantly, jusqu'à 2 boîtes)
- **Existant :** `daily_limit` par boîte (40 par défaut, `config.py`), envois du lundi au vendredi de 9 h à 17 h espacés de 20 à 45 s (`scheduler.py`, `sequences.py`), mention STOP, détection des rebonds, pas de pixel.
- **À faire (1,5 jour) :**
  1. **Plusieurs boîtes** : `load_config` ne gère qu'une boîte. Il faut une table de boîtes, une rotation à l'inscription d'un prospect, et le même expéditeur conservé pour les relances. Sans cela, impossible de dépasser 40 emails par jour.
  2. **Rampe automatique** : 10 emails par jour la 1re semaine, puis +5 par semaine jusqu'à 40, calculé à partir de la date de création de la boîte.
  3. **Coupe-circuit** : pause de la boîte si le taux de rebond dépasse 3 % sur 7 jours (le calcul existe dans `api/routers/stats.py`).
  4. Pendant 2 à 3 semaines, préchauffer à la main avec de vrais échanges entre nos boîtes et des contacts amis.
- **Limite à accepter :** pas de réseau de préchauffage. Au-delà de 2 boîtes, prendre Instantly ou Smartlead (§1.c).

### 2.5 CRM : **déjà fait**
Il manque seulement une liste d'exclusion permanente (voir §5, RGPD) et une purge à 3 ans.

---

## 3. Budget recommandé en trois paliers

**Hypothèses communes (à recaler avec les chiffres réels de la table `searches`) :**
- **Créateur qualifié** (score ≥ 3) : environ **20 requêtes HikerAPI**. Détail : environ 5,5 profils consultés par créateur retenu (30 % dans la tranche d'abonnés × 60 % de Français), plus environ 1,8 appel « posts » et 0,5 appel « pays » par créateur retenu, soit environ 8 à 9 requêtes. Ensuite, environ 45 % des créateurs retenus sont qualifiés, d'où environ 20 requêtes.
- **Marque Maps exploitable** : environ 1,7 lieu payé par marque gardée, car on filtre les lieux sans site ou notés moins de 3,5.
- **Capacité email** : 40 emails par jour et par boîte × 22 jours = **880 emails par mois et par boîte**. Avec une séquence de 3 étapes (en moyenne environ 2,2 envois par prospect, puisque les réponses arrêtent la séquence), **1 boîte = environ 400 nouveaux prospects contactés par mois**. C'est le vrai goulot : **pour 1 000 à 3 000 prospects par mois, il faut 3 à 7 boîtes**, ou une partie du contact par DM.

### Palier 0 €/mois (hors Railway et la boîte Workspace actuelle)
| Poste | Outil | Volume par mois |
|---|---|---|
| Marques | Registre data.gouv + Meta Ad Library + analyse des sites | 1 000 à 2 000 marques trouvées, dont environ 40 à 50 % avec un email (estimation) |
| Marques locales | Outscraper, 500 lieux gratuits | Environ 290 marques exploitables |
| Créateurs | **Apify gratuit (5 $)** : environ 600 posts par hashtag (1,56 $) + 1 300 profils (3,38 $) | Environ 230 créateurs retenus, environ 100 qualifiés |
| Créateurs (complément) | HikerAPI : 100 requêtes gratuites, une seule fois | — |
| Email | 1 boîte existante | 880 emails, environ 400 prospects contactés |
| LLM | OpenRouter gratuit (50 requêtes/jour) | 1 100 analyses |
- **Calcul :** 0 € pour environ 400 prospects contactés et environ 700 qualifiés en stock, soit **0 € par prospect qualifié**. Coût réel : le temps passé et le plafond d'envoi.
- **À développer d'abord :** la source Apify (1 jour), car aujourd'hui seul HikerAPI alimente les créateurs.

### Palier environ 50 €/mois
| Poste | Outil | Coût | Volume |
|---|---|---|---|
| Créateurs | **HikerAPI Standard** : dépôt unique de 100 $, qui dure environ 4 mois, consommation d'environ 25 $/mois | ≈ 21,50 € | 25 000 requêtes ≈ **1 250 créateurs qualifiés** |
| Créateurs | Apify gratuit (en complément ou pour TikTok) | 0 € | Environ 1 900 profils |
| Marques | Outscraper : 3 000 lieux (500 gratuits + 2 500 × 0,003 $) | ≈ 6,50 € | Environ 1 750 marques |
| Marques | Registre + Meta Ads + sites | 0 € | Plus de 1 000 |
| Email | +2 boîtes Workspace sans engagement (2 × 8,10 €) + 1 domaine `.fr` | ≈ 17 € | 3 boîtes = 2 640 emails ≈ **1 200 prospects contactés** |
| Vérification | Hunter gratuit | 0 € | 100 vérifications |
| LLM | Gemini 2.5 Flash-Lite ou Haiku 5.5 | ≈ 1 € | 3 000 analyses + classement des réponses |
| **Total** | | **≈ 46 €/mois** | |
- **Calcul :** environ 1 250 créateurs + environ 1 500 marques qualifiés ≈ 2 750 qualifiés, donc 46 / 2 750 ≈ **0,017 € par prospect qualifié**. En coût par prospect **contacté** : 46 / 1 200 ≈ **0,04 €**. Avec 5 % de réponses (hypothèse), environ 60 réponses par mois, soit environ **0,77 € par réponse**.

### Palier environ 150 €/mois
| Poste | Outil | Coût |
|---|---|---|
| Créateurs | HikerAPI Standard, environ 50 $/mois (≈ 2 500 qualifiés) | ≈ 43 € |
| Marques | Outscraper, environ 4 000 lieux | ≈ 9 € |
| Email | 4 boîtes Workspace (1 existante + 3) sur 2 domaines secondaires | 3 × 8,10 + 2 ≈ 26 € |
| Préchauffage et rotation | **Instantly Growth** utilisé seulement pour le préchauffage (47 $ en mensuel), ou Smartlead Base (39 $) | ≈ 34 à 40 € |
| Email du décideur | **Hunter Starter** (34 $ en annuel, 49 $ en mensuel) : 2 000 crédits = 4 000 vérifications | ≈ 29 à 42 € |
| LLM | Petit modèle payant, accroches comprises | ≈ 3 € |
| TikTok (optionnel) | Apify : le plan gratuit suffit au départ, Starter 19 $ si besoin | 0 à 16 € |
| **Total** | | **≈ 145 à 160 €/mois** |
- **Capacité :** 4 boîtes × 880 = 3 520 emails ≈ **1 600 prospects contactés par mois**, plus 20 DM par jour si le risque est accepté (≈ 440 par mois).
- **Calcul :** environ 2 500 créateurs + environ 2 000 marques qualifiés ≈ 4 500, donc 150 / 4 500 ≈ **0,033 € par prospect qualifié**. 150 / 1 600 ≈ **0,094 € par prospect contacté**. À 5 % de réponses, 80 réponses, soit environ **1,90 € par réponse**.
- **Pour atteindre 3 000 contactés par mois :** +3 boîtes (≈ +25 €). L'outil de préchauffage reste au même prix, car les boîtes sont illimitées.

> Repère : un seul siège Modash (199 $) ou Favikon Core (159 €) coûte plus que tout le palier 150 €, pour 150 à 500 emails débloqués.

---

## 4. Coût unitaire de nos sources actuelles et économies possibles

| Source | Unité | Coût unitaire | Pour 1 000 |
|---|---|---|---|
| HikerAPI **Start** (solde sous 100 $) | requête | 0,02 $ | **20 $** |
| HikerAPI **Standard** | requête | 0,001 $ | **1 $** |
| HikerAPI Business / Ultra | requête | 0,00069 / 0,0006 $ | 0,69 / 0,60 $ |
| → créateur qualifié (environ 20 requêtes) | créateur | Standard 0,02 $, Start **0,40 $** | 20 $ / 400 $ |
| Outscraper Google Maps | lieu | 0 $ (500 premiers), puis 0,003 $ | 3 $ |
| → marque Maps exploitable (environ 1,7 lieu) | marque | ≈ 0,005 $ | 5 $ |
| Apify Instagram Profile Scraper | profil | 0,0026 $ (gratuit), 0,0023 $ (Starter) | 2,30 à 2,60 $ |
| Apify Hashtag Scraper | post | 0,0026 / 0,0023 $ | 2,30 à 2,60 $ |
| Apify TikTok | résultat | à partir de 0,0017 $ | à partir de 1,70 $ |
| Meta Ad Library, registre, sites, liens en bio | — | 0 $ | 0 $ |
| LLM Flash-Lite / Haiku 5.5 | analyse | ≈ 0,0002 $ | ≈ 0,21 à 0,23 $ |

**Comparaison Apify / HikerAPI :** une fiche de créateur coûte 2 requêtes HikerAPI (`user` + `medias`), soit 0,002 $, contre 0,0026 $ pour un profil Apify qui inclut ses derniers posts. Les deux se valent. **Apify gagne sur le gratuit** (5 $ par mois renouvelés), **HikerAPI gagne sur le volume** (paliers Business et Ultra).

**Pour mesurer le coût réel**, lire `searches.details->'instagram'->>'appels_api'` et `found_count` (rempli par `search_creators` puis `_finish` dans `worker/searches.py`) :
```sql
SELECT domaine, SUM((details->'instagram'->>'appels_api')::int) AS appels, SUM(found_count) AS trouves,
       ROUND(SUM((details->'instagram'->>'appels_api')::int)::numeric / NULLIF(SUM(found_count),0), 1) AS appels_par_createur
FROM searches WHERE target = 'creator' AND status = 'done' GROUP BY domaine;
```

### Économies concrètes, par gain décroissant

1. **Passer HikerAPI au palier Standard (gain jusqu'à 95 %).** Avec un solde déposé sous 100 $, chaque requête coûte 0,02 $ au lieu de 0,001 $. Un dépôt unique de 100 $ débloque le palier définitivement, et cet argent est consommé, pas perdu. Le message d'erreur 402 dans `hiker.py` l. 47 pourrait aussi rappeler ce palier.
2. **Ne plus racheter les mêmes résultats en recherche récurrente.** `requeue_recurring` (`worker/searches.py` l. 121) relance **chaque nuit à 2 h 30** toutes les recherches récurrentes (`scheduler.py`). Côté Google Maps, `maps_places` repose exactement la même question avec la même limite et sans `skip`, donc **Outscraper refacture les mêmes lieux chaque nuit**. Par exemple, 50 lieux × 30 nuits = 1 500 lieux par mois, soit environ 3 $ après les 500 gratuits, pour presque 0 marque nouvelle. Côté HikerAPI, les 3 pages par hashtag de `collect_candidates` sont repayées chaque nuit. Remèdes :
   - faire tourner les recherches récurrentes une fois par semaine plutôt que chaque nuit ;
   - mémoriser `(requête, date)` et passer `skip = nombre déjà récupéré` à Outscraper ;
   - pour les hashtags, utiliser les publications récentes plutôt que les « top », et reprendre au `next_page_id` mémorisé.
3. **Filtrer avant d'enrichir, côté créateurs.** Dans `build_creator` (`creators.py` l. 131), l'appel `medias` (1 requête) part pour chaque profil dans la tranche d'abonnés, avant tout filtre bon marché. On peut écarter **avant** cet appel, avec ce que renvoie déjà `user` :
   - `media_count` < 12 ;
   - comptes sans aucun signal français dans la bio, la ville ou le lien externe, tout en gardant l'appel pays comme aujourd'hui ;
   - catégories hors cible (`category_name` = « Musicien », « Homme politique », etc.).
   Gain estimé : 15 à 25 % des appels `medias`.
4. **Réutiliser les candidats non consultés.** `search_creators` récupère `wanted × 8` candidats mais en consulte au plus `wanted × 8`, puis jette le reste. Il suffit de stocker les pseudos non consultés dans `instagram_checked` avec un verdict « candidat » pour éviter de repayer les pages de hashtags la fois suivante (0,5 jour).
5. **Garder le cache tel quel, et l'allonger pour les marques.** Les 14 jours (créateurs) et 30 jours (écartés) de `known_handles` sont bons. Pour les écartés « étranger » et « hors_taille », passer à 90 jours : la taille d'un compte bouge peu. `enrich_brand_instagram` (`profiles.py` l. 33) suit déjà la même règle des 30 jours.
6. **Ne jamais activer l'enrichissement emails d'Outscraper** (3 $ les 1 000 domaines). `website.py` le fait gratuitement, et `enrich_brands` passe déjà toutes les 30 minutes (`scheduler.py`).
7. **Utiliser d'abord les 500 lieux Outscraper et les 5 $ Apify gratuits chaque mois**, avant de payer quoi que ce soit (environ 6 $ d'économie par mois).
8. **Limiter les recherches récurrentes** à 1 ou 2 domaines clés par semaine, plutôt que toutes les recherches.

---

## 5. Risques, chiffrés quand c'est possible

| Risque | Où dans le code | Probabilité / impact | Mesures |
|---|---|---|---|
| **Blocage du compte Instagram** utilisé pour les DM (API privée via instagrapi, connexion depuis une IP de datacenter Railway) | `outreach/instagram_dm.py`, `MAX_DMS_PER_DAY = 20` | **Élevé** à moyen terme : c'est un accès automatisé en étant connecté, contraire aux conditions d'utilisation d'Instagram. La décision *Meta v. Bright Data* (2024) ne couvre que la collecte **déconnectée** ([TechCrunch](https://techcrunch.com/2024/01/24/court-rules-in-favor-of-a-web-scraper-bright-data-which-meta-had-used-and-then-sued)). Impact : perte du compte. Si c'est le compte @fitted, on perd l'audience et la crédibilité de la marque. | **Jamais le compte principal.** Compte secondaire ancien et actif, 5 à 10 DM par jour au départ plutôt que 20, et seulement vers des créateurs sans email. Autre option : DM manuels préparés par le CRM (texte déjà rédigé, en copier-coller). |
| Collecte Instagram via HikerAPI ou Apify | `sources/*.py` | Faible pour nos comptes : ce sont les comptes des prestataires. Risque de **service** : une API non officielle peut tomber ou changer de prix. | Garder deux fournisseurs : HikerAPI + Apify. |
| **LinkedIn** (si Waalaxy, LGM ou Phantombuster étaient ajoutés) | — | Restriction de compte possible ; collecte encadrée (amende Kaspr de 240 000 €) | Rester hors LinkedIn automatisé : verdict IGNORER. |
| **RGPD : base légale et information** | Toute la base | Amende CNIL possible, jusqu'à 4 % du chiffre d'affaires ou 20 M€ ; référence sectorielle : Kaspr, 240 000 € ([cnil.fr](https://www.cnil.fr/fr/aspiration-de-donnees-sanction-de-240-000-euros-lencontre-de-la-societe-kaspr)) | **B2B (marques)** : un régime d'opposition suffit si le message concerne l'activité professionnelle du destinataire ([CNIL](https://cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel)). La mention STOP existe (`sequences.py` l. 16). **Créateurs** : ce sont des personnes physiques. Zone grise : c'est défendable comme du B2B si l'on écrit à l'email pro affiché « pour les collaborations » et si le message porte sur leur activité de créateur, mais **le consentement préalable s'impose pour un email personnel**. Ajouter au 1er email l'**origine des données** (« trouvé sur votre profil Instagram public »), qu'exige l'article 14. |
| **RGPD : désinscription non durable** | `api/routers/prospects.py` l. 206-208 (suppression définitive), puis `upsert_creator` / `upsert_brand` | **Réel** : un prospect supprimé à sa demande peut être retrouvé par une recherche suivante et **recontacté**. C'est une violation directe du droit d'opposition. | Table `suppression` (empreinte SHA-256 de l'email et du pseudo) consultée avant l'inscription automatique (`auto_enroll`) et dans les upserts. 0,5 jour. **Priorité 1.** |
| RGPD : durée de conservation | Aucune purge dans le code | Moyen | Purge automatique des prospects sans interaction depuis 3 ans (recommandation de la CNIL pour les prospects). |
| RGPD : LLM gratuits | Futur | Certains fournisseurs gratuits d'OpenRouter peuvent conserver les prompts | Petit modèle payant sans entraînement sur nos données, ou désactiver ces fournisseurs dans les réglages de confidentialité d'OpenRouter. |
| **Délivrabilité / blocage Gmail** | `mailer.py`, `config.py` | Le seuil « gros expéditeur » de Google (environ 5 000 emails par jour vers Gmail) est loin. En revanche, **un taux de plaintes de 0,3 % fait perdre les protections**, rétablies seulement après 7 jours sous ce seuil ([Google, consignes expéditeurs](https://support.google.com/mail/answer/14229414)). Impact : boîte et domaine grillés, soit environ 10 € et 3 semaines de préchauffage perdus par boîte. | Domaines secondaires uniquement, SPF, DKIM et DMARC sur chacun, 40 emails par jour et par boîte au maximum, coupe-circuit sur les rebonds (§2.4), pas de pixel (déjà le cas). |
| SMTP sur Railway | `mailer.py` (commentaire) | Le SMTP sortant est bloqué hors offre Pro | Rester sur l'API Gmail (déjà gérée). |
| Dépendance au prix des prestataires | HikerAPI, Outscraper | Une hausse de prix est possible | Code découplé par source : bien. Garder Apify comme plan B. |

---

## Sources (relevées le 4 décembre 2026 sauf mention)
HikerAPI [pricing.md](https://hikerapi.com/pricing.md) · Outscraper [pricing](https://outscraper.com/pricing/) · Apify [pricing](https://apify.com/pricing), [profile scraper](https://apify.com/apify/instagram-profile-scraper), [hashtag scraper](https://apify.com/apify/instagram-hashtag-scraper), [instagram scraper](https://apify.com/apify/instagram-scraper), [TikTok](https://apify.com/clockworks/tiktok-scraper) · Modash [pricing](https://www.modash.io/pricing) · Favikon [pricing](https://www.favikon.com/pricing-favikon) · HypeAuditor [pricing](https://www.hypeauditor.com/pricing) · Kolsquare [tarifs](https://www.kolsquare.com/fr/produits/tarifs) · Upfluence [G2](https://www.g2.com/products/upfluence/pricing) · Influence4You [logiciels.pro](https://www.logiciels.pro/influence4you/), [influencer-hero](https://www.influencer-hero.com/fr/blogs/influence4you-pricing) · Apollo [eesel.ai](https://www.eesel.ai/blog/apollo-pricing) · Lemlist [pricing](https://www.lemlist.com/pricing) · Hunter [pricing](https://hunter.io/pricing) · Kaspr [pricing](https://www.kaspr.io/pricing) · Lusha [pricing](https://www.lusha.com/pricing/) · Dropcontact [pricing](https://www.dropcontact.com/pricing) · Societeinfo [tarifs](https://societeinfo.com/tarifs) · Pappers [api](https://www.pappers.fr/api) · LGM [pricing](https://lagrowthmachine.com/pricing/) · Phantombuster [joinvalley.co](https://www.joinvalley.co/blog/phantombuster-pricing-2026) · Waalaxy [pricing](https://www.waalaxy.com/fr/pricing) · Instantly [pricing](https://instantly.ai/pricing) · Smartlead [pricing](https://www.smartlead.ai/pricing) · Brevo [emailtooltester](https://www.emailtooltester.com/fr/logiciels-emailing/brevo/tarifs/) · Google Workspace [aide Google](https://knowledge.workspace.google.com/admin/billing/compare-flexible-and-annual-fixed-term-payment-plans?hl=fr) · Domaines [lafabriquedunet](https://www.lafabriquedunet.fr/logiciels/tendances/quel-est-le-prix-dun-nom-de-domaine) · Préchauffage [mailreach.co](https://www.mailreach.co/blog/lemwarm-pricing), [emelia.io](https://emelia.io/software/mailreach/pricing) · OpenRouter [limits](https://openrouter.ai/docs/api-reference/limits) · Gemini [pricing](https://aistudio.google.com/docs/pricing) · OpenAI [gpt-5-mini](https://developers.openai.com/api/docs/models/gpt-5-mini), [gpt-5-nano](https://developers.openai.com/api/docs/models/gpt-5-nano) · HubSpot [pricing EUR](https://www.hubspot.com/pricing/sales?currencyCode=EUR) · Pipedrive [pricing](https://www.pipedrive.com/fr/pricing) · folk [pricing](https://www.folk.app/pricing) · Notion [pricing](https://www.notion.com/pricing) · Railway [plans](https://docs.railway.com/pricing/plans) · CNIL [Kaspr](https://www.cnil.fr/fr/aspiration-de-donnees-sanction-de-240-000-euros-lencontre-de-la-societe-kaspr), [prospection email](https://cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel) · Google [consignes expéditeurs](https://support.google.com/mail/answer/14229414) · Meta v. Bright Data [TechCrunch](https://techcrunch.com/2024/01/24/court-rules-in-favor-of-a-web-scraper-bright-data-which-meta-had-used-and-then-sued).

**Limites du rapport :**
- Prix non publiés par l'éditeur (Upfluence, Influence4You, Pappers, HypeAuditor en partie) : ce sont des estimations de tiers.
- Les ratios « requêtes par créateur » et « taux de réponse » sont des hypothèses, à recaler avec la requête SQL du §4.
- La limite de 2 000 emails par jour de Google Workspace n'a pas été revérifiée en ligne. Elle ne nous concerne pas, puisqu'on reste à 40.
