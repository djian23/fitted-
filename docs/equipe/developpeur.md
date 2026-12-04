# Fitted CRM : audit technique de la chaîne de prospection et plan d'amélioration

*Rôle : développeur senior en prospection automatisée. Rapport du 4 décembre 2026.*
*Aucun fichier du dépôt n'a été modifié et git n'a pas été utilisé. Les numéros de ligne sont ceux du code lu le 4/12 vers 9 h. `worker/domains.py` a changé pendant la lecture (d'autres personnes le modifient), donc ses numéros de ligne peuvent avoir bougé.*

---

## 0. En bref

La chaîne marche de bout en bout et le code est propre (upserts qui n'écrasent pas le travail commercial, cache `instagram_checked`, plafond journalier, pas de pixel de suivi). La lecture fait pourtant ressortir **4 bugs qui peuvent bloquer ou fausser la prospection en production** :

1. **Une seule adresse refusée par Gmail bloque toute la file d'envoi** (`sequences.py:178-186` + `mailer.py:198-203`).
2. **Une réponse positive peut passer en « Perdu »** à cause du mot STOP de notre propre pied de mail, quand la citation n'est pas retirée (`sequences.py:16`, `replies.py:14,35-51`).
3. **Toutes les boutiques `*.myshopify.com`, `*.wixsite.com`, etc. fusionnent en une seule marque** (`textutils.py:38-52` + index unique `schema.sql:207`).
4. **Les marques venues du Registre n'ont jamais de site.** Elles ne sont donc jamais enrichies, jamais notées au-dessus de 0 et jamais contactées (`brands.py:274-285`, `website.py:146`).

Les principaux leviers gratuits :
- **les mentions légales**, obligatoires en France, qui relient domaine ↔ SIREN ↔ email ↔ responsable ;
- **un moteur de mots-clés avec mesure du rendement** (section 6) ;
- **la liste `marques_partenaires` des créateurs** : ce sont des marques qui paient déjà des influenceurs ;
- **un LLM gratuit utilisé avec parcimonie.** La limite est de 50 requêtes par jour sans crédit acheté, sur tout le compte : faire tourner les modèles ne contourne pas ce plafond.

---

## 1. Audit technique de la chaîne

### 1.1 Vue d'ensemble

```
dashboard → searches (pending) → scheduler._tick (10 s) → searches.run_pending
   ├─ créateurs : hashtags → HikerAPI (hashtag_medias → user → medias [→ country]) → upsert_creator
   └─ marques   : instagram | google_maps | meta_ads | registre → upsert_brand
→ enrichissement : website.analyse (accueil + 2 pages contact) · profiles (IG des marques, liens en bio)
→ scoring.score_all (5 min) : 0-5, qualified si ≥ 3
→ sequences.auto_enroll + process_sequences (lun-ven 9 h-17 h 45, toutes les 15 min, ≤ 6 emails par passage)
→ replies.poll_replies (10 min) : Gmail in:inbox 3 jours → rattachement → regex → statut
→ DM Instagram : instagrapi (≤ 2 par passage, 20 par jour)
```

### 1.2 Bugs probables (classés par gravité)

| # | Gravité | Fichier:ligne | Problème | Correctif |
|---|---|---|---|---|
| B1 | **Critique** | `outreach/sequences.py:178-186`, `outreach/mailer.py:198-203` | `GoogleMailer._call` transforme toute réponse 4xx en `MailError("Gmail : …")`. Dans `process_sequences`, seules les erreurs contenant « Pas d'adresse » ou « destinataire » sont imputées au prospect. Une erreur `400 Invalid To header` (adresse mal formée) part dans le `else`, qui écrit `last_error` puis fait `break`, **sans incrémenter `attempts` ni décaler `next_send_at`**. Au passage suivant, `pending()` (tri `ORDER BY next_send_at`) reprend la même ligne en premier : la file entière reste bloquée indéfiniment. | Trier les erreurs selon le code HTTP et `error.errors[0].reason` (section 7, n°1). |
| B2 | **Critique** | `outreach/sequences.py:16` (mention « répondez simplement STOP »), `outreach/replies.py:14` (`\bstop\b`), `replies.py:35-42`, `mailer.py:84-89` | `classify` cherche d'abord les motifs NÉGATIFS. Si la citation n'est pas retirée, notre propre pied « …répondez simplement STOP » déclenche `\bstop\b`, et le prospect passe en `lost` avec arrêt des relances (`replies.py:88-91`). C'est le cas d'un mail en HTML seul (blockquote sans `>`), d'une ligne d'en-tête de citation repliée sur deux lignes, ou d'une ligne « Le … a écrit » de plus de 80 caractères. Même risque avec « pas de budget énorme mais intéressé » : le négatif l'emporte. | Retirer notre pied de mail et la citation avant de classer. Passer en « à vérifier » plutôt qu'en `lost` quand des motifs positifs et négatifs coexistent. Recours au LLM en cas d'ambiguïté. |
| B3 | **Critique** | `textutils.py:38-52`, `api/schema.sql:207`, `database.py:85` | `web_domain` réduit l'hôte aux deux derniers labels. `maboutique.myshopify.com`, `x.wixsite.com`, `y.business.site`, `z.square.site`, `*.webflow.io`, `*.jimdofree.com`, `*.e-monsite.com`, `*.wordpress.com`, `*.blogspot.com`, `*.company.site` (Ecwid), `*.bigcartel.com`, `*.sumupstore.com` donnent tous le même « domaine ». `find_brand` fusionne alors des marques différentes, et l'index unique `uq_brands_domaine` interdit de les séparer. | Ajouter une liste de suffixes d'hébergement partagé où l'on garde l'hôte complet (ou utiliser la section privée de la Public Suffix List, via `tldextract` avec `include_psl_private_domains=True`). |
| B4 | **Haute** | `sources/brands.py:274-285`, `enrichment/website.py:146`, `enrichment/scoring.py:12-18` | La source `registre` n'enregistre ni `domaine`, ni email, ni Instagram. `enrich_brands` filtre `domaine IS NOT NULL`, et le score reste à 0 (aucun critère rempli). Ces fiches ne seront **jamais** qualifiées : la source gratuite la plus fiable ne produit rien d'exploitable. | Résoudre le domaine à partir du nom et du SIREN, puis vérifier le SIREN dans les mentions légales (sections 2 et 7). |
| B5 | Haute | `sources/creators.py:84-102,189-193`, `sources/brands.py:55-58,72-76`, `enrichment/profiles.py:45` | Le cache `instagram_checked` est **partagé entre la recherche de créateurs et celle de marques**, avec des verdicts qui n'ont pas le même sens. Une marque à 150 k abonnés vue dans un hashtag reçoit « hors_taille » et la recherche de marques la saute pendant 30 jours. Un créateur rejeté « pas_une_marque » par la recherche de marques est sauté par la recherche de créateurs. | Clé primaire `(handle, purpose)` ou colonne `purpose`, et filtrer selon le contexte. |
| B6 | Haute | `outreach/sequences.py:196-220`, `outreach/replies.py` (email seulement) | **Les réponses aux DM Instagram ne sont jamais lues.** Un créateur qui a répondu reçoit quand même les relances DM. En plus, une erreur de compte (challenge, login, ban) est imputée au prospect (`_fail(ps, …)` ligne 212) : trois erreurs de compte suffisent à marquer trois prospects `failed`. | Lire les fils (`direct_threads`) avant chaque relance. Une erreur de compte met le canal en pause sans toucher au prospect. Désactiver les DM automatiques par défaut (section 1.3). |
| B7 | Moyenne | `outreach/replies.py:82` vs `outreach/sequences.py:66-70` | `sent_today` ne compte que `status='sent'`. Un rebond fait passer le message à `bounced`, ce qui **libère une place dans le plafond du jour**, précisément au moment où il faudrait ralentir. | Compter `status IN ('sent','bounced')`. |
| B8 | Moyenne | `outreach/mailer.py:93-94`, `replies.py:81-86` | Tous les rebonds sont traités comme « adresse invalide ». Une erreur 4.x.x (boîte pleine, greylisting) n'est pas permanente. Une erreur 5.7.x (rejet pour spam ou politique) signale un **problème de délivrabilité** qui devrait suspendre les envois, pas seulement l'invalidation du prospect. L'adresse reste aussi sur la fiche et compte toujours dans le score (`scoring.py:14`). | Lire la partie `message/delivery-status` (champ `Status:`). Ajouter `email_status` et une table de suppression. |
| B9 | Moyenne | `textutils.py:5`, `enrichment/website.py:21,74-81` | L'extraction d'emails ne décode rien. `mailto:%20contact@x.fr` donne `20contact@x.fr`. Le JSON échappé de Shopify (`>contact@x.fr`) donne `u003econtact@x.fr`. L'obfuscation Cloudflare (`/cdn-cgi/l/email-protection#…`, `data-cfemail`), très courante, n'est pas décodée. Faute d'adresse sur le domaine, `pick_email` prend **n'importe quelle adresse de la page**, souvent celle de l'agence web en pied de page. | `urllib.parse.unquote`, nettoyage de `\\u00XX`, décodage cfemail. Une adresse hors domaine n'est acceptée que si c'est une messagerie grand public (gmail, orange, free, laposte…) trouvée dans un mailto. |
| B10 | Moyenne | `outreach/mailer.py:223`, `mailer.py:226-232`, `replies.py:11` | `in:inbox newer_than:3d` avec `maxResults=100` et sans pagination. Une réponse archivée ou classée par un filtre avant la lecture (10 min) est manquée, tout comme les messages au-delà des 100 premiers si la boîte reçoit des newsletters. Le message est marqué « vu » avant d'être traité : une erreur base de données le perd jusqu'au redémarrage. | Utiliser `history.list` (2 unités) depuis le dernier `historyId`, ou `threads.get` en `format=metadata` sur les `thread_ref` actifs. Marquer « vu » après traitement. |
| B11 | Moyenne | `outreach/sequences.py:75-96` | Il n'existe **aucune liste de suppression globale**. Un STOP ne vaut que pour la fiche concernée. Si la marque est supprimée puis retrouvée, elle sera recontactée. Il n'y a pas non plus de dédoublonnage par email entre fiches (un groupe à plusieurs enseignes, une même adresse contact@ d'agence) ni entre marques et créateurs. | Table `email_suppressions` (email et domaine), vérifiée par `auto_enroll` et `send_step_email`. C'est aussi une obligation CNIL (section 3.5). |
| B12 | Moyenne | `sources/creators.py:41-55`, `outreach/sequences.py:34-36` | `partnerships` ajoute toutes les @mentions des légendes sponsorisées : photographe, amie, lieu. L'accroche « J'ai vu ta collaboration avec @… » peut donc citer un photographe. | Prendre d'abord `sponsor_tags`, puis les mentions présentes dans `brands.instagram_handle`. Sinon, ne pas citer de marque. |
| B13 | Moyenne | `textutils.py:55-74`, `sources/creators.py:135-144` | `french_signal > 0` vaut `pays='FR'` **sans contrôle du pays**. Les comptes belges, suisses, québécois et maghrébins francophones passent comme français. | Mots-clés géographiques négatifs (section 6.3) avant de conclure FR. Appeler `country()` seulement en cas de doute. |
| B14 | Moyenne | `sources/brands.py:171-212` | Meta Ad Library : 100 publicités par terme sans pagination, pages gardées dans l'ordre d'arrivée (`[:limit]`) plutôt que triées. Aucun filtre contre les annonceurs géants (Temu, Shein, Sephora…), qui reçoivent pourtant le point « pub Meta ». | Paginer avec `paging.next`, ajouter `eu_total_reach`, filtrer par portée et par une liste noire de chaînes. |
| B15 | Moyenne | `enrichment/website.py:51-71,136` | Protection SSRF partielle : `_safe_host` ne contrôle que l'URL de départ, alors que `follow_redirects=True` accepte une redirection vers une IP ou un nom interne. | Hook d'événement `request` sur le client httpx qui revalide chaque saut. |
| B16 | Moyenne | `enrichment/website.py:155-158`, `enrichment/profiles.py:90,109` | `enriched_at` est posé **même si le site n'a pas répondu** (timeout, 403 Cloudflare, 429). Une panne passagère suffit à ne plus jamais réessayer. Rien n'est rafraîchi ensuite : les données vieillissent. | `enrich_status`, `enrich_attempts`, `next_enrich_at` (réessai à 1, 3 puis 7 jours, rafraîchissement tous les 90 jours). |
| B17 | Basse | `api/routers/settings.py:25` | Scopes `gmail.send` et `gmail.readonly`. `gmail.readonly` est un **scope restreint**. Si l'application OAuth est « External » en statut « Testing », **le jeton de rafraîchissement expire au bout de 7 jours** et l'envoi s'arrête en silence (`mailer.py:191-192`). La passer en « In production » avec ce scope impose une vérification Google. | Google Workspace avec une application OAuth de type **Internal**. Afficher l'âge du jeton dans le heartbeat. |
| B18 | Basse | `outreach/mailer.py:54-69` | Pas d'en-tête `Date`. Gmail l'ajoute, mais pas forcément un autre serveur SMTP (indicateur antispam MISSING_DATE). Pas non plus de `List-Unsubscribe`. | `msg["Date"] = formatdate(localtime=True)` et ajout des en-têtes (section 4). |
| B19 | Basse | `enrichment/website.py:144-148`, `searches.py:92`, `scheduler.py:26` | Le job planifié et l'enrichissement lancé après une recherche peuvent analyser les mêmes marques en parallèle, faute de « claim » (`FOR UPDATE SKIP LOCKED`). | Claim atomique, comme dans `searches.claim()`. |
| B20 | Basse | `searches.py:66` | `httpx.Client()` créé à chaque recherche et jamais fermé (fuite de sockets). | `with httpx.Client(...)`. |
| B21 | Basse | `sources/creators.py:31-36` | Quand l'auteur masque ses likes, `like_count` vaut 0 (ou une valeur non fiable), ce qui sous-estime l'engagement. | Écarter les médias où `like_and_view_counts_disabled` est vrai. |
| B22 | Basse | `scheduler.py:27` | Les envois partent en rafales de 6 toutes les 15 min, jours fériés compris. | Envois étalés aléatoirement (section 4.6) et calendrier des fériés. |

### 1.3 Risques structurels

**Blocages Instagram**
- `instagrapi` (`outreach/instagram_dm.py:20-29`) se connecte avec login et mot de passe depuis une IP de datacenter Railway, sans gestion des challenges. C'est le scénario typique de suspension de compte. L'automatisation non autorisée est contraire aux conditions de Meta.
- Le DM à un non-abonné arrive dans les « demandes de message », avec un taux de lecture faible.
- Recommandation : désactiver par défaut les séquences DM automatiques. Les DM se préparent dans le CRM et partent à la main depuis l'application, avec un bouton « copier puis ouvrir le profil ».
- HikerAPI est un service tiers. Le risque juridique et de fiabilité vient de lui, pas de notre compte, mais son coût est **proportionnel aux appels** : environ 2 à 3 appels par créateur vérifié (`user`, `medias`, parfois `country`).

**Quotas et coûts** (section 6.2 pour le détail par mot-clé)
- **HikerAPI** : facturé à la requête. Une recherche de 30 créateurs vise 240 candidats, soit jusqu'à environ 240 `user()` et autant de `medias()` sur ceux qui sont dans la bonne tranche. Les recherches récurrentes (`searches.py:121`) relancent chaque nuit **les mêmes premières pages de hashtags**, puis le cache les écarte : le coût est réel et le rendement s'effondre.
- **Outscraper** : 500 établissements gratuits par mois, puis 3 $ pour 1 000.
- **Gmail API** : 6 000 unités par minute et par utilisateur, `messages.send` coûtant 100 unités. Le quota n'est pas un problème : la limite qui compte est la réputation.

**Doublons**
- Une même marque peut exister trois fois : depuis Instagram (handle, sans domaine), depuis le Registre (SIREN, sans domaine) et depuis Meta (page_id, sans domaine). `find_brand` ne fait le lien que sur une clé identique.
- Il manque une résolution d'entité : SIREN ↔ domaine grâce aux mentions légales, domaine ↔ Instagram grâce au lien en bio et au lien sur le site.

**Données périmées**
- Les créateurs ne sont rafraîchis que s'ils réapparaissent dans un hashtag. Les marques ne le sont jamais.
- Le score des créateurs ne tient pas compte de la date du dernier post : un compte inactif depuis 6 mois peut être qualifié.

**Délivrabilité**
- Les emails partent depuis l'adresse principale (domaine fitted.fr ?), en multipart HTML, sans List-Unsubscribe, avec un taux de rebond non piloté.
- Section 4.

**Conformité**
- La prospection B2B est permise sans consentement préalable si elle porte sur l'activité professionnelle du destinataire, à condition d'identifier l'expéditeur, de permettre l'opposition et de la respecter durablement. Il faut donc une liste de suppression (B11).
- Écrire automatiquement à `contact@` de commerces trouvés via le Registre (boulangeries, cabinets médicaux…) est légal en B2B, mais à faible pertinence. Les domaines `sante` et `pharmacie` ont des avertissements dans `domains.py` : les respecter dans `auto_enroll`.

### 1.4 Ce qui est déjà bien fait (à conserver)
- `upsert_brand` et `upsert_creator` n'écrasent jamais le statut ni les notes.
- Cache de 30 jours des comptes déjà vérifiés, contre les appels payés en double.
- Pas de pixel d'ouverture ni de liens trackés : c'est bon pour la délivrabilité.
- Relances dans le même fil (`Re:` + `threadId` + `In-Reply-To`).
- `FOR UPDATE SKIP LOCKED` sur les recherches et les jobs.
- Plafond journalier calé sur le jour de Paris, et envois limités au lundi-vendredi en heures ouvrées.

---

## 2. Sources de données gratuites ou quasi gratuites

| Source | Ce qu'on obtient | Limites et conditions | Faisabilité / usage chez Fitted |
|---|---|---|---|
| **API Recherche d'entreprises** (déjà utilisée) | SIREN, nom, enseignes, NAF, siège, dirigeants (`type_dirigeant`, `qualite`, prénoms, nom), `finances` (CA, résultat), tranche d'effectif, `categorie_entreprise` (PME/ETI/GE), `nombre_etablissements_ouverts`, `complements` (ESS, société à mission, entrepreneur individuel…) | **7 appels par seconde**, sans clé, Licence Ouverte 2.0. 25 résultats par page au maximum, 10 000 résultats par requête. Des 429 sont signalés même sous la limite. Filtres utiles non exploités : `ca_min`/`ca_max`, `categorie_entreprise`, `tranche_effectif_salarie`, `code_postal`, `q` (texte). **Aucun site web ni email.** | Ajouter `categorie_entreprise=PME`, des bornes de CA (par ex. 200 k€ à 20 M€, la cible DTC/PME), `nombre_etablissements_ouverts` ≤ 10 pour exclure les chaînes, et utiliser `q` avec les mots-clés du domaine. Privilégier la `qualite` « Président » ou « Gérant » dans `_dirigeant`. **Complément indispensable : la résolution du domaine (section 7, n°7).** |
| **Annuaire des entreprises** (annuaire-entreprises.data.gouv.fr) | Interface sur les mêmes données, plus des liens vers les documents (statuts, comptes déposés) et les labels | Usage humain : inutile de le scraper puisque l'API existe | Lien « voir la fiche » dans le CRM, à partir du SIREN. |
| **BODACC** (DILA, Opendatasoft, `annonces-commerciales`) | Créations, ventes et cessions, modifications (changement de dirigeant, transfert), procédures collectives, avec SIREN, date et type | Gratuit, sans clé, licence ouverte. Pagination limitée à 10 000 par requête, donc découper par fenêtres de dates. Mise à jour chaque jour ouvré. | (a) **Signal d'exclusion** : ne pas prospecter une marque en redressement ou en liquidation. (b) **Signal d'opportunité** : création récente dans un NAF cible, nouveau dirigeant, levée suggérée par une augmentation de capital. Job hebdomadaire `bodacc_sync` → `brands.signaux`. |
| **Mentions légales du site** (obligatoires) | Raison sociale, adresse, téléphone, **email**, **RCS/SIREN**, TVA, **directeur de la publication**, hébergeur | Article 1-1 de la LCEN, modifié par la loi SREN du 21 mai 2024 (anciennement article 6 III). Toutes les entreprises éditrices d'un site. Le contenu est public. | **La meilleure source gratuite de France.** Elle relie domaine ↔ SIREN (dédoublonnage), donne le nom du responsable (souvent le fondateur dans une PME) et un email du domaine. Chemins à tester : `/mentions-legales`, `/pages/mentions-legales`, `/policies/legal-notice` (Shopify), `/legal`, `/cgv`, plus le lien de pied de page. Regex SIREN `\b\d{3}\s?\d{3}\s?\d{3}\b` près de « RCS », « SIREN » ou « SIRET », validée par la **clé de Luhn**. |
| **Shopify `/products.json`, `/meta.json`, `/collections.json`** | Catalogue (nombre de produits, prix, dates de création et de mise à jour des produits, `vendor`), nom et devise de la boutique | Endpoints publics non documentés officiellement : 250 produits par page, parfois désactivés, rate-limit (429 ou 430) plus sévère sur les IP de datacenter. Respecter `robots.txt` et rester à 1 requête toutes les quelques secondes par boutique. | Signaux à forte valeur : **taille du catalogue** (5 à 300 produits = PME DTC idéale), **produits récents** (marque active, nouvelle collection), fourchette de prix (panier). Un seul appel `products.json?limit=250` par marque Shopify détectée. |
| **Détection de la stack** (empreintes Wappalyzer) | CMS, e-commerce, outils marketing (Klaviyo, Meta Pixel, TikTok Pixel, Google Ads, **plateformes d'influence** : Skeepers, Hivency, Upfluence, Kolsquare, Influence4You…) | Wappalyzer est devenu propriétaire en 2023. Le fork GPL-3.0 **enthec/webappanalyzer** fournit les empreintes en JSON. | Remplacer `PLATFORMS` (`website.py:29-32`) par un sous-ensemble d'empreintes (50 technologies utiles). **Signal fort** : pixel Meta ou TikTok, donc budget acquisition. Signal concurrent : outil d'influence déjà en place, donc la marque est mûre (argument : « micro-influenceurs vérifiés, moins cher »). |
| **Données structurées JSON-LD** du site | `Organization` (name, email, telephone, address, `sameAs` vers Instagram, TikTok, LinkedIn) et `Product` | Gratuit, déjà présent dans le HTML récupéré | Lire `<script type="application/ld+json">` dans `analyse()`. Peu de code, gain fiable. |
| **sitemap.xml / robots.txt** | Liste des pages (équipe, à propos, presse, mentions), volume de produits ou d'articles, rythme de publication du blog | Gratuit, et la consultation de robots.txt est une bonne pratique | Trouver les pages « équipe » et « mentions » sans deviner les URL. |
| **Common Crawl** (URL Index en Parquet, CDXJ) | Liste massive d'hôtes `.fr`. On peut repérer les boutiques Shopify (hôtes servant `cdn.shopify.com` dans les WAT/WARC) | Gratuit, mais les données sont dans S3 us-east-1. Athena est payant à la requête. DuckDB en HTTP avec range requests est possible, à condition de fournir la liste des fichiers (`cc-index-table.paths.gz`). Volumineux. | Effort élevé. Utile **une fois** pour constituer une liste de domaines `.fr` e-commerce, ensuite qualifiés par le pipeline. Pas prioritaire. |
| **Meta Ad Library API** (déjà utilisée) | Pour les **publicités diffusées dans l'UE** (DSA) : **toutes les publicités commerciales**, pas seulement les politiques, avec `page_id`, `page_name`, textes, `ad_creative_link_captions`, dates, `eu_total_reach`, `target_ages`, `target_locations`, `beneficiary_payers` | Il faut une application Meta et une vérification d'identité. Hors UE, seules les publicités politiques ou d'enjeux sociaux sont renvoyées. Dépense et impressions **réservées aux publicités politiques**. Rate-limit Graph API (erreur 613). | Paginer, utiliser `eu_total_reach` (taille de l'annonceur : exclure au-delà de quelques millions), `ad_delivery_date_min` (annonceurs actifs en ce moment) et `beneficiary_payers` (le vrai payeur, parfois une agence). |
| **Instagram Graph API, Business Discovery** (officielle, gratuite) | Pour un compte **Business ou Creator** : `followers_count`, `media_count`, `biography`, `website`, médias récents (likes, commentaires) | Il faut un compte IG professionnel relié à une Page et une application Meta. Rate-limit « plateforme » (le changelog mentionne 1 000 requêtes par utilisateur et par heure pour Discovery, chiffre à vérifier dans le tableau de bord). Ne permet pas de chercher des comptes, seulement de consulter un username connu. | **Remplace une partie des appels HikerAPI payants** : `enrich_brand_instagram` et le rafraîchissement des créateurs déjà connus. Garder HikerAPI pour la découverte (hashtags). |
| **Recherche web par API** | Trouver le site d'une marque à partir de son nom | **Google Custom Search JSON API : fermée aux nouveaux clients, arrêt le 1er janvier 2027.** Brave Search API : la gratuité a disparu en 2026, remplacée par un crédit de 5 $ par mois (environ 1 000 requêtes). Carte bancaire requise. | Brave à 5 $ par mois, en dernier recours seulement, après les heuristiques gratuites (section 7, n°7). Ne pas scraper Google : c'est contraire à ses conditions et le blocage arrive vite. |
| **TikTok Creative Center / Commercial Content Library** | Top ads et tendances (Creative Center) ; bibliothèque DSA des publicités de l'EEE (library.tiktok.com) | **L'API Commercial Content est soumise à candidature, réservée aux chercheurs.** Creative Center n'a pas d'API publique et le scraper est contraire aux conditions. | Consultation manuelle seulement : le commercial vérifie si une marque fait de la publicité sur TikTok. Pas d'intégration. |
| **Pappers** (payant) | Données consolidées (dirigeants, comptes, bénéficiaires), recherche par dirigeant | **100 crédits offerts** avec un email pro, puis abonnement (environ 20 à 30 € par mois pour 500 crédits selon les sources) | Inutile tant que l'API Recherche d'entreprises suffit. Éventuellement pour les comptes annuels détaillés d'une marque chaude. |
| **France Travail, API Offres d'emploi v2** | Offres publiées par entreprise (SIRET), métier ROME, lieu, date | Gratuite après inscription sur francetravail.io (OAuth client credentials, licence à accepter). Le quota exact est dans la documentation du portail. | **Signal de recrutement marketing** : une PME qui recrute un « chargé de communication », « community manager », « chef de projet marketing digital » ou « responsable e-commerce » investit dans sa visibilité. Job hebdomadaire par code ROME (famille communication/marketing), rattachement par SIRET → `signaux += 'recrute_marketing'`. Gratuit et original. |
| **Google Maps via Outscraper** (déjà utilisé) | Fiches établissement, site, email (`email_1`), réseaux | 500 gratuits par mois, puis 3 $ pour 1 000 | Pertinent pour le local (restaurants, instituts). Faible pour le DTC en ligne. |
| **Partenaires des créateurs** (données déjà en base) | `creators.marques_partenaires` : handles de marques qui **ont déjà payé ou offert** des collaborations | Gratuit : la donnée existe déjà | **Source de marques au plus fort intention d'achat.** Job : pour chaque handle partenaire inconnu, créer une marque (`source='partenaire_createur'`), l'enrichir via Business Discovery, puis le site. Accroche : « on a vu votre collab avec @créatrice ». |

---

## 3. Trouver l'email du décideur sans Hunter ni Dropcontact

### 3.1 Où trouver le **nom** (par ordre de fiabilité)
1. **Registre** : `dirigeants` de type personne physique, avec `qualite` Président, Gérant ou Directeur général. Déjà récupéré (`brands.py:218-223`), mais sans tenir compte de la qualité.
2. **Mentions légales** : « Directeur/Responsable de la publication : … ». Dans une PME, c'est presque toujours le fondateur ou un associé.
3. Pages **À propos / Notre histoire / Équipe** : « fondée par … », « Marie, fondatrice ».
4. **Bio Instagram** de la marque (« Founded by @… », « par @… ») et données Business Discovery.
5. Communiqués et presse (page presse du site).
6. **LinkedIn : interdit d'automatiser.** L'User Agreement (§8.2) interdit le scraping. La CNIL a sanctionné **KASPR à 240 000 €** (décembre 2024) pour avoir aspiré des coordonnées LinkedIn. Un humain peut consulter un profil, mais on n'extrait rien automatiquement et on ne stocke pas de données issues de LinkedIn.

### 3.2 Où trouver le **format** des adresses du domaine
- Toutes les adresses du domaine vues sur le site : mentions légales, contact RGPD (« dpo@ », « marie.dupont@ »), CGV, pages presse, JSON-LD.
- Le domaine du mailto suffit à confirmer que le domaine reçoit des emails.
- Si **une** adresse nominative est connue (par ex. `j.martin@marque.fr`), on en déduit le motif `{p}.{nom}` avec une confiance forte.

### 3.3 Pourquoi **ne pas** faire de vérification SMTP RCPT depuis Railway
- **Bloqué** : Railway ferme le SMTP sortant (25, 465, 587) hors offre Pro. Même en Pro, le port 25 vers des MX tiers est réservé à l'envoi.
- **Peu fiable** : beaucoup de domaines de PME françaises sont en **catch-all** (OVH, Gandi, Ionos le proposent) et acceptent tout. Microsoft 365 et Google acceptent ou rejettent selon leur protection anti-énumération. Le greylisting renvoie des 4xx.
- **Risqué** : une IP de datacenter partagée sans PTR qui ouvre des sessions SMTP sans envoyer se retrouve vite en liste noire (Spamhaus et autres). Cela peut nuire aux autres services du projet, et certains fournisseurs considèrent ce sondage comme abusif.
- En revanche, un **contrôle MX par DNS-over-HTTPS** (`https://dns.google/resolve?name=marque.fr&type=MX` ou Cloudflare `1.1.1.1/dns-query`) fonctionne en HTTPS depuis Railway. Il est gratuit, sans risque, et indique aussi l'hébergeur de messagerie (Google, Microsoft, OVH…).

### 3.4 Algorithme proposé (prudent, conforme à la fiche CNIL du 16/10/2026 sur la reconstitution d'adresses)

```python
def decision_maker_email(brand) -> tuple[str|None, str, float]:   # (email, source, confiance)
    dom = brand.domaine
    if not dom or not mx_exists(dom):            # DoH, mis en cache 30 jours
        return None, "pas_de_mx", 0
    emails = site_emails(dom)                    # accueil, mentions, contact, CGV, JSON-LD (nettoyés, voir B9)
    person = pick_person(brand)                  # registre (qualité) > directeur de publication > page équipe
    # 1) adresse nominative trouvée telle quelle sur le site
    if person:
        for e in emails:
            if matches_person(e, person):        # contient prénom/nom normalisés (sans accents)
                return e, "site", 0.95
    # 2) motif déduit d'une autre adresse nominative du domaine
    pattern = infer_pattern(emails, known_people(brand))   # {first}.{last}, {f}{last}, {first}…
    if person and pattern:
        return render(pattern, person, dom), "motif_deduit", 0.75
    # 3) devinette pure : on ne l'envoie pas automatiquement
    if person:
        guess = f"{norm(person.first)}@{dom}" if brand.effectif_small else f"{norm(person.first)}.{norm(person.last)}@{dom}"
        return guess, "devine", 0.4
    return None, "aucun", 0
```

**Règles d'usage**
- **Confiance ≥ 0,75** : on peut écrire à l'adresse nominative.
- **0,4** (devinée) : on n'écrit **pas** automatiquement. On écrit à `contact@` avec « À l'attention de {Prénom} », ou le commercial valide à la main.
- Les adresses devinées ne dépassent jamais 20 % du volume du jour. **Si le taux de rebond sur 7 jours dépasse 2 %, on coupe les adresses devinées.**
- Un rebond 5.1.1 sur une adresse devinée désactive ce motif pour le domaine. On ne retente pas une autre variante tout de suite (pas de « mitraillage »).
- Stocker `email_decideur_source`, `email_decideur_confiance` et `email_decideur_found_at`.

### 3.5 Garanties CNIL à coder
- **Information** : le premier message dit d'où vient l'adresse (« trouvée sur votre site » ou « reconstituée à partir du nom du dirigeant publié au registre ») et propose l'opposition.
- **Conservation** : une adresse reconstituée sans échange effectif après 3 mois (séquence terminée sans réponse) est **supprimée**. Purge mensuelle.
- **Opposition** : un STOP ou un « retirez-moi » ajoute l'email **et** le couple (domaine, personne) à `email_suppressions`. Plus aucune reconstitution pour cette personne.
- Pas de données sensibles. Pas de LinkedIn.

---

## 4. Délivrabilité avec l'API Gmail et Google Workspace

### 4.1 Authentification (obligatoire)
- **SPF** : `v=spf1 include:_spf.google.com ~all` sur le domaine d'envoi.
- **DKIM** : générer la clé 2048 bits dans la console d'administration Workspace (Gmail → Authentifier les e-mails), publier `google._domainkey`, puis **activer la signature**. Google exige au moins 1024 bits et recommande 2048.
- **DMARC** : commencer par `v=DMARC1; p=none; rua=mailto:dmarc@domaine`, puis passer à `p=quarantine` après 4 semaines de rapports propres. Le DMARC n'est exigé que des expéditeurs de masse (plus de 5 000 messages par jour vers Gmail), mais il est attendu de tout le monde en 2026.
- Envoyer par l'API Gmail donne un From aligné sur SPF et DKIM, avec un PTR et un TLS gérés par Google.
- Depuis **novembre 2025**, Gmail renforce progressivement les rejets (temporaires ou permanents) des messages non conformes.

### 4.2 Domaine secondaire
- **Ne pas prospecter depuis fitted.fr**, qui porte les emails transactionnels et clients. Acheter un domaine proche (par ex. `fitted-pro.fr` ou `getfitted.fr`) avec 1 à 3 boîtes Workspace nominatives (« Prénom Nom »), une signature réelle, une redirection web vers fitted.fr, et SPF, DKIM et DMARC configurés.
- Une réputation abîmée reste alors confinée au domaine secondaire.
- Créer l'application OAuth dans **ce Workspace avec le type Internal**. Le jeton n'expire plus au bout de 7 jours et le scope restreint ne demande pas de vérification (corrige B17).

### 4.3 Limites officielles Google Workspace (période glissante de 24 h)

| Limite | Valeur |
|---|---|
| Messages par jour et par utilisateur | **2 000** (compte d'essai : **500**) |
| Destinataires externes uniques par jour | **2 000** (essai : 500) |
| Destinataires externes par jour | 3 000 |
| Destinataires par message via l'API Gmail | 500 |
| Quota API | 6 000 unités par minute et par utilisateur ; `messages.send` = 100, `messages.get` = 20 (60 en raw), `history.list` = 2 |

Gmail grand public : environ 500 par jour. **Ces chiffres sont des plafonds techniques, pas des objectifs.** En prospection à froid, viser **30 à 50 envois par jour et par boîte au maximum**, ce qui correspond au `DEFAULT_DAILY_EMAILS = 40` actuel.

### 4.4 Montée en charge (warm-up)
- **Semaines 1-2** : 10 à 15 par jour, en commençant par des contacts chauds (clients, partenaires) pour générer de vraies réponses.
- **Semaines 3-4** : 20 à 25 par jour.
- **Ensuite** : +5 par semaine jusqu'à 40, uniquement si le taux de rebond reste **inférieur à 2 %** et le taux de plaintes **inférieur à 0,1 %** (Google exige moins de 0,3 % et recommande moins de 0,1 %).
- Les réseaux de warm-up automatisés qui simulent ouvertures et réponses entre boîtes sont à éviter : engagement artificiel, risque de violer les règles des fournisseurs, et ils masquent les vrais signaux.
- Coder une **montée en charge automatique** : `daily_limit_effectif = min(daily_limit, 10 + 5 * semaines_depuis_premier_envoi)`, ramené à 50 % si le taux de rebond sur 7 jours dépasse 3 %.
- Inscrire le domaine sur **Google Postmaster Tools**. Il n'affiche des données qu'à partir d'un certain volume vers Gmail, mais coûte 5 minutes.

### 4.5 Contenu
- **Texte brut seul** pour le premier email et les relances (supprimer `add_alternative` dans `mailer.py:65-68`, ou le rendre optionnel). Un multipart HTML généré ressemble à du marketing. Le texte brut ressemble à un email écrit par une personne.
- 0 ou 1 lien (fitted.fr en clair), pas de raccourcisseur, pas d'image, pas de pièce jointe, pas de pixel (déjà le cas).
- Objet court, sans majuscules ni mots promotionnels.
- Personnalisation réelle (accroche à partir de faits, section 5), pas seulement `{prenom}`.
- Varier légèrement les modèles (2 ou 3 variantes par étape, testées en A/B) pour éviter les empreintes identiques.

### 4.6 Plages horaires
- Mardi à jeudi, 8 h 30-11 h 30 et 14 h-16 h 30 (heure de Paris). Lundi après-midi et vendredi matin acceptables. Pas de jours fériés.
- **Étaler** : au lieu de 6 envois toutes les 15 min, tirer pour chaque envoi une heure aléatoire dans la fenêtre (`next_send_at` aléatoire), une seule fois par passage. Cela donne un rythme humain et moins de rafales.
- Pour les créateurs, le soir et le week-end fonctionnent mieux, mais par email cela reste un échange professionnel. Garder les heures ouvrées.

### 4.7 Désinscription
- Garder la phrase « répondez STOP », en la sortant de la classification (B2).
- **Ajouter** des en-têtes `List-Unsubscribe: <mailto:unsubscribe@domaine?subject=stop>, <https://api…/u/{token}>` et `List-Unsubscribe-Post: List-Unsubscribe=One-Click` (RFC 8058). Le one-click n'est obligatoire qu'au-delà de 5 000 envois par jour, mais il coûte peu. Gmail affiche alors « Se désabonner » au lieu de « Signaler comme spam », ce qui protège le taux de plaintes. L'endpoint `POST /u/{token}` de l'API FastAPI ajoute l'adresse à `email_suppressions` sans confirmation.

### 4.8 Rebonds et réponses automatiques
- **DSN** : si `multipart/report; report-type=delivery-status`, lire `Final-Recipient` et `Status`.
  - `5.1.x` (utilisateur ou domaine inconnu) : `email_status='invalid'` et suppression.
  - `4.x.x` : réessayer dans 24 h, au maximum 2 fois.
  - `5.7.x` (politique ou spam), `5.7.26` (authentification) : **suspendre tous les envois et alerter** dans le heartbeat et le dashboard.
- **Réponses automatiques** : en plus des en-têtes actuels, extraire la date de retour (« de retour le 12/12 », « jusqu'au lundi 8 ») et décaler `next_send_at` au lendemain. Un regex suffit, le LLM sert de secours.
- Ignorer les « changement d'adresse » et « ne travaille plus ici » (motifs « a quitté », « no longer with ») : invalider l'adresse et, si une nouvelle est indiquée, créer une tâche.

---

## 5. Usage d'un LLM gratuit (OpenRouter `:free`)

### 5.1 Limites réelles (documentation officielle OpenRouter)

| Crédits achetés au total | Requêtes par minute | Requêtes par jour |
|---|---|---|
| Moins de 10 | **20** | **50** |
| 10 ou plus | **20** | **1 000** |

- Ces limites portent sur le **compte et la clé**, pour l'ensemble des modèles `:free`. **Faire tourner les modèles ne donne pas plus de requêtes par jour.** La rotation sert seulement à contourner un fournisseur en panne ou un 429 propre à un modèle.
- Un solde négatif provoque des **402**, y compris sur les modèles gratuits.
- Les 429 des modèles gratuits portent des en-têtes `X-RateLimit-*` : les lire pour savoir quand reprendre.
- OpenRouter gère nativement le **paramètre `models`** (liste ordonnée de modèles de secours, essayés en cas d'erreur, de rate-limit ou d'indisponibilité). Pas besoin de coder toute la rotation à la main : garder seulement un « disjoncteur » local par modèle et un **compteur de budget journalier**.
- **Confidentialité** : les modèles gratuits suivent la politique de leur fournisseur. Certains journalisent ou entraînent sur les prompts. Désactiver dans les réglages OpenRouter l'acheminement vers les fournisseurs qui entraînent (modèles gratuits), voire exiger le ZDR. `openrouter/free` choisit un modèle au hasard à chaque requête : à éviter pour des données de prospects.
- **Conseil** : acheter 10 crédits une fois (10 $). Le plafond passe de 50 à 1 000 requêtes par jour et cela suffit à tous les usages ci-dessous.

### 5.2 Là où le LLM apporte vraiment de la valeur

| Usage | Pourquoi | Garde-fous | Budget |
|---|---|---|---|
| **Classer les réponses** (positif, négatif, question, mauvais interlocuteur, absent avec date, désinscription) | Les regex se trompent sur les cas mixtes (B2). Faible volume, impact élevé. | Seulement quand la regex est **ambiguë** (motifs positifs et négatifs, ou neutre). Texte **nettoyé** (citation, signature, emails et téléphones masqués). Sortie JSON avec une liste fermée de valeurs. Un « négatif » du LLM ne passe **jamais** en `lost` automatiquement : il crée une tâche « à vérifier ». | Moins de 10 par jour |
| **Classer le domaine et la cible d'une marque** à partir de sa bio, de sa description meta et de ses catégories : `domaine` (liste fermée de `DOMAINS`), `type` (marque DTC, revendeur, agence, média, service local, chaîne) | Remplace des regex fragiles et repère les faux positifs (agences, médias, revendeurs) avant de payer des appels | **Par lots de 15 à 20 marques par requête** (JSON en entrée et en sortie), cache par hash du texte, valeur `inconnu` autorisée | 1 requête pour 20 marques |
| **Juger le fit créateur ↔ marque** (complète `matches.score`) | Le recoupement niche, ton, hashtags et marques passées est sémantique | Le LLM classe une liste courte déjà filtrée en SQL (niche, taille, pays, engagement). Il ne la constitue pas. Il justifie en une phrase en citant les champs. | Pour les matchs proposés seulement |
| **Rédiger l'accroche** (1 ou 2 phrases) | Une personnalisation réelle améliore le taux de réponse | Le prompt contient **uniquement des faits de la fiche** (liste numérotée) et la sortie doit citer le numéro du fait utilisé. Rejet si l'accroche mentionne un nom, un chiffre ou un @ absent des faits. Repli sur `accroche()` déterministe. Validation humaine des 20 premières. | 1 par prospect au moment de l'inscription |
| **Proposer des mots-clés** (section 6.5) | Créer des variantes de hashtags et de requêtes à partir des hashtags des créateurs qualifiés | Les propositions arrivent en statut `proposed`. Un humain les valide, ou elles s'activent avec un petit budget d'essai. | Hebdomadaire |

### 5.3 Là où il ne faut pas l'utiliser
- **Produire des données factuelles** (CA, nom du dirigeant, email, nombre d'abonnés, collaborations) : risque d'hallucination. Ces données viennent des sources, jamais du LLM.
- **Deviner un email** : c'est l'algorithme déterministe de la section 3.
- **Envoyer des données personnelles non nécessaires** à un fournisseur gratuit qui peut journaliser : emails, téléphones, noms de dirigeants personnes physiques, contenu intégral d'un fil. Masquer avant l'envoi (`[EMAIL]`, `[TEL]`, `[NOM]`).
- **Décisions irréversibles automatiques** : passage en `lost`, ajout à la suppression sur une simple interprétation, envoi sans relecture d'un texte entièrement généré.
- **Chemin critique sans repli** : avec 50 ou 1 000 requêtes par jour et des modèles gratuits instables, tout appel LLM doit avoir un repli déterministe (regex ou modèle).

### 5.4 Esquisse du client
```python
def llm_json(task, messages, schema, max_daily=900):
    if budget_today(task="*") >= max_daily: return None              # compteur en base
    key = sha256(task + json.dumps(messages)); hit = cache_get(key)  # table llm_cache
    if hit: return hit
    body = {"models": healthy_models(), "messages": messages,         # liste de modèles de secours côté OpenRouter
            "response_format": {"type": "json_schema", "json_schema": schema}, "temperature": 0}
    r = http.post(".../chat/completions", json=body, timeout=40)
    if r.status_code == 429: trip_breaker(r.json(), r.headers); return None
    if r.status_code == 402: alert("solde OpenRouter négatif"); return None
    out = validate(schema, r.json()["choices"][0]["message"]["content"])   # rejeter si invalide
    cache_put(key, out); budget_inc(task); return out
```

---

## 6. Mots-clés dans la chaîne technique

### 6.1 Comment les mots-clés de `worker/domains.py` sont réellement utilisés

**Construction (`domains.py:657-674`, `preset`)**
- Les mots-clés ajoutés à la main dans la recherche sont **insérés en tête** des listes `hashtags` (forme « slugifiée »), `ig`, `maps` et `ads`.
- Un mot-clé commençant par `#` ne va que dans `hashtags`.
- Pour un domaine libre (absent de `DOMAINS`), toutes les listes sont construites à partir des mots-clés.
- **Les mots-clés ne sont jamais utilisés pour le Registre** : seuls les codes NAF le sont.

| Liste | Utilisée dans | Comment | Coût |
|---|---|---|---|
| `hashtags` | `sources/creators.py:176-179` → `collect_candidates` `creators.py:105-121` → `Hiker.hashtag_medias` `hiker.py:54-56` | Hashtags pris **toujours dans le même ordre**, jusqu'à 3 pages chacun, arrêt dès `wanted*8` candidats. En pratique, le 1er ou le 2e hashtag fournit tout ; les suivants ne sont presque jamais interrogés. Le hashtag d'origine est enregistré dans `creators.source_tag` (`creators.py:195`), mais `COALESCE` garde le premier (`database.py:149`). | **Payant** : 1 appel par page de hashtag, puis pour **chaque candidat** `user()` (`creators.py:186`), `medias()` (`creators.py:134`, si dans la tranche) et parfois `country()` (`creators.py:138`). Environ 2 à 3 appels par candidat vérifié. |
| `ig` | `sources/brands.py:46-53` | `"{q} {ville}"` → `Hiker.search_accounts` (1re page seulement, pas de `page_token`). Arrêt dès `limit*4` comptes. Puis `user()` pour chaque handle inconnu (`brands.py:64`). | **Payant** : 1 appel par requête et 1 par compte vérifié |
| `maps` | `sources/brands.py:127-132` | **Seulement les 3 premières requêtes** (`[:3]`), `"{q}, {ville}, France"`. Les requêtes 4 et suivantes de `domains.py` ne servent jamais. | **Payant au résultat** (Outscraper : 500 gratuits par mois, puis 3 $ pour 1 000 établissements) |
| `ads` | `sources/brands.py:185-208` | **Seulement les 3 premiers termes**, 100 publicités par terme, sans pagination. `search_terms` cherche dans le texte des publicités. | Gratuit (jeton Meta), limité par le rate-limit Graph |
| `naf` | `sources/brands.py:245-253` | Codes joints dans `activite_principale`, filtres de forme juridique, actives, département. Jusqu'à 8 pages de 25. Les domaines `luxe`, `bio`, `bebe`, `mariage`, `ecologie`, `associations` et `artisans` ont `naf: []` et lèvent une `SourceError`. | Gratuit (7 appels par seconde) |

**Conséquences**
1. Pas de rotation : chaque recherche, et chaque relance nocturne des recherches récurrentes (`searches.py:121-122`), rejoue **les mêmes requêtes dans le même ordre**, donc les mêmes premières pages. Le cache évite de repayer les profils, mais pas les pages de hashtags ni `search_accounts`. Le rendement baisse à chaque passage.
2. Aucune mesure de rendement par mot-clé : on ne sait pas quel hashtag apporte des créateurs qualifiés, ni pour combien d'appels.
3. Pas de mots-clés négatifs : les revendeurs, agences, médias, comptes de fans et comptes étrangers sont filtrés **après** l'appel payant `user()`, par des règles générales (taille, `is_business`, `french_signal`).
4. Les marques n'ont aucune trace du mot-clé d'origine (seulement `source`).

### 6.2 Combien coûte une recherche, par mot-clé (ordre de grandeur)
- **Créateurs**, 30 voulus : jusqu'à 240 candidats. Environ 3 à 9 pages de hashtag, plus jusqu'à 240 `user()`, plus `medias()` pour ceux dans la tranche, plus quelques `country()`. **Environ 300 à 500 appels HikerAPI.** La valeur à suivre est « créateurs qualifiés par appel ».
- **Marques Instagram**, 10 voulues : 3 `search_accounts` et jusqu'à 40 `user()`.
- **Maps** : 3 requêtes × `per_query` établissements facturés, même s'ils sont ensuite rejetés (sans site, note inférieure à 3,5).

### 6.3 Mots-clés NÉGATIFS (exclure avant de payer)

À appliquer **au niveau le moins cher possible** :
- **Niveau 0** : sur les données **déjà renvoyées gratuitement** (username, nom complet, légende des médias du hashtag, nom de la page Meta, catégorie Maps).
- **Niveau 1** : après `user()`, sur la bio et le lien, pour ne pas appeler `medias()` ni `country()`.

| Catégorie | Exemples (regex sur username, nom, bio, catégorie) | Cible |
|---|---|---|
| Revendeurs, grossistes, dropshipping | `grossiste|wholesale|revendeur|distributeur|dropship|aliexpress|destockage|déstockage|lot de|import.?export` | marques |
| Agences, prestataires | `agence|agency|studio créatif|community manager|social media manager|freelance|consultant|\bsmm\b|marketing digital|ugc creator` (UGC négatif côté marques, éventuellement positif côté créateurs) | marques et créateurs |
| Médias, magazines, pages d'actu ou de bons plans | `magazine|\bmag\b|actu|news|média|media|webzine|blog officiel|bons? ?plans?|deals|promo(s)?\b|codes? promo du jour|repost|feature|featuring|tag (nous|us)` | les deux |
| Comptes de fans, communautés, mèmes | `\bfan(s|page| account)?\b|fanclub|fp\b|daily|archive|edits?\b|humou?r|memes?|citations|quotes` | créateurs |
| Chaînes et grands groupes | liste noire : `sephora|zara|h&m|decathlon|shein|temu|carrefour|leclerc|amazon|fnac|darty|ikea|kiabi|primark…` ; Registre : `nombre_etablissements_ouverts > 20` ou `categorie_entreprise` = GE/ETI | marques |
| Hors France | `belgique|bruxelles|liège|\bbe\b 🇧🇪|suisse|genève|lausanne|🇨🇭|québec|montréal|🇨🇦|maroc|casablanca|🇲🇦|tunisie|algérie|dakar|\+32|\+41|\+1\s|\+212|\+216|\.be\b|\.ch\b|\.ca\b` | les deux (complète `french_signal`, B13) |
| Structures sans intérêt (Registre) | nom : `holding|\bsci\b|patrimoine|invest|gestion|participations|financière` | marques |

Mise en œuvre (`textutils.py`) :
```python
NEG = compile_rules(fetchall("SELECT keyword, target, scope FROM keywords WHERE role='negative' AND active"))
def excluded(text: str, target: str, scope: str) -> str | None:   # retourne le motif qui a fait exclure
    t = normalize(text)                                              # minuscules, sans accents
    return next((r.keyword for r in NEG[target][scope] if r.rx.search(t)), None)

# creators.collect_candidates, avant tout appel payant :
if (why := excluded(f"{u['username']} {u.get('full_name','')} {caption(m)[:200]}", "creator", "pre")):
    remember(handle, None, f"exclu:{why}", purpose="creator"); continue
```

### 6.4 Mots-clés de SIGNAL (classer et scorer)

Chercher ces expressions dans la bio, la description meta, le site et les légendes. Résultat : `signaux text[]` et `signal_score`, puis points de score et faits pour l'accroche.

| Signal (marques) | Expressions | Poids |
|---|---|---|
| Ouverte aux influenceurs | `collab|collaboration|ambassad(eur|rice)|influenceu|partenariat|devenir partenaire|programme d'affiliation|code promo|#partenariat` | +2 |
| Fabrication française / DTC | `made in france|fabriqué en france|fabrication française|atelier|marque française|créée? en \d{4}` | +1 |
| E-commerce actif | `livraison offerte|e-shop|boutique en ligne|nouvelle collection|nouveautés|précommande|drop` ; Shopify `products.json` mis à jour il y a moins de 30 jours | +1 |
| Jeune marque ou lancement | `lancement|nouvelle marque|ulule|kisskiss|crowdfunding|depuis 202[3-6]` ; Registre `date_creation` de moins de 3 ans | +1 |
| Budget d'acquisition | pixel Meta ou TikTok détecté, `a_pub_meta`, offre « recrute marketing » (France Travail) | +2 |
| Déjà outillée en influence (concurrent) | Skeepers, Hivency, Upfluence, Kolsquare, Influence4You détectés sur le site | +1 (et argument commercial) |

| Signal (créateurs) | Expressions | Poids |
|---|---|---|
| Ouvert aux collaborations | `collab|contact pro|📩|✉️|business|partenariats?|dm pour collab|ugc` | +1 |
| Email professionnel en bio | `public_email` ou email dans la bio | déjà compté |
| Basé en France (preuve) | ville française, `🇫🇷`, `+33`, `.fr` | +1 (avec le pays) |
| Actif | `dernier_post_at` de moins de 21 jours | **condition de qualification** |

Esquisse dans `enrichment/scoring.py` :
```sql
-- score v2 marque (0-10) : on garde les 5 critères et on ajoute fit et signaux, plafonnés
score = base_5 + LEAST(3, signal_score) + (effectif/CA dans la cible)::int + (NOT exclu)::int*0 ...
qualification : score >= 5 AND exclusion IS NULL AND email_status <> 'invalid'
```

### 6.5 Rotation et rendement des mots-clés

**Principes**
1. **Ne jamais rejouer la même requête** (source, mot-clé, ville, page) avant son délai de repos : 14 jours pour un hashtag, 30 pour `search_accounts`, 60 pour Maps. On **reprend à la page suivante** en stockant `next_page_id` / `page_token` (aujourd'hui ignorés après la 3e page : `creators.py:110-118`).
2. **Rendement** = prospects **qualifiés** nouveaux ÷ appels payants (ou ÷ coût en centimes). On mesure aussi `contactés → réponses positives` pour juger la qualité, pas seulement le volume.
3. **Sélection** : bandit UCB1 sur le rendement. Les mots-clés jamais essayés reçoivent un bonus d'exploration, ce qui les fait tourner naturellement.
   ```python
   def pick_keywords(domaine, source, n):
       ks = fetchall("SELECT * FROM keyword_stats WHERE domaine=%s AND source=%s AND active "
                     "AND (cooldown_until IS NULL OR cooldown_until < NOW())", [domaine, source])
       N = sum(k["runs"] for k in ks) + 1
       ucb = lambda k: (k["qualified"] / max(1, k["api_calls"])) + 0.05 * sqrt(log(N) / (k["runs"] + 1))
       return sorted(ks, key=ucb, reverse=True)[:n]
   ```
4. **Épuisement** : si deux passages de suite apportent moins de 5 % de candidats inconnus, on met le mot-clé en repos pour 30 jours (`cooldown_until`) et on remet son curseur à zéro.
5. **Nouveaux mots-clés (effet boule de neige)** : `creators.hashtags` (top 8 des hashtags de chaque créateur, `creators.py:73-75`) des créateurs **qualifiés ou ayant répondu positivement**. On compte les co-occurrences, on retire les hashtags génériques (`#love`, `#instagood`), et on propose les 10 meilleurs en statut `proposed`. Même chose pour les catégories Instagram et Maps des marques signées.
6. **Utiliser toutes les requêtes** : supprimer les `[:3]` fixes (`brands.py:127,185`) au profit de `pick_keywords(…, n=3)`. Les requêtes 4 et suivantes de `domains.py` entrent alors en rotation.
7. **Le Registre** : faire passer les mots-clés dans le paramètre `q` (texte), avec les codes NAF quand ils existent. Cela rend utilisables les domaines sans NAF (luxe, bio, bébé…) au lieu de lever une `SourceError` (`brands.py:245-246`).

### 6.6 Schéma de données à prévoir
```sql
CREATE TABLE IF NOT EXISTS keywords (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  domaine     TEXT NOT NULL,                       -- slug de DOMAINS, ou '*' pour tous
  target      TEXT NOT NULL,                       -- brand | creator
  source      TEXT NOT NULL,                       -- hashtag | ig | maps | ads | naf | registre_q | bio | site
  keyword     TEXT NOT NULL,
  role        TEXT NOT NULL DEFAULT 'query',       -- query | negative | signal
  scope       TEXT,                                -- pour negative/signal : pre | profile | site
  weight      SMALLINT NOT NULL DEFAULT 1,
  status      TEXT NOT NULL DEFAULT 'active',      -- active | proposed | paused | retired
  origin      TEXT NOT NULL DEFAULT 'preset',      -- preset | user | snowball | llm
  next_cursor TEXT,                                -- page_id / page_token / offset
  cooldown_until TIMESTAMPTZ,
  created_at  TIMESTAMPTZ DEFAULT NOW(),
  UNIQUE (domaine, target, source, keyword, role)
);

CREATE TABLE IF NOT EXISTS keyword_runs (          -- une ligne par (recherche, mot-clé)
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  keyword_id    UUID NOT NULL REFERENCES keywords(id) ON DELETE CASCADE,
  search_id     UUID REFERENCES searches(id) ON DELETE SET NULL,
  ville         TEXT,
  cursor_in     TEXT, cursor_out TEXT,
  api_calls     INTEGER NOT NULL DEFAULT 0,        -- appels payants imputés (pages + profils)
  cost_cents    NUMERIC(8,2) NOT NULL DEFAULT 0,
  items         INTEGER NOT NULL DEFAULT 0,        -- éléments bruts renvoyés
  candidates    INTEGER NOT NULL DEFAULT 0,        -- après négatifs niveau 0
  unknown       INTEGER NOT NULL DEFAULT 0,        -- jamais vus
  excluded      JSONB NOT NULL DEFAULT '{}',       -- {"exclu:agence": 4, "hors_taille": 12}
  new_prospects INTEGER NOT NULL DEFAULT 0,
  ran_at        TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_kwruns_kw ON keyword_runs(keyword_id, ran_at DESC);

ALTER TABLE brands   ADD COLUMN IF NOT EXISTS source_keyword_id UUID,
                     ADD COLUMN IF NOT EXISTS signaux TEXT[], ADD COLUMN IF NOT EXISTS signal_score SMALLINT,
                     ADD COLUMN IF NOT EXISTS exclusion TEXT;
ALTER TABLE creators ADD COLUMN IF NOT EXISTS source_keyword_id UUID,
                     ADD COLUMN IF NOT EXISTS signaux TEXT[], ADD COLUMN IF NOT EXISTS signal_score SMALLINT,
                     ADD COLUMN IF NOT EXISTS exclusion TEXT;
ALTER TABLE instagram_checked ADD COLUMN IF NOT EXISTS purpose TEXT NOT NULL DEFAULT 'any';  -- corrige B5 (puis PK (handle, purpose))

-- Rendement : vue recalculée (les qualifications et réponses arrivent après la recherche)
CREATE OR REPLACE VIEW keyword_stats AS
SELECT k.*,
       COALESCE(r.runs,0) runs, COALESCE(r.api_calls,0) api_calls, COALESCE(r.cost_cents,0) cost_cents,
       COALESCE(r.new_prospects,0) new_prospects, r.last_run_at,
       COALESCE(q.qualified,0) qualified, COALESCE(q.contacted,0) contacted, COALESCE(q.positive,0) positive,
       COALESCE(q.qualified,0)::numeric / NULLIF(r.api_calls,0) AS yield_per_call
FROM keywords k
LEFT JOIN (SELECT keyword_id, COUNT(*) runs, SUM(api_calls) api_calls, SUM(cost_cents) cost_cents,
                  SUM(new_prospects) new_prospects, MAX(ran_at) last_run_at
           FROM keyword_runs GROUP BY 1) r ON r.keyword_id = k.id
LEFT JOIN (SELECT source_keyword_id kid,
                  COUNT(*) FILTER (WHERE status <> 'discovered') qualified,
                  COUNT(*) FILTER (WHERE status IN ('contacted','replied','meeting','signed','registered')) contacted,
                  COUNT(*) FILTER (WHERE status IN ('replied','meeting','signed','registered')) positive
           FROM (SELECT source_keyword_id, status FROM brands UNION ALL
                 SELECT source_keyword_id, status FROM creators) p GROUP BY 1) q ON q.kid = k.id;
```

**Amorçage**
- Un script idempotent copie `DOMAINS` dans `keywords` (`origin='preset'`). `domains.py` reste la source des valeurs par défaut.
- Les mots-clés ajoutés dans le dashboard donnent `origin='user'`.
- Le Hiker et les sources doivent **compter les appels par mot-clé** : `hiker.requests` existe déjà (`hiker.py:24`), il suffit de faire la différence avant et après chaque mot-clé.

**Dashboard**
- Onglet « Mots-clés » par domaine : rendement, coût par qualifié, dernière exécution, statut, bouton « mettre en pause ».
- Liste des propositions de l'effet boule de neige, à valider.

---

## 7. Plan d'amélioration priorisé (top 12)

| # | Amélioration | Fichiers | Effort | Gain |
|---|---|---|---|---|
| 1 | Tri des erreurs Gmail (corrige B1) | `outreach/mailer.py`, `outreach/sequences.py` | 1 h | La file d'envoi ne se bloque plus jamais |
| 2 | Classification des réponses fiable (B2) + LLM en recours | `outreach/replies.py`, `outreach/mailer.py` | 3 h | Fin des faux « Perdu » sur des prospects chauds |
| 3 | Liste de suppression, DSN hard/soft/politique, plafond qui compte les rebonds (B7, B8, B11) | `api/schema.sql`, `replies.py`, `sequences.py`, `mailer.py`, nouvel endpoint `api/routers/unsubscribe.py` | 4 h | Conformité CNIL, protection de la réputation, arrêt automatique en cas de blocage |
| 4 | `web_domain` et hébergements partagés (B3) + script de détection des fusions | `textutils.py` (+ requête d'audit) | 2 h | Des marques Shopify et Wix distinctes et correctes |
| 5 | DM Instagram : désactivés par défaut, lecture des réponses, erreurs de compte non imputées (B6) | `outreach/sequences.py`, `outreach/instagram_dm.py` | 2 h | Pas de relance après réponse, moins de risque de ban |
| 6 | Cache des verdicts par usage (B5) | `api/schema.sql`, `sources/creators.py`, `sources/brands.py`, `enrichment/profiles.py` | 1 h | Ne plus perdre de créateurs ni de marques pendant 30 jours |
| 7 | **Mentions légales + résolution du domaine pour le Registre** (B4) : SIREN ↔ domaine, email, responsable | `enrichment/website.py`, nouveau `enrichment/legal.py`, `sources/brands.py` | 8 h | La source gratuite principale devient utilisable, dédoublonnage par SIREN, nom du décideur |
| 8 | Extraction d'emails robuste (B9) + JSON-LD + chemins Shopify | `textutils.py`, `enrichment/website.py` | 3 h | Plus d'emails justes, plus d'emails d'agence web |
| 9 | **Moteur de mots-clés** : négatifs, signaux, rotation, curseurs, rendement (section 6) | `api/schema.sql`, `worker/domains.py` (amorçage), `sources/*.py`, `searches.py`, `sources/hiker.py`, dashboard | 12 h | Moins d'appels payés pour rien, meilleur taux de qualification, pilotage par la donnée |
| 10 | Score v2 : fit, taille, activité, signaux, exclusions + statut d'enrichissement et rafraîchissement (B16) | `enrichment/scoring.py`, `enrichment/website.py`, `enrichment/profiles.py` | 4 h | On contacte les bonnes PME, pas les chaînes ni les comptes inactifs |
| 11 | Email du décideur (section 3) avec confiance et garanties CNIL | nouveau `enrichment/decideur.py`, `sequences.py` (`prospect_email`) | 6 h | Taux de réponse nettement meilleur qu'avec contact@, sans payer d'outil |
| 12 | Couche LLM OpenRouter (budget, cache, JSON, masquage des données personnelles) : réponses, classification des marques par lots, accroche contrôlée | nouveau `worker/llm.py`, `replies.py`, `sequences.py`, `enrichment/` | 6 h | Qualification et personnalisation à coût nul, sans risque d'hallucination dans les faits |

Esquisses d'implémentation :

**1. Erreurs Gmail**
```python
# mailer.py : exceptions typées
class RecipientError(MailError): ...      # le prospect est en cause
class QuotaError(MailError): ...          # on arrête pour aujourd'hui
class AuthError(MailError): ...           # on arrête et on alerte
def _call(...):
    if r.status_code >= 400:
        reason = (r.json().get("error", {}).get("errors") or [{}])[0].get("reason", "")
        if r.status_code == 400: raise RecipientError(detail)            # Invalid To header, etc.
        if r.status_code == 429 or reason in ("rateLimitExceeded", "dailyLimitExceeded", "userRateLimitExceeded"): raise QuotaError(detail)
        if r.status_code in (401, 403): raise AuthError(detail)
        raise MailError(detail)
# sequences.py
except RecipientError as e: _fail(ps, str(e), final=True); continue
except (QuotaError, AuthError) as e: note_global(e); break
except MailError as e: _fail(ps, str(e)); continue           # incrémente attempts et décale next_send_at
```

**2. Réponses**
```python
OWN = [OPT_OUT, cfg.get("signature", "")]
def clean_reply(text): t = strip_quoted(text); [t := t.replace(s, "") for s in OWN if s]; return t
def classify(text):
    t = clean_reply(text); neg = hits(NEGATIVE, t); pos = hits(POSITIVE, t)
    if EXPLICIT_OPTOUT.search(t) and len(t) < 200: return "negative"   # « STOP », « désinscrire » dans un message court
    if neg and pos or (not neg and not pos): return llm_classify(t) or "neutral"   # neutre = tâche humaine
    return "negative" if neg else "positive"
# parse_raw : si la partie est text/html, supprimer <blockquote>…</blockquote> et div.gmail_quote avant de retirer les balises
```

**3. Suppression et DSN**
```sql
CREATE TABLE email_suppressions (email TEXT PRIMARY KEY, domain TEXT, reason TEXT, created_at TIMESTAMPTZ DEFAULT NOW());
ALTER TABLE brands ADD COLUMN email_status TEXT; ALTER TABLE creators ADD COLUMN email_status TEXT;  -- valid | invalid | risky
```
```python
status = re.search(r"^Status:\s*([245]\.\d+\.\d+)", dsn_text, re.M)
if status.startswith("5.1"): invalidate(original); suppress(addr, "hard_bounce")
elif status.startswith("4."): retry_later(ps, hours=24)
elif status.startswith("5.7"): set_setting("mail_paused", {"reason": status}); alert()
# sent_today : status IN ('sent', 'bounced')
# auto_enroll et send_step_email : AND lower(email) NOT IN (SELECT email FROM email_suppressions)
```

**4. Domaines partagés**
```python
SHARED = ("myshopify.com", "wixsite.com", "business.site", "square.site", "webflow.io", "jimdofree.com",
          "e-monsite.com", "wordpress.com", "blogspot.com", "company.site", "bigcartel.com", "sumupstore.com",
          "netlify.app", "vercel.app", "github.io", "carrd.co", "mystrikingly.com", "over-blog.com")
if any(host == s or host.endswith("." + s) for s in SHARED): return host   # garder l'hôte complet
```
Audit : `SELECT domaine, COUNT(*) FROM brands WHERE domaine IN (SHARED) GROUP BY 1`. Les fiches concernées se ré-enrichissent à partir de leur handle Instagram ou de leur URL d'origine.

**5. DM**
- `sequences.canal='instagram_dm'` : `auto_enroll` désactivé par défaut.
- Avant chaque relance : `cl.direct_thread(thread_id).messages` ; s'il y a un message de l'autre utilisateur, marquer `replied`.
- `except (LoginRequired, ChallengeRequired, PleaseWaitFewMinutes)` : `set_setting('dm_paused')` et `break`, **sans** `_fail`.

**6. Cache des verdicts**
- `remember(handle, f, verdict, purpose)`. Requêtes : `WHERE purpose IN (%s, 'any')`.
- Verdicts neutres (`prive`, `introuvable`, `etranger`) en `any`, `hors_taille` et `pas_une_marque` propres à l'usage.

**7. Mentions légales et Registre**
```python
def legal_info(client, domain):          # renvoie siren, emails, directeur_publication, raison_sociale
    for url in legal_urls(home_links) + ["/mentions-legales", "/pages/mentions-legales", "/policies/legal-notice", "/legal"]:
        page = fetch(client, urljoin(base, url))
        if page and (s := find_siren(page)) and luhn_ok(s): return parse_legal(page, s)
def resolve_registre_domain(brand):      # marques du Registre sans domaine
    for cand in candidates(brand.nom, brand.enseignes):     # slug.fr, slug.com, slug-paris.fr, tiret ou non
        if mx_or_a_exists(cand) and (li := legal_info(client, cand)) and li.siren == brand.siren:
            return cand                                       # preuve par le SIREN : aucun faux positif
    return brave_search_fallback(brand) if budget_ok() else None   # 5 $ par mois de crédit
```
Pour toutes les marques ayant un domaine : remplir `siren` s'il est vide. Si le SIREN existe déjà sur une autre fiche, **proposer une fusion** (tâche) plutôt que la faire automatiquement.

**8. Emails**
```python
def clean_html_for_emails(html):
    html = re.sub(r"\\u00([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), html, flags=re.I)
    html = unquote(html)
    html += " ".join(cf_decode(h) for h in re.findall(r'data-cfemail="([0-9a-f]+)"', html))
    return html
def cf_decode(h): k = int(h[:2], 16); return "".join(chr(int(h[i:i+2], 16) ^ k) for i in range(2, len(h), 2))
# pick_email : une adresse hors domaine n'est acceptée que si elle est dans un mailto ET sur un webmail FR (gmail, orange, free, sfr, laposte, hotmail, outlook, icloud)
```

**9. Moteur de mots-clés** : voir la section 6 (`keywords`, `keyword_runs`, `keyword_stats`, `pick_keywords`, `excluded`, curseurs).

**10. Score v2 et rafraîchissement**
- Créateur : `+1` si `dernier_post_at > NOW() - 21 days`, condition `exclusion IS NULL`, `+signal_score`.
- Marque : `+1` si l'effectif ou le CA est dans la cible (de 1 à 49 salariés ou de 100 k€ à 20 M€), `-∞` (non qualifiable) si chaîne, procédure collective BODACC ou `email_status='invalid'`.
- `enrich_status ∈ {ok, retry, dead}`, réessais à 1, 3 et 7 jours, rafraîchissement des marques tous les 90 jours et des créateurs « qualifiés » tous les 30 jours (Business Discovery si possible).

**11. Email du décideur** : algorithme de la section 3.4.
- `prospect_email()` choisit `email_decideur` si sa confiance est ≥ 0,75, sinon `email_contact`.
- Le nom du décideur sert alors dans « À l'attention de ».

**12. LLM** : client de la section 5.4.
- Table `llm_cache(key PK, task, output JSONB, created_at)` et compteur `llm_usage(day, task, n)`.
- Tâches : `reply_class` (ambiguës seulement), `brand_type` (par lots de 20, nocturne), `hook` (faits numérotés, contrôle anti-invention), `keyword_suggest` (hebdomadaire).

**À faire juste après (hors top 12)**
- OAuth **Internal** sur un Workspace secondaire (B17), avec l'âge du jeton dans le heartbeat (configuration, environ 1 h).
- En-têtes `List-Unsubscribe` et `Date` (B18), 1 h.
- Envois étalés aléatoirement et jours fériés (B22), 1 h.
- **Marques partenaires des créateurs** comme source de marques, environ 4 h, gain élevé.
- Business Discovery à la place de HikerAPI pour l'enrichissement, environ 4 h, économies.
- Signal France Travail (recrutement marketing) et BODACC (exclusion des procédures), environ 4 h chacun.
- Meta Ad Library : pagination, `eu_total_reach`, liste noire (B14), 2 h.
- Hook anti-SSRF sur les redirections (B15), claim de l'enrichissement (B19), fermeture du client httpx (B20) : 1 h au total.

---

## Sources
- OpenRouter, limites : https://openrouter.ai/docs/api-reference/limits
- OpenRouter, modèles de secours (`models`) : https://openrouter.ai/docs/guides/routing/model-fallbacks
- OpenRouter, confidentialité et journalisation : https://openrouter.ai/docs/guides/privacy/logging et https://openrouter.ai/docs/guides/features/zdr
- API Recherche d'entreprises (7 appels par seconde) : https://www.data.gouv.fr/fr/dataservices/api-recherche-dentreprises/ ; documentation : https://recherche-entreprises.api.gouv.fr/docs/ ; code : https://github.com/annuaire-entreprises-data-gouv-fr/search-api
- BODACC (API DILA) : https://www.data.gouv.fr/dataservices/api-bulletin-officiel-des-annonces-civiles-et-commerciales-bodacc et https://echanges.dila.gouv.fr/OPENDATA/BODACC/DILA_API-BODACC_Presentation_20260327.pdf
- Mentions légales (Bercy Infos) : https://www.economie.gouv.fr/entreprises/site-internet-mentions-obligatoires ; LCEN article 1-1 après loi SREN : https://www.legalplace.fr/guides/mentions-legales/
- CNIL, reconstitution d'adresses professionnelles (16/10/2026) : https://www.cnil.fr/fr/reconstitution-adresses-professionnelles-quel-cadre
- CNIL, prospection par courrier électronique : https://cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel
- CNIL, sanction KASPR à 240 000 € : https://www.cnil.fr/fr/aspiration-de-donnees-sanction-de-240-000-euros-lencontre-de-la-societe-kaspr
- Limites d'envoi Gmail Workspace : https://knowledge.workspace.google.com/admin/gmail/gmail-sending-limits-in-google-workspace (anciennement https://support.google.com/a/answer/166852)
- Consignes Google pour les expéditeurs : https://support.google.com/a/answer/81126 ; FAQ et renforcement de novembre 2025 : https://support.google.com/mail/answer/14229414
- Quotas de l'API Gmail : https://developers.google.com/workspace/gmail/api/reference/quota
- OAuth, expiration à 7 jours en mode Testing : https://developers.google.com/identity/protocols/oauth2#expiration (cité dans https://groups.google.com/g/adwords-api/c/Z_kihrf6VCE)
- RFC 8058, désinscription en un clic : https://datatracker.ietf.org/doc/html/rfc8058
- Railway, réseau sortant et SMTP réservé à l'offre Pro : https://docs.railway.com/reference/outbound-networking
- Meta Ad Library API : https://developers.facebook.com/docs/graph-api/reference/ads_archive/ ; limites Graph : https://developers.facebook.com/docs/graph-api/overview/rate-limiting/
- Instagram Business Discovery : https://developers.facebook.com/docs/instagram-platform/instagram-api-with-facebook-login/business-discovery ; changelog : https://developers.facebook.com/documentation/instagram-platform/changelog
- Fermeture de Google Custom Search JSON API (1/1/2027) : https://blog.apify.com/google-custom-search-api-alternative/ et https://brave.com/learn/google-api-shutdown/
- Tarifs Brave Search API : https://api-dashboard.search.brave.com/documentation/pricing
- TikTok Commercial Content API : https://developers.tiktok.com/products/commercial-content-api ; bibliothèque : https://support.tiktok.com/en/account-and-privacy/personalized-ads-and-data/commercial-content-library
- Pappers API : https://www.pappers.fr/api
- France Travail, API Offres d'emploi : https://www.data.gouv.fr/fr/dataservices/api-offres-demploi/ (portail : https://francetravail.io)
- Shopify `products.json` (sources tierces) : https://dev.to/shan_yun_ab0c7ad30b46ad2d/shopifys-open-secret-every-store-exposes-productsjson-30ni
- Empreintes de stack : https://github.com/enthec/webappanalyzer
- Common Crawl, index en Parquet : https://commoncrawl.org/blog/index-to-warc-files-and-urls-in-columnar-format et https://github.com/commoncrawl/cc-index-table
- Tarifs Outscraper : https://outscraper.com/pricing/

---

## Revue de la vague 2 (correctifs faits à partir de ce rapport)

Périmètre relu : `mailer.py`, les fonctions d'envoi de `sequences.py`, `replies.py`, `textutils.py`, `enrichment/website.py`, `enrichment/profiles.py`, `instagram_dm.py`, `api/routers/suppressions.py` et le contrôle avant envoi, `keywords.py`, `sources/*.py`, `searches.py`. Également lu, sans modification : `enrichment/ai.py` et `scheduler.py`. Le travail de la vague est globalement solide : erreurs Gmail triées, pauses `mail_health` et `dm_health` levées à échéance, liste d'exclusion vérifiée à l'inscription et juste avant chaque envoi, SQL paramétré partout (les f-strings ne concatènent que des noms internes), hook SSRF appliqué à chaque redirection.

### Bugs trouvés et corrigés (un test chacun, dans `tests/test_review.py`)

| # | Gravité | Fichier | Bug | Correctif |
|---|---|---|---|---|
| R1 | **Critique** | `outreach/sequences.py` (`_send_emails`) | Une exception qui n'est pas une `MailError` remontait jusqu'à APScheduler sans repousser la ligne. Exemple : `compose()` lève `UnicodeEncodeError` pour `andré@marque.fr` et `ValueError` pour un retour à la ligne dans le nom. La ligne restait en tête de `pending()` et **bloquait toute la file à chaque passage**, comme B1. | `except Exception` par ligne. L'essai est compté (`_fail`, 3 au plus, espacés d'un jour) et on passe à la suivante. Arrêt du passage après 3 erreurs inattendues d'affilée (bug de notre côté). |
| R2 | **Critique** | `outreach/sequences.py` (`send_queued`) | Même chose pour un email écrit à la main : une adresse mal formée bloquait la boîte d'envoi (job toutes les 15 s, toujours le même message en tête). | `except Exception` par message, qui passe en `failed` avec l'erreur. Les suivants partent. |
| R3 | **Haute** | `outreach/sequences.py` (`_send_emails`, `_send_dms`, `process_sequences`) | **Double envoi possible.** `pending()` lit la file sans réservation. Or le job manuel « Envois et relances » (`_tick`) et le cron `send_sequences` ont des identifiants différents (`max_instances=1` ne les sépare pas), et Railway peut faire tourner deux workers pendant un déploiement. Les deux passages envoyaient le même email ou le même DM. | Réservation atomique de chaque ligne juste avant l'envoi (`_claim` : `UPDATE … WHERE next_send_at <= NOW() RETURNING id`, valable 10 min), libérée si la boîte se met en pause (`_release`). Plus un verrou de processus autour de `process_sequences`, qui évite aussi de dépasser le plafond du jour. |
| R4 | **Haute** | `outreach/mailer.py` (`GoogleMailer.fetch_inbound`) | Un 429 en cours de lecture (60 unités par lecture `raw`, jusqu'à 500 lectures après un redémarrage) faisait perdre tout ce qui avait déjà été lu. Ces messages étaient pourtant déjà marqués « vus » : **réponses jamais traitées jusqu'au redémarrage suivant**, et le scénario se répétait. Un message supprimé (404) bloquait aussi la lecture à chaque passage. | Au plus 80 lectures `raw` par passage (le reste attend le passage suivant, 10 min plus tard). En cas de quota ou de panne, on rend ce qui a déjà été lu. Un 404 est marqué « vu » et ignoré. |
| R5 | Moyenne | `outreach/mailer.py` (`SmtpMailer.fetch_inbound`) | Même perte qu'en R4 sur une coupure IMAP en cours de lecture. | On rend ce qui a déjà été lu. |
| R6 | Basse | `sources/brands.py` (`from_registre`) | Sur un 429, la page était sautée et le curseur passait à la suivante : ces entreprises n'étaient plus jamais lues avant le retour au début de la liste. | On réessaie la même page une fois, sinon on reprendra à cette page au prochain passage. |

Suite complète : 130 tests au vert, dont les 9 de `test_review.py`.

### Risques restants (du plus grave au moins grave)

1. **Données personnelles envoyées à l'IA** (`enrichment/ai.py`, pas dans mon périmètre d'édition). La fiche d'un créateur part vers des modèles `:free` d'OpenRouter avec `nom`, `instagram_handle`, `ville` et `bio` (300 caractères, **non nettoyée**). Une bio contient souvent un email ou un téléphone, ce qui contredit la docstring (« jamais d'email, de téléphone »). Or les fournisseurs gratuits peuvent journaliser ou entraîner sur les prompts. À faire : retirer emails, téléphones et URL de la bio avant envoi (`EMAIL_RE`, `\+?\d[\d .-]{8,}`), envoyer le pseudo plutôt que le nom, et activer le filtre ZDR d'OpenRouter ou n'utiliser que des modèles sans journalisation.
2. **Double envoi sur échec ambigu.** Un délai dépassé sur `POST /messages/send` devient `TransientError`, la ligne est repoussée de 30 min et renvoyée, alors que Gmail a pu accepter le premier envoi. Même risque si `save_message` échoue juste après un envoi réussi (maintenant compté comme un essai : renvoi le lendemain au lieu de 15 min plus tard). Parade peu coûteuse : avant de renvoyer une étape déjà tentée (`last_error` non vide), chercher `rfc822msgid:<Message-ID>` dans la boîte (5 unités). Cela suppose de générer le `Message-ID` une seule fois par étape.
3. **`send_queued` sans réservation entre processus.** Deux workers pendant un déploiement Railway peuvent envoyer deux fois un email écrit à la main. Le job est déjà protégé dans un même processus (`max_instances=1`). Parade : un statut `sending` avec expiration, ce qui touche le dashboard et `api/`, donc hors périmètre ; ou un recouvrement de déploiement à 0 dans Railway.
4. **Deux implémentations de la liste d'exclusion** (`keywords.suppressed` et `add_suppression` d'un côté, `database.find_suppression` et `add_suppression` de l'autre), avec des normalisations différentes. `database` vérifie aussi le domaine principal d'un sous-domaine, `keywords` passe par `web_domain`. Pas de faille constatée aujourd'hui, mais elles divergeront. Il faudrait garder une seule implémentation, dans `database.py`.
5. B19 : l'enrichissement planifié et celui qui suit une recherche peuvent analyser les mêmes marques en parallèle (appels Hiker payés deux fois, au plus 20 par passage).
6. `website.py` : TOCTOU de rebinding DNS (l'IP vérifiée n'est pas celle à laquelle httpx se connecte), et `r.text` lit tout le corps avant la coupure `MAX_BYTES`. Le risque est faible, les réponses ne sont jamais renvoyées à l'utilisateur.
7. Points mineurs :
   - les clients `Hiker` créés dans `profiles.py` et `searches.py` ne sont jamais fermés ;
   - le curseur Google Maps arrondit à 20 et perd des résultats quand `per_query` vaut 10 ;
   - Registre : quand le plafond est atteint au milieu d'une page, la fin de la page est sautée. Je ne l'ai pas corrigé, car relire la page bloquerait le curseur : les fiches déjà connues comptent comme « trouvées ». Il faudrait un curseur `page:position` ;
   - IMAP : pas de `logout()` en cas d'erreur.

### État de la liste B1 à B20

| Bug | État |
|---|---|
| B1 file bloquée sur erreur Gmail | Corrigé (erreurs triées). Une variante subsistait (exceptions hors `MailError`) : corrigée ici (R1, R2). |
| B2 STOP de notre pied pris pour un refus | Corrigé (`strip_own`, `clean_reply`, cas mixtes en « à vérifier »). |
| B3 sous-domaines d'hébergeurs fusionnés | Corrigé (`SHARED_HOSTS`). |
| B4 fiches du registre sans domaine ni email | **Ouvert** : aucune résolution du domaine à partir du nom et du SIREN. |
| B5 cache `instagram_checked` partagé | Partiel : verdicts filtrés selon le contexte (`BRAND_ONLY_VERDICTS`, `hors_taille`), pas de colonne `purpose`. |
| B6 réponses aux DM non lues, erreurs de compte imputées au prospect | Corrigé (`thread_has_reply`, `pause_dms`, `DMAccountError`). Double DM : corrigé ici (R3). |
| B7 rebonds hors plafond | Corrigé. |
| B8 rebonds non triés | Corrigé (4.x journalisé seulement, 5.7 met en pause, rebond définitif ajouté à la liste d'exclusion). |
| B9 extraction d'emails sans décodage | Corrigé (cfemail, `%XX`, `\u00XX`, entités, adresses hors domaine filtrées). |
| B10 lecture Gmail limitée à la boîte de réception | Corrigé (pagination, archivés inclus, marqué « vu » après traitement). Perte sur quota : corrigée ici (R4, R5). |
| B11 pas de liste d'exclusion globale | Corrigé (table `suppressions`, page dédiée, vérification avant chaque envoi). |
| B12 photographe cité comme partenaire | Partiel : `sponsor_tags` d'abord. |
| B13 francophones étrangers pris pour des Français | Corrigé à l'exclusion (`_foreign`). `pays='FR'` reste déduit du signal. |
| B14 Meta Ad Library sans pagination | Corrigé (`after`). |
| B15 SSRF par redirection | Corrigé (hook à chaque saut). Reste le TOCTOU DNS. |
| B16 `enriched_at` posé même en échec | Corrigé (réessais, `MAX_SITE_TRIES=4`). |
| B17 jeton Google à 7 jours en mode Testing | **Ouvert** : configuration Google, pas du code. |
| B18 en-têtes `Date` et `List-Unsubscribe` | Corrigé. |
| B19 enrichissement en double | **Ouvert**. |
| B20 client httpx jamais fermé | Corrigé (`run_brand_search`). Restent les clients Hiker. |
