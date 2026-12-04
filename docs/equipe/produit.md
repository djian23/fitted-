# Fitted CRM : revue produit (découverte continue)

*Rôle : directeur produit. Date : 4 décembre 2026. Analyse faite à partir du code (lu, pas supposé), du site fitted.fr (copie locale `scratchpad/fitted-site/index.html`), de recherches web 2025-2026, et des rapports `commercial.md` et `couts.md` (lus à la fin pour ne pas les répéter : je les cite quand une idée y figure déjà et je vais plus loin). `dev.md`, arrivé pendant la rédaction, est intégré en section 7.*

---

## 0. Ce qu'il faut retenir

**L'outil est solide jusqu'au premier « oui », puis il s'arrête.** Recherche, enrichissement, score, IA, séquences, lecture des réponses et matching sont en place et soignés. Mais tout ce qui fait gagner de l'argent à Fitted après la réponse positive n'existe pas : rendez-vous, proposition, contrat, campagne, envoi de produits, suivi des publications, statistiques, commission, séquestre, paiement des créateurs, réachat. Le site public promet pourtant déjà « 3 à 5 profils audités », un « séquestre 48 h », un « suivi par code promo et lien » et un espace « collaborations, ventes et ROI » (copie du site, sections Concept et Espace Marques).

**Trois trous structurants :**
1. **Pas d'argent dans le CRM.** Aucune colonne de montant, de budget ni de commission (`api/schema.sql`). Le fondateur ne peut pas répondre à la question « combien va-t-on facturer ce mois-ci ? ».
2. **Pas de personnes.** Une seule clé d'accès partagée (`api/main.py`, `require_admin` ; `dashboard/src/App.jsx`, écran « Clé d'accès »). Personne ne peut être attribué à un prospect ou à une tâche. Le journal ne sait pas qui a agi (`activities` n'a pas d'auteur). Impossible de fixer des objectifs ou de faire un classement, et un·e stagiaire a les mêmes droits que le fondateur (suppression définitive, réglages mail).
3. **Pas de mémoire du temps.** Le statut n'a pas de date de changement. L'entonnoir est donc une photo (`api/routers/pipeline.py`, `stats.py`) : impossible de voir où les prospects stagnent ou combien de jours dure une étape.

**Cinq défauts qui coûtent déjà des affaires ou créent un risque (à corriger avant toute nouveauté) :**
- **« Pas pour le moment » vaut « Perdu » pour toujours.** Le motif `pas (?:pour le moment|pour l'instant|actuellement…)` est dans la liste NEGATIVE (`worker/outreach/replies.py`, ligne 17). `apply_reply` passe alors la fiche en `lost`. Ensuite, `CLOSED` contient `lost` et `enroll` refuse les fiches fermées (`api/routers/sequences.py`, `fermes`). Une marque qui a dit « recontactez-moi en janvier » ne sera jamais recontactée.
- **Le motif de perte n'est jamais noté** (`api/crm.py`, `set_status`). On ne peut donc pas apprendre de ses pertes.
- **Supprimer une fiche ne protège pas le prospect.** `DELETE /brands/{id}` efface tout (`api/routers/prospects.py`, l. 203-208), et la recherche suivante peut recréer la fiche et la recontacter (`worker/database.py`, `upsert_brand`), y compris une personne qui avait écrit STOP. Un STOP ne vaut que pour la fiche concernée, pas pour la même adresse sur une autre fiche (convergence avec `commercial.md` §6 n° 3).
- **Le badge « Réponses positives à traiter » ne descend jamais.** Il compte toutes les réponses positives des 7 derniers jours, traitées ou non (`api/routers/stats.py`, `unread_positive`). Aucun champ « traité » n'existe. Le badge du menu (`Sidebar.jsx`) ne sert donc pas de file de travail.
- **Une séquence terminée sans réponse ne déclenche rien** (`worker/outreach/sequences.py`, `_advance` → `completed`). Le prospect reste « Contacté » indéfiniment : pas d'appel, pas de LinkedIn, pas de relance dans trois mois.

*(L'échelle du score affichée en /5 alors que le calcul est sur 100 était un sixième défaut. Elle vient d'être corrigée par un autre agent : `ui.jsx` `ScoreDots` et `Infos.jsx` sont désormais en /100. Reste à vérifier les seuils du filtre `score_min` de `ProspectList.jsx`.)*

---

## 1. Frictions par persona (une journée dans l'outil)

### (a) Le fondateur, lundi 8 h 30

| Moment | Friction ou manque | Écran / fichier |
|---|---|---|
| Ouvre « Vue d'ensemble » | Que des volumes (envoyés, réponses, entonnoir). **Aucun euro** : ni CA signé, ni CA prévisionnel, ni commission. | `pages/Dashboard.jsx`, `routers/stats.py` |
| Compare à la semaine dernière | Pas de variation par rapport à la période précédente sur les KPI. Il faut retenir les chiffres de mémoire. | `Dashboard.jsx` (`Kpi` sans delta) |
| « Qui a fait quoi ? » | Aucun utilisateur, aucun auteur dans le journal, aucun classement. | `main.py` (`require_admin`), table `activities` |
| « Où ça bloque ? » | L'entonnoir ne donne ni temps par étape ni liste des prospects qui stagnent. Faute de date de changement de statut, « RDV depuis 3 semaines sans suite » est invisible. | `routers/pipeline.py`, `schema.sql` |
| « Pourquoi on perd ? » | Aucun motif de perte. Les « plus tard » sont mélangés aux vrais refus. | `crm.py`, `replies.py` |
| Veut le point de la semaine sur son téléphone | Aucun rapport automatique (email, Slack). Il faut se connecter et naviguer. | `worker/scheduler.py` (aucune tâche de reporting) |
| Matching | « Matchs en cours » compte tous les matchs, y compris refusés et terminés (`COUNT(*) FROM matches`). Le chiffre est trompeur. | `stats.py`, ligne `matches` |
| Clients | La page Clients n'est qu'une liste filtrée (`status = signed`) : rien sur le montant, la date de signature, les campagnes en cours, la satisfaction ou la date de réachat. | `pages/Clients.jsx` |
| Coûts | Aucun suivi des crédits consommés par recherche (HikerAPI, Outscraper) dans le tableau de bord. `couts.md` §4 l'a calculé à la main. | `searches.details` |

### (b) La commerciale qui traite 40 prospects par jour

| Moment | Friction ou manque | Écran / fichier |
|---|---|---|
| Choisit ses prospects | Pas de « ma file du jour » ni de vue « chauds aujourd'hui » : un tri par score ne dit pas qui contacter maintenant. Pas de vues enregistrées (« Bijoux Paris avec email »). Pas de tags ni de listes (salon, partenaire, recommandation). | `components/ProspectList.jsx` |
| Enchaîne les fiches | Il faut ouvrir la fiche, lire, fermer, puis ouvrir la suivante. Pas de bouton « Suivant », pas de raccourcis clavier (J/K, E pour écrire, T pour relancer). Sur 40 fiches, cela fait environ 120 clics évitables. | `ProspectDrawer.jsx` |
| Appelle | Le lien `tel:` existe, mais l'appel n'est pas journalisé : pas de « J'ai appelé, répondeur / à rappeler / RDV ». La relance n'a ni heure, ni type, ni compte rendu. | `prospect/Infos.jsx`, table `tasks` (pas de `due_at`, de `type` ni de `notes`) |
| LinkedIn | `linkedin_url` existe, mais les séquences ne connaissent que `email` et `instagram_dm`. Pas d'étape manuelle « LinkedIn » ou « Appel » (voir `commercial.md` §6 n° 5). | `routers/sequences.py`, `outreach/sequences.py` |
| Répond à un positif | La fenêtre d'email est vierge : pas de modèles (« envoyer 3 profils », « proposer un créneau », « tarifs »), pas de brouillon IA, pas de lien de prise de rendez-vous. | `components/EmailComposer.jsx` (44 lignes) |
| Le prospect veut un RDV | Il faut passer le statut « RDV » à la main. Pas de date ni d'heure, pas de lien Meet, pas d'agenda. **Sortie de l'outil vers Google Agenda.** | `ProspectDrawer.jsx` (`Header`), `crm.py` |
| Le prospect répond par DM Instagram | Les réponses aux DM ne sont pas lues : seuls les emails sont relevés (`poll_replies`). **Sortie de l'outil vers l'application Instagram.** | `outreach/replies.py`, `outreach/instagram_dm.py` |
| Mauvais interlocuteur (« voyez avec Julie ») | Une marque n'a qu'un décideur (`prenom_decideur`, `email_decideur`). Pas de contacts multiples, pas de « transférer vers ». | `schema.sql` (table `brands`) |
| Fil d'une conversation | La boîte de réception montre des cartes isolées : pour lire l'échange complet, il faut ouvrir la fiche. | `pages/Inbox.jsx` |
| Même personne, deux marques | Un dirigeant de deux marques du même groupe peut recevoir deux séquences : pas de dédoublonnage par email ni par personne. | `worker/database.py` (`BRAND_KEYS` : domaine, SIREN, page Meta) |
| Actions groupées | Seulement « séquence » et « statut » : pas d'attribution, de tag, de relance groupée ni d'annulation après un changement de statut groupé. | `pages/Prospects.jsx` (`BulkBar`) |
| Fin de séquence | Rien ne se passe (voir § 0). | `outreach/sequences.py` |
| Fenêtre d'envoi | Lundi à vendredi, 9 h à 17 h, en dur. Pas de jours fériés (le 25 décembre, les envois partent), pas de pause pendant les congés. | `worker/scheduler.py`, ligne 28 |

### (c) La chargée de campagnes (marques signées et leurs créateurs)

| Moment | Friction ou manque | Écran / fichier |
|---|---|---|
| Reçoit une marque signée | Pas de fiche campagne ni de brief : objectif, client idéal (âge, ville), panier moyen, budget (produit offert ou cachet), dates, livrables, nombre de créateurs. **Le site public demande pourtant tout cela à la marque** (Matching Studio : « Panier moyen », « Gifting pur / + 50 à 150 € / Cachet »). **Tout finit dans la note libre du match** (« budget, dates, ce qui a été dit… »). | `matching/SavedMatches.jsx` (placeholder de la note), `schema.sql` (`matches.note`) |
| Cherche des créateurs | Le matching n'accepte que le **même domaine** (`WHERE c.niche = %s`) : une marque de bijoux ne voit pas les créatrices mode ou lifestyle. Il propose aussi des créateurs non inscrits ni vérifiés, au même niveau que les autres. | `routers/matching.py`, l. 141-145 |
| Prépare la sélection | Le site promet « une première sélection de profils anonymisés par e-mail ». Aucun générateur de sélection, de PDF ni de lien : on fait des copies d'écran et on copie-colle. **Sortie vers Canva, Google Slides ou Gmail.** | `matching/PitchBlock.jsx` (texte seulement) |
| Fait valider la marque | La marque ne peut pas dire oui ou non profil par profil. La chargée note les réponses à la main dans l'étape du match. | `matches.status` |
| Vérifie la qualité du créateur | Pas de part de faux abonnés, pas de démographie (âge, sexe, pays), pas de tarifs, pas de certificat ARPP, alors que le site affiche « < 9 % de faux abonnés, 88 % d'audience féminine ». | `prospect/Infos.jsx` (`creatorGroups`) ; `couts.md` §2.3 pour la limite des données |
| Contrat | Contrat écrit obligatoire au-delà de 1 000 € HT, produits offerts compris (décret du 28 novembre 2025, voir `commercial.md` §4.3). Aucun modèle, aucune signature électronique. **Sortie vers Word et Yousign.** | n/a |
| Envoi du produit | Pas d'adresse de livraison du créateur, pas de numéro de suivi, pas de « bien reçu ? ». | `creators` (pas de colonne adresse) |
| Publication | Pas de livrables : date prévue, lien du post, date réelle, mention « Collaboration commerciale » vérifiée. **Aucune relance automatique des contenus en retard.** | n/a |
| Bilan | Pas de statistiques de campagne (vues, engagement, clics, ventes par code promo, coût par vue), pas de rapport client. **Sortie vers Google Sheets.** | n/a |
| Argent | Pas de commission, de facture, d'état du séquestre ni de paiement du créateur « 48 h après publication », pourtant promis sur le site. **Sortie vers Stripe, Pennylane ou la banque.** | n/a |
| Après la campagne | Pas d'avis ni de NPS, pas de relance de réachat (« on refait pour la fête des mères ? »). | n/a |

### (d) Le ou la stagiaire, premier jour

| Moment | Friction ou manque | Écran / fichier |
|---|---|---|
| Se connecte | Reçoit la clé maîtresse : pas de compte, pas de rôle, accès aux réglages mail et aux clés d'API. | `App.jsx` (`Login`), `pages/Settings.jsx` |
| Découvre l'outil | Seule aide : la liste « Mise en route », qui parle de configuration, pas de méthode. Pas de visite guidée, pas de glossaire (score, séquence, qualifié), pas de « playbook » (quoi dire au téléphone, objections). | `Dashboard.jsx` (`Setup`) |
| S'entraîne | Le mode démo (en cours, `api/demo.py`) est le bon terrain d'entraînement, mais il n'existe pas de parcours d'exercices (« réponds à ces 5 réponses fictives »). | `api/demo.py` |
| Lance une recherche | Peut consommer des crédits payants sans aucune estimation affichée avant de lancer. | `pages/Search.jsx` |
| Fait une erreur | La suppression est définitive (une confirmation, mais pas de corbeille). Un changement de statut groupé ne s'annule pas. Le journal ne dit pas qui l'a fait. | `ProspectDrawer.jsx` (`Footer`), `Prospects.jsx` (`BulkBar`) |
| Écrit à un prospect | Pas de relecture par un senior (« envoyer pour validation ») ni de garde-fou : avertissement de secteur encadré non bloquant, pas de plafond par personne. | `lib/domains.js` (`domainWarning`), `EmailComposer.jsx` |
| Sur téléphone | L'interface est responsive (`App.jsx`, en-tête mobile), mais ce n'est pas une PWA : pas de `manifest`, pas d'installation, pas de notification. | `dashboard/index.html` |

---

## 2. Benchmark : ce que font les autres, ce qu'on peut refaire simplement

| Outil | Fonction clé (2025-2026) | Ce qu'on refait simplement chez nous | Source |
|---|---|---|---|
| **Pipedrive** | « Deal rotting » (une affaire inactive change de couleur, seuil réglable), prévision qui se recalcule à chaque mise à jour, comparaison prévu / réalisé, assistant qui suggère la suite | Table `deals` avec montant et probabilité, kanban coloré selon l'ancienneté de l'étape, tuile « CA pondéré du mois » | [pipedrive.com/product-updates](https://pipedrive.com/product-updates), [forecast](https://pipedrive.com/en/features/sales-forecasting-software), [ZoomInfo](https://pipeline.zoominfo.com/sales/pipedrive-features) |
| **HubSpot Sales Hub** | Agent de prospection sur signaux, prise de RDV intégrée, devis générés et alerte quand le prospect ouvre le devis, préparation de RDV par l'IA | Lien de prise de RDV en variable, proposition PDF avec page publique et compteur d'ouvertures, fiche « préparer le RDV » résumée par l'IA | [hubspot.com/products/sales-hub](https://www.hubspot.com/products/sales-hub), [win-deals](https://www.hubspot.com/products/artificial-intelligence/win-deals) |
| **folk** | Assistant de relance (repère quand relancer et rédige), résumé de la relation, actions suggérées, enrichissement automatique | Brouillon IA dans la boîte de réception, résumé IA en tête de fiche, « prochaine action suggérée » | [folk.app/articles/crm-with-ai-follow-up-assistant](https://www.folk.app/ko/articles/crm-with-ai-follow-up-assistant), [folk AI](https://www.folk.app/crm-for-x/lp/ai) |
| **lemlist** | Préchauffage des boîtes (lemwarm), boîte de réception unifiée email et LinkedIn, rotation des boîtes, générateur de campagne par IA | Rotation et préchauffage : voir `couts.md` §2.4. Boîte unifiée : ajouter les réponses aux DM. | [lemlist review 2026](https://lemlist.com/blog/lemlist-review), [ZoomInfo lemlist](https://pipeline.zoominfo.com/sales/lemlist-features) |
| **La Growth Machine** | Séquence multicanal (LinkedIn, email, X, messages vocaux) avec conditions entre canaux, boîte unifiée, synchronisation CRM | Étapes « tâche » LinkedIn et appel dans nos séquences, condition « si pas d'email, alors DM » | [lagrowthmachine.com/features](https://lagrowthmachine.com/features/) |
| **Apollo** | Vente fondée sur des signaux (changement de poste, recrutement, intention, visites du site), route les comptes chauds vers des séquences | Table `signals` générique et onglet « Chauds aujourd'hui » ; visiteurs de fitted.fr identifiés quand ils viennent d'un lien suivi (`?ref=<id>`) | [apollo.io signal-based selling](https://apollo.io/insights/signal-based-selling) |
| **Upfluence** | Gestion de campagne en étapes, envoi de produits et logistique e-commerce, paiements des créateurs (Stripe, 120 pays) | Livrables et colis par match, paiements via Stripe Connect quand le séquestre sera lancé | [influencermarketinghub Upfluence](https://influencermarketinghub.com/Upfluence/), [Capterra](https://www.getapp.com/marketing-software/a/upfluence/) |
| **Modash** | Part de faux abonnés, filtres d'audience, application Shopify (codes promo, envoi de produits, ventes par créateur), suivi automatique des contenus | Code promo et ventes par créateur (webhook Shopify de la marque, ou saisie), suivi des posts qui mentionnent la marque via HikerAPI | [apps.shopify.com/modash](https://apps.shopify.com/modash), [modash.io](https://modash.io/features/influencer-discovery) |
| **Kolsquare** | Rapports de campagne automatiques et tableau de bord partagé en direct avec le client, EMV standardisée, analyse de sentiment des commentaires | Page publique « bilan de campagne » (lien signé) avec vues, engagement, EMV simple et ventes | [kolsquare measure](https://kolsquare.com/en/products/measure-and-optimize-your-campaigns), [automates measurement](https://www.kolsquare.com/en/blog/how-kolsquare-automates-influencer-marketing-measurement) |
| **Favikon** | Classements par niche, marques les plus citées par les leaders d'une niche, export PDF pour le client, suivi des mentions | « Marques les plus citées par nos créateurs » (la donnée existe dans `marques_partenaires`), export PDF de sélection | [favikon rankings](https://www.favikon.com/features/socialmediarankings) |
| **Skeepers / Hivency** | Communauté de nano et micro-créateurs inscrits qui **candidatent** aux campagnes, briefs, validation des contenus et échanges tracés en un seul endroit, échantillonnage | Page publique de candidature créateur, campagnes « ouvertes » auxquelles les inscrits candidatent | [lafabriquedunet Skeepers Influence](https://www.lafabriquedunet.fr/logiciel/skeepers-influence), [digitiz Hivency](https://digitiz.fr/outil/hivency) |
| **Influence4You** | Agence et plateforme françaises : communauté de créateurs inscrits, gestion de campagne de bout en bout | Même logique que ci-dessus : le portail créateur est l'actif qui manque | [digitiz Influence4You](https://digitiz.fr/agences/influence4you) |

**Conclusion du benchmark.** Notre prospection est déjà au niveau de Lemlist ou LGM pour une petite équipe. Notre retard est sur **trois briques que tous les acteurs de l'influence ont** : la campagne (brief, livrables, validation), la mesure (rapport client) et le paiement. Il porte aussi sur **deux briques que tous les CRM ont** : les montants (prévision) et les utilisateurs (attribution).

---

## 3. Toutes les parties de l'activité : carte de couverture

| Étape | Couvert aujourd'hui ? | Ce qui manque |
|---|---|---|
| Trouver des marques et créateurs | ✅ `worker/sources/*`, `pages/Search.jsx` | Signaux datés (`commercial.md` §1.2), import CSV, recherche « lookalike » des clients |
| Qualifier | ✅ score sur 100 et IA (`schema.sql`, `enrichment/ai.py`) | Fraîcheur des signaux, critères éliminatoires bloquants |
| Contacter | ✅ séquences email et DM | Étapes manuelles, A/B, jours fériés, opposition globale |
| Répondre | 🟡 `Inbox.jsx` | État « traité », modèles, brouillon IA, réponses aux DM, fil de conversation |
| Rendez-vous | 🟡 statut `meeting` sans date | Date et heure, lien Meet, Google Agenda, préparation, compte rendu |
| Proposition | ❌ | PDF ou page de proposition, montant, suivi d'ouverture |
| Signature | 🟡 statut `signed` | Montant, date, commission, contrat signé |
| Brief de campagne | ❌ | Table `campaigns` |
| Sélection et validation par la marque | 🟡 `matches` (étapes) | Lien partagé avec un choix oui / non par profil |
| Contrats (marque, créateur, agent) | ❌ | Modèles avec mentions obligatoires (loi 2023-451), signature électronique |
| Envoi de produits | ❌ | Adresse, transporteur, suivi, « bien reçu » |
| Suivi des publications | ❌ | Table `deliverables`, relances des retards, vérification de la mention commerciale |
| Statistiques de campagne | ❌ | Vues, engagement, EMV, codes promo, ventes, rapport client |
| Facturation et commission | ❌ | Factures (Pennylane ou Stripe Invoicing), commission par affaire |
| Séquestre et paiement des créateurs | ❌ (promis sur le site) | Stripe Connect ou Mangopay, déblocage 48 h après publication |
| Avis et satisfaction | ❌ | NPS marque et créateur |
| Réachat | ❌ | Relance à J+30 / J+60, calendrier saisonnier |
| Côté créateur : inscription, vérification, portefeuille | ❌ (statut `registered` posé à la main) | Page de candidature, vérification par connexion Instagram, tarifs, revenus, kit média |
| Équipe : utilisateurs, attribution, objectifs, classement | ❌ | Table `users`, `owner_id`, objectifs |
| Reporting : hebdo automatique, prévision | ❌ | Tâche planifiée du lundi, table `deals` |
| Intégrations : Agenda, Slack, WhatsApp, Stripe, Pennylane, Sheets | 🟡 Gmail uniquement (OAuth dans `routers/settings.py`) | Webhooks sortants, scope Calendar, export Sheets |
| RGPD : registre, opposition, conservation | 🟡 mention STOP (`sequences.py`), aucun pixel | Liste d'opposition, purge à 3 ans, export ou effacement d'une personne, registre |
| Sécurité | 🟡 clé unique, limite d'essais (`main.py`), secrets chiffrés (`vault.py`) | Comptes, rôles, journal d'audit, CORS `*` à resserrer |
| Mobile | 🟡 responsive | PWA, notifications, vue « ma journée », appel suivi d'un compte rendu |

---

## 4. Backlog (63 idées)

Légende des colonnes :
- **Problème** : ce qui coince aujourd'hui.
- **Fonction** : ce qu'on construit.
- **Valeur** : temps gagné ou chiffre d'affaires.
- **Effort** : S (moins d'1 jour), M (2 à 5 jours), L (plus d'1 semaine).
- **Dép.** : dépendances.
- **Existant** : ce qui existe déjà, partiellement, et où.

### 4.1 Gains rapides (moins d'1 jour chacun)

| # | Problème | Fonction | Valeur | Effort | Dép. | Existant |
|---|---|---|---|---|---|---|
| Q1 | « Pas pour le moment » vaut « perdu à vie » | Nouveau classement `later` détecté avant NEGATIVE. La fiche reste ouverte et une relance « Recontacter » est créée à +90 jours avec la réponse citée. | Récupère de 10 à 20 % des réponses négatives (hypothèse à mesurer) | S | – | `replies.py`, l. 17 et 88-92 |
| Q2 | On ne sait pas pourquoi on perd | Motif de perte obligatoire quand on passe en « Perdu » : pas de budget, déjà une agence, hors cible, pas de réponse, STOP, timing, autre. Le motif est rempli automatiquement depuis la réponse. | Pilotage du ciblage et des messages | S | – | `crm.set_status` |
| Q3 | Le badge des réponses positives ne descend jamais | `messages.handled_at`, bouton « Traité », et passage automatique en « traité » quand on répond depuis le CRM. Badge = réponses non traitées. | Aucune réponse chaude oubliée | S | – | `stats.py` (`unread_positive`) |
| Q4 | Un STOP ne vaut que pour une fiche | Table `suppressions` (email, domaine, handle) vérifiée partout (voir Top 10 n° 1) | Risque juridique et réputation | S | – | `commercial.md` §6 n° 3 |
| Q5 | Une suppression permet la redécouverte | « Supprimer » propose « et ne plus jamais contacter » (ajout à la liste d'opposition), et la suppression simple devient un archivage | Évite les recontacts gênants | S | Q4 | `prospects.py` (`delete`) |
| Q6 | La séquence se termine dans le vide | À `completed` sans réponse, créer une relance « Appeler / LinkedIn » à J+3, puis un recontact automatique à +120 jours | Plus de RDV avec les mêmes prospects | S | – | `outreach/sequences.py` (`_advance`) |
| Q7 | Enchaîner 40 fiches prend du temps | Boutons « Précédent / Suivant » dans la fiche, raccourcis J/K, E (email), T (relance), S (statut), N (note) | Environ 15 à 20 min gagnées par jour et par commercial (hypothèse) | S | – | `ProspectDrawer.jsx`, `prospect-context.jsx` |
| Q8 | L'appel n'est pas tracé | Bouton « J'ai appelé » avec un résultat en un clic (répondeur, rappeler, pas intéressé, RDV) qui ajoute une note et une relance | Historique complet, fin de la double saisie | S | – | `prospect/Infos.jsx` (lien `tel:`) |
| Q9 | Pas de modèles de réponse | Modèles dans Réglages (avec les variables existantes), menu « Insérer » dans la fenêtre d'email | Réponse en 30 s au lieu de 5 min | S | – | `EmailComposer.jsx`, `lib/templates.js` (`render`) |
| Q10 | Prendre un RDV oblige à sortir de l'outil | Variable `{lien_rdv}` (page de réservation Google Agenda, gratuite) et bouton « Proposer un créneau » | Moins d'allers-retours, plus de RDV | S | Q9 | `replies.py` détecte déjà « calendly » |
| Q11 | On ne voit pas qui stagne | `status_changed_at` (et table `status_history`), badge « depuis 12 j », tri « les plus anciens » | Repère les affaires qui pourrissent | S | – | `brands.updated_at` (trop large) |
| Q12 | KPI sans comparaison | Variation par rapport à la période précédente sur chaque KPI du tableau de bord | Lecture en 10 s | S | – | `stats.py` (paramètre `days`) |
| Q13 | Il faut ouvrir l'outil pour savoir quoi faire | Récapitulatif email à 8 h 30 : relances du jour, réponses à traiter, RDV | Démarrage de journée plus rapide | S | Q3 | `scheduler.py`, `mailer.compose` |
| Q14 | Envois les jours fériés | Fenêtre d'envoi réglable, jours fériés français, mode congés | Délivrabilité, image | S | – | `scheduler.py`, l. 28 |
| Q15 | Partager une fiche en interne | « Copier le résumé » (nom, chiffres clés, dernier échange, lien) pour Slack ou WhatsApp | Coordination | S | – | `ProspectDrawer.jsx` (`Footer`, lien de fiche) |
| Q16 | Refaire les mêmes filtres chaque jour | Vues enregistrées (les filtres sont déjà dans l'URL) | Gain de temps | S | – | `ProspectList.jsx` (`FILTER_KEYS`) |
| Q17 | « Matchs en cours » est faux | Ne compter que les étapes `proposed`, `accepted` et `live` | Chiffre fiable | S | – | `stats.py` |

### 4.2 Prochain sprint (2 à 5 jours chacun)

| # | Problème | Fonction | Valeur | Effort | Dép. | Existant |
|---|---|---|---|---|---|---|
| P1 | Clé partagée, aucun rôle | Comptes individuels, rôles (admin, commercial, stagiaire), sessions | Sécurité, prérequis de l'équipe | M | – | `main.py` (`require_admin`) |
| P2 | Personne n'est responsable d'un prospect | `owner_id` sur marques, créateurs et tâches. Filtres « Mes prospects » et « Mes relances ». Attribution groupée et répartition automatique (tour à tour ou par domaine). | Plus de doublons d'effort, base des objectifs | M | P1 | `BulkBar` |
| P3 | Aucun montant | Table `deals` (budget, commission, probabilité, date de clôture) et prévision pondérée | Répond à « combien ce mois-ci ? » | M | – | rien |
| P4 | Pipeline invisible | Kanban marques par étape d'affaire, glisser-déposer, couleur selon l'ancienneté, total en € par colonne | Pilotage visuel | M | P3, Q11 | `pipeline.py` (comptes seulement) |
| P5 | Pas de rapport | Rapport du lundi par email et Slack (voir Top 10 n° 6) | 30 min par semaine, alignement | M | Q12, P3 | – |
| P6 | Alertes manquées | Webhooks sortants (Slack, Discord, WhatsApp via Make) : réponse positive, RDV, signature, pic de rejets | Réactivité : répondre dans l'heure double les chances (hypothèse courante, à mesurer) | S-M | – | – |
| P7 | RDV hors outil | RDV daté avec lien Meet et synchronisation Google Agenda (scope Calendar ajouté à l'OAuth Google existant). Le statut passe en « RDV » tout seul. | Fin de la double saisie | M | – | `routers/settings.py` (OAuth Google) |
| P8 | Séquences sans LinkedIn ni appel | Étapes « tâche » (LinkedIn, appel, DM manuel) qui créent une relance datée et mettent la séquence en pause | Multicanal (`commercial.md` §6 n° 5) | M | – | `outreach/sequences.py` |
| P9 | Classement par regex fragile | Classement IA des réponses en secours (intéressé, tarifs, plus tard, mauvais interlocuteur, refus, absent) et brouillon de réponse IA | Moins d'erreurs, réponse plus rapide | M | Q1 | `llm.py`, `replies.classify` |
| P10 | Un seul décideur par marque | Table `contacts` (plusieurs personnes par marque, rôle, email, LinkedIn), « transférer vers » quand la réponse est « voyez avec Julie » | Garde l'affaire en vie | M | – | colonnes `*_decideur` |
| P11 | Brief dans une note libre | Table `campaigns` (brief complet) et page Campagnes | Base de toute la suite | M | P3 | `matches.note` |
| P12 | Sélection par copier-coller | Lien public signé : 3 à 5 profils (anonymisés ou non), la marque coche oui ou non avec un commentaire | Validation en 1 jour au lieu de 5 (hypothèse) | M | P11 | `matching.py` (`pitch`, `match_score`) |
| P13 | Proposition faite dans Canva | Proposition PDF (brief, profils, prix, commission, conditions) à partir de la campagne, avec page imprimable et compteur d'ouvertures | Ton professionnel, cycle plus court | M | P11 | – |
| P14 | Matching trop étroit | Domaines voisins (mode, bijoux, lifestyle…), filtres ville, taille et prix, badge « inscrit et vérifié » en tête | Meilleures sélections | S-M | – | `matching.py`, l. 141 |
| P15 | Fiche créateur sans données utiles à Fitted | Tarifs (Reel, post, story), adresse de livraison, statut IBAN, faux abonnés estimés, démographie déclarée (capture des statistiques), certificat ARPP | Sélections crédibles, tient la promesse du site | M | – | `prospect/Infos.jsx` (`FIELDS.creator`) |
| P16 | Pas d'import | Import CSV ou Google Sheets (salons, anciens fichiers) avec dédoublonnage et source « import : nom » | Exploite les listes d'exposants (`commercial.md` I6) | M | Q4 | export CSV déjà présent |
| P17 | RGPD artisanal | Page « Données personnelles » : purge automatique 3 ans après le dernier contact, export et effacement d'une personne, registre des traitements pré-rempli | Conformité | M | Q4 | – |
| P18 | Impossible de tester deux messages | Variantes A/B par étape, avec la variante stockée dans `messages` et les statistiques par variante | Taux de réponse en hausse (`commercial.md` §6 n° 8) | M | – | `by_sequence` dans `stats.py` |
| P19 | Pas de tags | Tags libres et filtres | Segmentation | S-M | – | – |
| P20 | Qui a supprimé ? | Journal d'audit (auteur, action, avant / après) | Confiance, formation | S | P1 | `activities` |

### 4.3 Grands chantiers (plus d'1 semaine)

| # | Problème | Fonction | Valeur | Effort | Dép. | Existant |
|---|---|---|---|---|---|---|
| G1 | Publications non suivies | Table `deliverables`, détection automatique des posts qui mentionnent la marque (HikerAPI), relances des retards, contrôle de la mention « Collaboration commerciale » | Moins d'impayés et de litiges, promesse du séquestre tenue | M-L | P11 | `creators.py` (`partnerships`, lecture des posts) |
| G2 | Pas de bilan client | Statistiques de campagne (vues, engagement, EMV simple, clics, ventes par code promo) et page bilan partagée avec le client | Réachat, preuve de valeur | L | G1 | – |
| G3 | Argent hors outil | Commission et factures (Pennylane ou Stripe Invoicing), séquestre (Stripe Connect), versement au créateur 48 h après publication validée | Encaissement, promesse du site | L | P3, G1, avis juridique | – |
| G4 | Envoi de produits | Adresse du créateur (formulaire), transporteur, numéro de suivi, relance « bien reçu ? », relance de contenu à J+10 après réception | Cadence de campagne | M-L | P15 | – |
| G5 | Contrats | Génération des contrats (marque, créateur, mandat d'agent) avec les mentions obligatoires de la loi 2023-451 et du décret 2025-1137, signature (Docuseal, open source, ou Yousign) | Obligation légale au-delà de 1 000 € HT | L | P11, P15, avocat | – |
| G6 | Côté créateur absent | Portail créateur : candidature, vérification par connexion Instagram professionnelle (Graph API, vraies statistiques), tarifs, revenus, kit média généré | Actif propriétaire (comme Hivency ou Influence4You), données d'audience gratuites | L | A6 | calculateur sur le site |
| G7 | Côté marque absent | Portail marque : brief, validation des profils, suivi, résultats (« collaborations, ventes et ROI au même endroit », promis sur le site) | Rétention | L | P11, P12, G2 | – |
| G8 | Une seule boîte d'envoi | Plusieurs boîtes en rotation, avec préchauffage (voir `couts.md` §2.4, non repris ici) | Volume | M | P1 | `couts.md` |
| G9 | Mobile limité | PWA (manifest, service worker, notifications push), vue « Ma journée », appel suivi d'un compte rendu dicté puis résumé par l'IA | Réactivité hors du bureau | M-L | P6 | responsive déjà en place |
| G10 | Pas d'après-campagne | NPS marque et créateur à J+7, relance de réachat à J+30 et J+60, calendrier saisonnier par secteur | Chiffre d'affaires récurrent | M | P11 | – |

### 4.4 Paris audacieux (personne ne les a demandés)

| # | Problème | Fonction | Valeur | Effort | Dép. | Existant |
|---|---|---|---|---|---|---|
| A1 | Un tri par score ne dit pas *quand* appeler | **Score « moment idéal »** : somme des signaux datés avec décote (nouvelles pubs, nouveaux produits, recrutement, saison du secteur, visite de fitted.fr), et onglet « Chauds aujourd'hui » | Taux de réponse ×2 à ×3 sur les prospects chauds (ordre de grandeur cité par `commercial.md` §0) | M | – | `commercial.md` §1.2 (poids proposés) |
| A2 | On ne sait pas qu’une marque lance une collection | **Détection des lancements sur Shopify** (source déjà identifiée dans `dev.md` §2, ici transformée en signal daté) : la plupart des boutiques Shopify exposent `/products.json`. Comparaison chaque semaine du nombre de produits et des dates de publication, avec le signal « 12 nouveaux produits cette semaine ». Coût quasi nul, sans clé d'API. | Accroche datée et légitime | S-M | A1 | `brands.plateforme = 'Shopify'` (`website.py`) |
| A3 | Les perdus restent morts | **Réveil des perdus** : quand une marque perdue relance des pubs, lance des produits ou atteint la date de « plus tard », elle repasse en « À recontacter » avec le contexte. Aujourd'hui, `upsert_brand` ignore les signaux des fiches perdues. | Pipeline gratuit | S-M | Q1, Q2, A1 | `worker/database.py` (`upsert_brand`) |
| A4 | Données sous-exploitées | **« Vos clients en parlent déjà »** : les créateurs en base qui citent la marque deviennent une preuve sociale dans le premier message (« 3 créatrices beauté de Lyon ont déjà présenté vos produits ») | Accroche imbattable | S | – | `creators.marques_partenaires` (même constat dans `commercial.md` n° 1 ; ici, angle preuve sociale) |
| A5 | Prospection marque à froid | **Prospection inversée** : un créateur inscrit cite une marque qui n'est pas cliente, et on contacte la marque avec ce créateur déjà disponible (« une créatrice de 18 000 abonnés qui aime vos produits est prête »). | Conversion bien plus haute qu'à froid (hypothèse) | S-M | A4 | `matching.pitch` |
| A6 | Recrutement des créateurs coûteux | **Page publique de candidature** : formulaire, fiche créée en statut « candidat », vérification ensuite. Lien en bio de Fitted, QR code pour les événements, partage du calculateur de tarif du site. | Créateurs entrants gratuits, consentement propre (RGPD) | M | – | calculateur sur fitted.fr |
| A7 | La marque hésite sur le budget | **Simulateur de ROI** dans la proposition (panier moyen × vues estimées × taux de conversion de référence) | Lève l'objection prix | S-M | P13 | calculateur du site |
| A8 | On cherche au hasard | **Jumeaux des clients** : recherche automatique des prospects les plus proches des marques signées (secteur, plateforme, pubs, taille, ville), puis une recherche « lookalike » chaque nuit | Ciblage qui s'auto-améliore | M | – | `searches.recurrente` |
| A9 | Pas d'alerte de départ | **Score de santé client** : pas de campagne depuis 60 jours, NPS bas ou contenus en retard déclenchent une alerte de réachat | Rétention | M | G10 | – |
| A10 | Personne ne relit la journée | **Coach IA du soir** : lit les échanges du jour et propose « 3 choses à faire demain » et les objections repérées | Discipline commerciale | M | P9 | `llm.py` |
| A11 | Saisonnalité ignorée | **Calendrier marketing par secteur** (Saint-Valentin pour les bijoux, fête des mères, rentrée, Black Friday, Noël) qui programme les séquences 6 semaines avant l'échéance | Timing naturel | S-M | – | `domains.py` |
| A12 | Pas de bouche-à-oreille | **Parrainage** marque → marque et créateur → créateur, avec un code, une source « parrainage » et une récompense | Croissance à coût nul | S-M | A6 | `commercial.md` n° 10 (côté créateurs) |
| A13 | Les bonnes réponses aux objections se perdent | **Bibliothèque d'objections mesurée** : quelle réponse a mené au RDV (lien message → étape suivante) | Montée en compétence du stagiaire | M | P9 | messages et statuts |
| A14 | Risque légal pour la marque | **Contrôle de conformité des posts** (mention « Collaboration commerciale », secteurs interdits) avant de débloquer le séquestre | Argument de vente « zéro risque » | M | G1 | `domains.py` (`avertissement`) |
| A15 | Envoi à heure fixe | **Meilleure heure d'envoi apprise** sur nos propres réponses (jour et heure), et fenêtre ajustée automatiquement | Quelques points de réponse en plus | S-M | Q14 | `messages.sent_at` et `replied` |
| A16 | Salons et événements | **Mode salon sur mobile** : photo d'une carte de visite ou d'un badge, extraction par l'IA, fiche créée et séquence « rencontré au salon » | Exploite les salons (Who's Next, Maison&Objet en janvier 2027) | M | G9 | `llm.py` |
| A17 | Visites de fitted.fr invisibles | **Lien de suivi par prospect** dans les emails (`fitted.fr/?r=<code>`) : un clic sur le site crée le signal « a visité le site » et une alerte | Signal d'intention fort, sans pixel dans l'email | S-M | A1 | aucun pixel (choix assumé) |
| A18 | Le créateur ne revient pas | **Récapitulatif mensuel au créateur** (« 3 marques de ton domaine cherchent des profils ») qui le réactive | Communauté vivante | M | G6 | – |
| A19 | Apprentissage manuel du score | **Recalibrage automatique des poids** du score sur les signatures réelles (régression simple tous les mois, affichée « ce qui prédit la signature ») | Score de plus en plus juste | M | P3 | `brand_score_base` |

**Total : 17 + 20 + 10 + 19 = 66 idées** (dont 3 qui recoupent des recommandations de `commercial.md`, signalées).

---

## 5. Top 10 à faire maintenant (avec une esquisse dans ce code précis)

Critères de choix : chiffre d'affaires ou risque immédiat, effort faible, et déblocage des idées suivantes. Ordre conseillé : 1 à 4 cette semaine, 5 à 7 le sprint suivant, 8 à 10 ensuite.

### 1. Liste d'opposition globale et suppression qui protège (Q4 + Q5)
*Converge avec `commercial.md` n° 3 et `dev.md` B11 (table `email_suppressions`, en-tête `List-Unsubscribe`) : utiliser leur table en l'étendant. J'ajoute le chemin de suppression, le chemin de redécouverte, les comptes Instagram et l'écran.*
- **Table**
  ```sql
  CREATE TABLE IF NOT EXISTS suppressions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    kind TEXT NOT NULL CHECK (kind IN ('email','domain','instagram')),
    value TEXT NOT NULL, reason TEXT, source TEXT, created_at TIMESTAMPTZ DEFAULT NOW());
  CREATE UNIQUE INDEX IF NOT EXISTS uq_suppr ON suppressions(kind, lower(value));
  CREATE OR REPLACE FUNCTION is_suppressed(e TEXT, d TEXT, h TEXT) RETURNS BOOLEAN ...
  ```
- **Alimentation**
  - `replies.apply_reply` : si la réponse correspond à STOP, « désinscrire » ou « ne plus me contacter », insérer l'adresse email.
  - `prospects.delete` : nouveau paramètre `?forget=1` qui insère l'email, le domaine et le compte Instagram.
  - Saisie manuelle dans Réglages.
- **Vérifications**
  - `outreach/sequences.pending()` : ajouter `AND NOT is_suppressed(...)`.
  - `send_step_email` et `send_queued` : lever `MailError("Adresse en liste d'opposition")` en échec définitif.
  - `routers/sequences.enroll` : nouveau compteur `bloques`.
  - `worker/database.upsert_brand` et `upsert_creator` : ne pas créer de fiche si elle est en liste d'opposition (ou la créer directement en `lost` avec le motif « opposition »).
- **Routes** : `GET/POST/DELETE /api/suppressions`.
- **Écran** : Réglages, onglet « Données personnelles », liste et ajout. Dans la fiche, la suppression propose deux boutons : « Archiver » et « Supprimer et ne plus jamais contacter ».
- **Effort** : 1 jour.

### 2. « Plus tard », motif de perte et réveil automatique (Q1 + Q2 + A3)
- **Schéma** : `ALTER TABLE brands/creators ADD lost_reason TEXT, ADD snooze_until DATE, ADD status_changed_at TIMESTAMPTZ`. Plus une table `status_history(prospect_kind, prospect_id, old, new, reason, user_id, at)`, qui sert aussi à la n° 10.
- **Classement des réponses** (`worker/outreach/replies.py`)
  - Sortir de NEGATIVE les motifs de report, ajouter une liste `LATER` (« pas pour le moment », « rentrée », « janvier », « l'année prochaine », « plus tard », « recontactez-moi ») et la tester en premier.
  - `apply_reply('later')` : statut `lost`, motif « plus tard », `snooze_until = today + 90` (ou la date détectée si un mois est cité). Les relances s'arrêtent.
- **Motif obligatoire** : `crm.set_status(kind, pid, old, new, reason=None)` exige `reason` pour `lost` (le motif `auto_*` est rempli par le robot).
  - Écran : quand on choisit « Perdu » dans `ProspectDrawer.Header` ou `BulkBar`, une petite fenêtre propose les motifs en pastilles.
- **Réveil** : `worker/scheduler.py` lance `wake_snoozed()` chaque jour à 7 h. Pour chaque fiche `lost` avec `snooze_until <= today`, elle crée la relance « Recontacter {nom} (avait dit : "…") » et passe la fiche en `qualified`.
  - Il faut aussi autoriser `enroll` pour les fiches `lost` dont le report est échu (`routers/sequences.py`, condition `fermes`).
  - Plus tard, A3 ajoutera le réveil sur signal.
- **Boîte de réception** : ajouter `later` dans `SENTIMENT` (`ui.jsx`), dans `TONES` (`Inbox.jsx`) et dans `MessageUpdate` (`routers/messages.py`).
- **Tableau de bord** : bloc « Pourquoi on perd » (`stats.py` : `GROUP BY lost_reason`).
- **Effort** : 1,5 jour.

### 3. Boîte de réception « À traiter » et modèles de réponse (Q3 + Q9 + Q10)
- **Schéma** : `ALTER TABLE messages ADD handled_at TIMESTAMPTZ, ADD handled_by UUID`.
- **API**
  - `stats.unread_positive` devient `direction='inbound' AND sentiment IN ('positive','neutral','later') AND handled_at IS NULL`.
  - `PATCH /api/messages/{id}` accepte `handled: true`.
  - `prospects.send_email` marque comme traitées les réponses de ce prospect.
  - Nouveau KPI : délai médian entre une réponse positive et notre réponse.
- **Écran**
  - `Inbox.jsx` : nouvelle vue par défaut « À traiter », bouton « Traité », regroupement par prospect pour afficher le fil.
  - `EmailComposer.jsx` : menu « Insérer un modèle ». Les modèles sont stockés dans `settings` (clé `snippets`) et passent par `render()` de `lib/templates.js`.
  - Variable `{lien_rdv}` dans Réglages, Email.
- **Effort** : 1 jour.

### 4. Comptes utilisateurs, attribution et journal (P1 + P2 + P20)
- **Schéma**
  - Table `users` : `id`, `email UNIQUE`, `nom`, `role` (`admin`, `commercial` ou `stagiaire`), `password_hash` (argon2) ou jeton de lien magique, `active`, `created_at`.
  - Colonnes `owner_id` sur `brands` et `creators`, `assignee_id` sur `tasks`, `user_id` sur `activities` et `messages`, `created_by` sur `searches`.
- **Authentification** (`api/main.py`)
  - `POST /api/auth/login` renvoie un jeton signé en HMAC avec la clé `SECRETS_KEY` existante.
  - `require_user` place l'utilisateur courant dans un ContextVar, sur le modèle de `DEMO` dans `db.py`.
  - `API_SECRET_KEY` reste un accès admin de secours.
  - Les rôles se contrôlent par dépendance (`require_role('admin')` sur les routes `settings`, `DELETE` et la purge).
- **Répartition** : réglage `assignment` (`round_robin` ou `par_domaine`), appliqué dans `scoring.score_all` au passage en `qualified`.
- **Écrans**
  - `Login` : email et mot de passe.
  - Réglages, onglet « Équipe ».
  - Filtre « Responsable » et valeur par défaut « Moi » dans `ProspectList` et `Tasks`.
  - « Attribuer à » dans `BulkBar`.
  - Auteur affiché dans la chronologie de la fiche.
- **Effort** : 3 jours. **Débloque** les objectifs, le classement, le récapitulatif personnel et plusieurs boîtes d'envoi.

### 5. Affaires en €, CA prévisionnel et pipeline kanban (P3 + P4 + Q11)
- **Table**
  ```sql
  CREATE TABLE deals (id UUID PK, brand_id UUID REFERENCES brands ON DELETE CASCADE, owner_id UUID,
    titre TEXT, stage TEXT DEFAULT 'rdv',  -- rdv | proposition | negociation | gagne | perdu
    budget_eur INTEGER, commission_pct NUMERIC(4,1), probabilite INTEGER, date_cloture DATE,
    lost_reason TEXT, stage_changed_at TIMESTAMPTZ DEFAULT NOW(), created_at, updated_at);
  ```
  - Probabilité par défaut selon l'étape, réglable dans Réglages.
  - Plusieurs affaires par marque : c'est ce qui rend le réachat possible.
- **Routes** : CRUD `/api/deals` et `GET /api/deals/forecast?months=3`. La prévision fait la somme de `budget × commission × probabilité` par mois de clôture, plus le réalisé.
- **Automatisme** : quand une marque passe en `meeting`, l'outil propose de créer l'affaire (fenêtre en un clic). `gagne` passe la marque en `signed`.
- **Écrans**
  - Nouvelle page `/pipeline` (kanban, total en € par colonne, carte orange au-delà de N jours sur la même étape, puis rouge au-delà de 2N).
  - Bloc « Affaires » dans la fiche marque.
  - Tuiles du tableau de bord : « Commission signée ce mois » et « Prévision pondérée à 90 jours ».
- **Effort** : 3 jours.

### 6. Rapport du lundi, récapitulatif du matin et alertes Slack (P5 + Q13 + P6)
- **Worker** (`scheduler.py`)
  - `CronTrigger(day_of_week='mon', hour=8, minute=10)` lance `weekly_report()`.
  - `hour=8, minute=25` du lundi au vendredi lance `daily_digest()` pour chaque utilisateur.
  - Le HTML est construit à partir des requêtes de `stats.py` : variations, prospects qui stagnent, motifs de perte, meilleure séquence, CA prévisionnel. Il part via `mailer.compose` et `get_mailer`.
- **Alertes**
  - Table `outbox_events(type, payload JSONB, sent_at)`, alimentée par `apply_reply`, `set_status` et `deals`.
  - Le worker les envoie au webhook Slack ou Discord enregistré (chiffré via `vault.py`).
  - L'API ne fait ainsi aucun appel sortant.
- **Réglages** : destinataires, webhook, choix des évènements.
- **Effort** : 2 jours.

### 7. Campagnes, brief et sélection partageable validée par la marque (P11 + P12)
- **Tables**
  - `campaigns` : `id`, `brand_id`, `deal_id`, `nom`, `objectif`, `cible` (JSONB : âge, sexe, ville), `panier_moyen`, `budget_type` (`gifting`, `gifting_cachet` ou `cachet`, mêmes valeurs que le Matching Studio du site), `budget_par_createur`, `nb_createurs`, `date_debut`, `date_fin`, `livrables` (JSONB), `statut` (`brief`, `selection`, `validation`, `production`, `publie`, `bilan` ou `clos`), `share_token`, `share_expires_at`.
  - `ALTER TABLE matches ADD campaign_id UUID, ADD brand_decision TEXT, ADD brand_comment TEXT, ADD decided_at TIMESTAMPTZ`.
- **Routes**
  - CRUD `/api/campaigns` et `POST /api/campaigns/{id}/share` (jeton aléatoire de 32 octets, expire après 30 jours).
  - Routes publiques sur le modèle de `settings.public_router` :
    - `GET /public/selection/{token}` renvoie des profils anonymisés (initiales, ville, domaine, abonnés, engagement, vues, partenariats) ;
    - `POST /public/selection/{token}/{match_id}` reçoit `{decision, comment}`, avec une limite de fréquence.
  - Chaque décision crée un évènement d'alerte (n° 6).
- **Écrans**
  - Page `/campaigns` (liste par statut) et détail avec une barre d'étapes.
  - Bouton « Ajouter à la campagne » depuis `FindMatch.jsx`.
  - Bouton « Envoyer la sélection » qui ouvre `EmailComposer` avec le lien.
  - Page publique `/s/:token` déclarée dans `App.jsx` **avant** le contrôle `authed`, sur le même modèle visuel que le Matching Studio du site.
- **Effort** : 4 jours. Prépare la proposition PDF (P13) et le portail marque (G7).

### 8. Livrables et relance des contenus en retard (G1, version minimale)
- **Table**
  ```sql
  CREATE TABLE deliverables (id UUID PK, campaign_id UUID, match_id UUID, creator_id UUID,
    type TEXT,          -- reel | post | story | tiktok
    date_prevue DATE, url TEXT, publie_at TIMESTAMPTZ, vues INT, likes INT, commentaires INT,
    mention_ok BOOLEAN,
    statut TEXT,        -- a_produire | en_validation | publie | en_retard | annule
    relances INT DEFAULT 0, updated_at);
  ```
- **Worker**
  - `chase_late_content()` chaque jour à 10 h : pour chaque livrable dont `date_prevue < today` et qui n'est pas publié, envoyer un email (ou préparer un DM) avec un modèle « petit rappel » et incrémenter `relances`. À 2 relances, créer une tâche pour la chargée de campagnes.
  - `detect_posts()` : pendant la campagne, lire les derniers posts du créateur avec la même fonction HikerAPI que `creators.py`. Si la légende ou un tag contient `@marque`, remplir `url`, `likes` et `vues`, et calculer `mention_ok` avec la regex `collaboration commerciale|publicité|partenariat rémunéré`.
- **Écrans** : tableau des livrables dans le détail de campagne, livrables en retard dans la page « À faire », bloc « Collaborations » dans la fiche créateur.
- **Effort** : 4 jours. Prépare le bilan (G2), le séquestre (G3) et le contrôle de conformité (A14).

### 9. Signaux « chauds » unifiés et onglet « Chauds aujourd'hui » (A1 + A2 + A4)
*`commercial.md` donne les signaux et leurs poids. Ici, l'architecture qui les accueille tous, et deux signaux immédiats et gratuits.*
- **Table**
  ```sql
  CREATE TABLE signals (id UUID PK, brand_id UUID, creator_id UUID,
    type TEXT,  -- cite_par_createur | nouveaux_produits | nouvelles_pubs | recrutement | saison | visite_site
    detail TEXT, poids INT, detected_at TIMESTAMPTZ DEFAULT NOW(), UNIQUE(brand_id, type, detail));
  ```
  - Colonne `brands.chaleur INT`, recalculée dans `score_all` : `SUM(poids × décote)` sur 90 jours, avec la décote de `commercial.md` §1.2.
- **Détecteurs (worker)**
  - **Cité par un créateur** : `INSERT ... SELECT` qui joint `creators.marques_partenaires` à `brands.instagram_handle`. Requête SQL pure, 0 €, immédiat.
  - **Nouveaux produits Shopify** : chaque semaine, pour les fiches `plateforme='Shopify'`, `GET https://{domaine}/products.json?limit=250` (avec le client httpx de `website.py` et sa protection `_safe_host`). Stocker `shop_products_count` et `shop_last_published_at`, et créer un signal si un produit a été publié il y a moins de 7 jours.
  - **Nouvelles pubs** : relire chaque semaine le nombre de pubs des `meta_page_id` connus. Cela suppose de corriger `upsert_brand`, qui ne met jamais `nb_pubs_meta` à jour (il ne remplit que les champs vides).
- **Utilisation**
  - Variable `{signal}` dans les séquences (`outreach/sequences.variables`) : « J'ai vu que vous venez de mettre en ligne 12 nouveautés ».
  - Une fiche `lost` qui reçoit un signal crée la relance « Réveil » (A3).
- **Écrans** : tuile « Chauds aujourd'hui » sur le tableau de bord, tri `chaleur` dans `ProspectList`, badge avec la liste des signaux dans la fiche.
- **Effort** : 3 jours.

### 10. Instrumenter l'outil pour la découverte continue (fondation de la section 6)
- **Tables**
  - `ui_events(user_id, page, action, meta JSONB, at)` : pages vues, ouvertures de fiche, clics sur les actions. Envoyées par lot toutes les 30 s par `api.js` (`POST /api/events`), sans outil tiers ni cookie, donc compatible RGPD.
  - `feedback(user_id, page, texte, at)` : bouton « Il me manque… » en bas du `Sidebar`.
  - `status_history` (créée au n° 2).
- **Écran** : Réglages, onglet « Usage » (pour l'admin), avec les requêtes de la section 6.
- **Effort** : 1 jour.

---

## 6. Comment continuer à trouver des idées

### 6.1 Les signaux à surveiller dans l'outil (et la requête qui va avec)

| Signal | Ce qu'il révèle | Comment le lire (une fois le n° 10 en place) |
|---|---|---|
| **Pages et actions les plus et les moins utilisées** | Une fonction jamais utilisée est cachée ou inutile. Une page très visitée avec peu d'actions est mal fichue. | `ui_events GROUP BY page, action` par semaine |
| **Moments où l'on quitte l'outil** | Copie d'un email, clic sur `tel:` ou sur un lien Instagram : chaque sortie est une intégration ou un écran manquant. | Évènements `copy_email`, `open_instagram`, `export_csv` |
| **Exports CSV** | Exporter, c'est souvent travailler ailleurs. Il faut demander ce qui se fait avec le fichier. | `ui_events action='export'` et colonnes filtrées |
| **Étapes où les prospects stagnent** | Médiane de jours par statut, ou par étape d'affaire. Une étape anormalement longue appelle une automatisation ou un contenu d'aide. | `status_history` : `percentile_cont(0.5)` de `(next.at - at)` par `new` |
| **Motifs de perte** | Évolution par domaine, par source et par séquence : un motif qui grimpe appelle une réponse produit (offre « gifting seul » si « pas de budget » monte). | `GROUP BY lost_reason, secteur, source` |
| **Corrections manuelles du classement des réponses** | Chaque correction est une erreur du classement automatique : la liste des réponses mal classées sert de jeu d'entraînement. | Nombre de `PATCH /messages/{id}` (à journaliser) par rapport aux réponses reçues |
| **Champs les plus modifiés à la main** | Ce que l'enrichissement rate (email du décideur, ville…) : c'est la priorité de l'enrichissement. | `activities` ou `audit` sur `PATCH /brands` |
| **Relances reportées plusieurs fois** | Une relance reportée trois fois n'est pas faite : soit elle est inutile, soit elle manque d'aide (modèle, script d'appel). | Compteur `postponed_count` sur `tasks` |
| **Réponse par étape de séquence et par accroche** | Les étapes inutiles et les accroches qui marchent (règle ou IA). | `messages.step` et accroche stockée (voir `commercial.md` n° 8) |
| **Rendement de chaque recherche** | Trouvés, qualifiés, contactés, réponses, signés et coût en crédits, par recherche et par domaine : on ferme les domaines morts et on double les bons. | `searches.details` joint à `brands.search_id` |
| **Délai de réponse aux réponses positives** | Au-delà de 4 h, la conversion baisse : c'est un sujet d'alertes ou de mobile. | `handled_at - created_at` |
| **Notes libres** | Mots qui reviennent (« tarifs », « agence », « TikTok », « UGC ») : besoins non couverts. | Résumé IA mensuel des notes (`llm.py`), en ne transmettant aucune donnée personnelle |
| **Réponses « mauvais interlocuteur »** | Volume qui justifie les contacts multiples (P10) | Catégorie de P9 |
| **Retards de contenus et litiges** (après G1) | Où la promesse « séquestre 48 h » coince | `deliverables` en retard, nombre de relances |
| **Bouton « Il me manque… »** | Demandes directes | Table `feedback`, relue chaque semaine |

### 6.2 Le rituel

- **Chaque lundi (30 min), revue produit** : lire le rapport hebdomadaire (n° 6), les 3 signaux qui ont le plus bougé dans le tableau ci-dessus et les nouveaux messages « Il me manque… ». En sortir 1 à 3 idées, notées en RICE (portée, impact, confiance, effort).
- **Chaque mois, « une journée dans la peau »** : le fondateur fait la journée complète d'un persona (commercial, chargée de campagnes, stagiaire) en chronométrant les clics et en notant chaque sortie de l'outil. On met ensuite à jour la section 1 de ce document.
- **Chaque mois, 3 + 3 entretiens** : 3 marques (dont 1 perdue) et 3 créateurs, avec toujours la même question : « la dernière fois que vous avez… (lancé une collab / été payé / reçu un produit), qu'est-ce qui a été pénible ? ».
- **Chaque trimestre, benchmark** : relire les journaux de modifications de Pipedrive, folk, lemlist, Modash et Kolsquare (URLs de la section 2) et noter une fonction par outil qu'on pourrait refaire en moins de 3 jours.
- **Règle d'or** : toute nouvelle fonction est livrée avec son évènement dans `ui_events`. Sinon, on ne saura pas si elle sert.

---

## 7. Articulation avec les autres rapports

- **`commercial.md`** : signaux et poids (§1.2), messages, cadre légal (§4) et top 10 CRM. Les idées en commun sont la liste d'opposition, le signal « créateurs qui citent la marque », les étapes manuelles, l'A/B et le parrainage. Ce rapport-ci ajoute : l'architecture `signals` et `chaleur`, la détection Shopify `products.json`, le réveil des perdus, la preuve sociale et la prospection inversée, et surtout tout l'**après-signature** (campagnes, livrables, contrats, séquestre, bilan, réachat), l'**argent** (affaires, prévision) et l'**équipe** (comptes, attribution, rapports).
- **`couts.md`** : rotation et préchauffage des boîtes, email du décideur, Apify, LLM payant. Non repris ici. À noter : passer à un LLM payant pour moins de 1 $ par mois (`couts.md` §1.d) rend P9 (classement IA des réponses et brouillons) plus fiable.
- **`dev.md`** (arrivé pendant la rédaction, lu ensuite) :
  - Il couvre déjà la liste de suppression (`email_suppressions`, B11, plan n° 3, avec `List-Unsubscribe` et un lien de désinscription en un clic), le classement des rebonds et Shopify `products.json` comme source (§2).
  - **Pour éviter deux tables** : garder son nom `email_suppressions` et l'étendre aux colonnes `kind` (`email`, `domain`, `instagram`) et `source` du Top 10 n° 1. Ma part en plus : le chemin « supprimer la fiche » et le contrôle dans `upsert_*` contre la redécouverte.
  - Pour A2 et le n° 9, réutiliser sa collecte `products.json` et y brancher la table `signals`.
  - Points qu'il ne traite pas, à lui soumettre :
    - authentification et rôles (n° 4) ;
    - route publique `/public/selection/{token}` (n° 7) : sécurité du jeton, limite de fréquence ;
    - CORS `*` dans `main.py` à resserrer quand des pages publiques existeront ;
    - classement `later` (n° 2), qui contredit sa règle « pas de décision irréversible automatique » : c'est justement l'objet du n° 2, qui transforme un `lost` définitif en report réversible.

---

## Sources

- Pipedrive : [product updates](https://pipedrive.com/product-updates), [sales forecasting](https://pipedrive.com/en/features/sales-forecasting-software), [AI sales assistant](https://pipedrive.com/en/features/ai-sales-assistant), [ZoomInfo, Pipedrive features 2026](https://pipeline.zoominfo.com/sales/pipedrive-features)
- HubSpot : [Sales Hub](https://www.hubspot.com/products/sales-hub), [AI win deals](https://www.hubspot.com/products/artificial-intelligence/win-deals)
- folk : [follow-up assistant](https://www.folk.app/ko/articles/crm-with-ai-follow-up-assistant), [AI CRM](https://www.folk.app/crm-for-x/lp/ai), [enrichment MCP](https://www.folk.app/it/changelog/enrichment-mcp)
- lemlist : [review 2026](https://lemlist.com/blog/lemlist-review), [ZoomInfo lemlist](https://pipeline.zoominfo.com/sales/lemlist-features)
- La Growth Machine : [features](https://lagrowthmachine.com/features/), [best multichannel tools](https://lagrowthmachine.com/best-multichannel-outreach-tools/)
- Apollo : [signal-based selling 2026](https://apollo.io/insights/signal-based-selling), [job changes](https://www.apollo.io/insights/best-tool-for-tracking-prospect-job-changes)
- Upfluence : [Influencer Marketing Hub](https://influencermarketinghub.com/Upfluence/), [GetApp](https://www.getapp.com/marketing-software/a/upfluence/), [Stack Influence (concurrent)](https://stackinfluence.com/stack-influence-vs-upfluence)
- Modash : [Shopify app](https://apps.shopify.com/modash), [discovery](https://modash.io/features/influencer-discovery)
- Kolsquare : [measure & optimize](https://kolsquare.com/en/products/measure-and-optimize-your-campaigns), [automated measurement](https://www.kolsquare.com/en/blog/how-kolsquare-automates-influencer-marketing-measurement)
- Favikon : [rankings](https://www.favikon.com/features/socialmediarankings), [product updates](https://www.favikon.com/de/rankings-categories/product-updates)
- Skeepers / Hivency / Influence4You : [La Fabrique du Net, Skeepers Influence](https://www.lafabriquedunet.fr/logiciel/skeepers-influence), [Digitiz Hivency](https://digitiz.fr/outil/hivency), [Digitiz Influence4You](https://digitiz.fr/agences/influence4you), [Capterra Hivency](https://www.capterra.fr/software/180256/hivency)
- RGPD et prospection : [CNIL, prospection par courrier électronique](https://cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel), [CNIL, règles de communication électronique](https://www.cnil.fr/fr/communication-electronique-quelles-regles), [guide Bpifrance-CNIL, relation client](https://WWW.CNIL.FR/sites/cnil/files/atoms/files/bpi-cnil-rgpd_fiche_2_ameliorez-maitrisez-votre-relation-client_0.pdf). La durée de 3 ans après le dernier contact est un repère à vérifier sur cnil.fr.
- Loi influence : [vie-publique, loi 2023-451](https://www.vie-publique.fr/loi/288793-loi-influenceurs-proposition-de-loi-delaporte-vojetta), [economie.gouv, devoirs des influenceurs](https://economie.gouv.fr/influenceurs-quels-sont-mes-devoirs), [BDM, contractualisation](https://www.blogdumoderateur.com/lois-influenceurs-contractualisation-devrait-pousser-ecosysteme-gagner-maturite/). Le seuil de 1 000 € HT (décret 2025-1137) est sourcé dans `commercial.md` §4.3.
- Site Fitted : copie locale `scratchpad/fitted-site/index.html` (promesses : audit des faux abonnés, 3 à 5 profils, séquestre 48 h, code promo et lien, espace marque et créateur).

*Limites : les fonctions des concurrents viennent surtout de leurs pages marketing ou de comparatifs écrits par d'autres concurrents. Les gains chiffrés marqués « hypothèse » sont à mesurer avec la section 6. L'accès public à `/products.json` varie selon les boutiques Shopify : à tester sur 20 fiches avant d'en faire un signal.*
