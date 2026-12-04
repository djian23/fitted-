"""Modèles de contrat fournis par défaut (insérés une fois en base, modifiables ensuite dans le CRM).

Format : markdown simple (# titre, ## section, paragraphes, listes « - », **gras**) et variables {{marque.nom}}.
Ces modèles sont une base de travail : ils doivent être relus et validés par un avocat avant tout usage.
"""

WARNING = "Modèle à faire valider par un avocat avant usage."

# Variables connues : libellé, aide et valeur par défaut éventuelle. Toute autre variable écrite dans un
# modèle ({{campagne.budget}}…) est acceptée et apparaît dans l'éditeur, à compléter à la main.
CATALOG = {
    "date":                  ("Date du contrat", "Remplie automatiquement : date du jour", None),
    "fitted.raison_sociale": ("Fitted : raison sociale", "Identité de Fitted, réglée une fois dans l'onglet Modèles", None),
    "fitted.forme":          ("Fitted : forme juridique", "Ex. SAS au capital de 1 000 €", None),
    "fitted.siren":          ("Fitted : SIREN", "9 chiffres", None),
    "fitted.adresse":        ("Fitted : adresse du siège", None, None),
    "fitted.representant":   ("Fitted : représentant", "Prénom et nom de la personne qui signe pour Fitted", None),
    "fitted.qualite":        ("Fitted : qualité du représentant", "Ex. Président", None),
    "fitted.email":          ("Fitted : email de contact", None, None),
    "marque.nom":            ("Marque : raison sociale", None, None),
    "marque.siren":          ("Marque : SIREN", "9 chiffres", None),
    "marque.adresse":        ("Marque : adresse du siège", None, None),
    "marque.site":           ("Marque : site internet", None, None),
    "marque.representant":   ("Marque : représentant", "Prénom et nom de la personne qui signe", None),
    "marque.email":          ("Marque : email du signataire", None, None),
    "createur.nom":          ("Créateur : nom et prénom", "Nom légal, pas le pseudo", None),
    "createur.handle":       ("Créateur : compte (pseudo)", "Instagram, ou TikTok pour un créateur TikTok", None),
    "createur.reseau":       ("Créateur : réseau du compte", "Instagram ou TikTok", "Instagram"),
    "createur.adresse":      ("Créateur : adresse", "Adresse postale ou siège de sa structure", None),
    "createur.email":        ("Créateur : email", None, None),
    "formule":               ("Formule", "Ex. mandat à la campagne, ou abonnement mensuel", None),
    "montant":               ("Montant HT (€)", "Chiffres seulement, ex. 2 400", None),
    "commission":            ("Commission Fitted (%)", "Ex. 20", None),
    "duree":                 ("Durée", "Ex. 12 mois", "12 mois"),
    "preavis":               ("Préavis de résiliation", "Ex. 30 jours", "30 jours"),
    "date_debut":            ("Date de début", "Format JJ/MM/AAAA", None),
    "campagne.description":  ("Nature de la mission", "Ce que le créateur présente et comment", None),
    "livrables.posts":       ("Nombre de publications", "Ex. 2", None),
    "livrables.stories":     ("Nombre de stories", "Ex. 4", None),
    "livrables.dates":       ("Dates de publication", "Ex. entre le 10 et le 20 mars 2027", None),
    "plateformes":           ("Plateformes", "Ex. Instagram", "Instagram"),
    "avantages":             ("Avantages en nature", "Produits offerts et leur valeur, ou « Aucun »", "Aucun"),
    "cession.duree":         ("Cession des droits : durée", "Ex. 12 mois", "12 mois"),
    "cession.territoire":    ("Cession des droits : territoire", None, "France"),
    "cession.supports":      ("Cession des droits : supports", None,
                              "réseaux sociaux de la Marque, site internet et newsletter de la Marque"),
    "exclusivite":           ("Exclusivité", "Ex. « Aucune » ou « 3 mois sur les marques de bijoux concurrentes »", "Aucune"),
    "delai_paiement":        ("Délai de paiement", "Ex. 30 jours à réception de facture", "30 jours à réception de facture"),
}

PARTENARIAT = """# Contrat de partenariat Marque × Fitted

Modèle à faire valider par un avocat avant usage.

Fait le {{date}}.

## Entre les soussignés

**{{fitted.raison_sociale}}**, {{fitted.forme}}, immatriculée sous le numéro SIREN {{fitted.siren}}, dont le siège est situé {{fitted.adresse}}, représentée par {{fitted.representant}}, {{fitted.qualite}}, ci-après « **Fitted** » ;

**{{marque.nom}}**, immatriculée sous le numéro SIREN {{marque.siren}}, dont le siège est situé {{marque.adresse}}, site internet {{marque.site}}, représentée par {{marque.representant}}, ci-après « **la Marque** ».

## 1. Objet

Fitted exploite une plateforme qui met en relation des marques avec des créateurs de contenu dont l'audience a été vérifiée (micro-influenceurs). Par le présent contrat, la Marque confie à Fitted la recherche, la sélection et la coordination de créateurs pour des collaborations commerciales.

## 2. Formule et durée

- Formule retenue : {{formule}}.
- Le contrat prend effet le {{date_debut}} pour une durée de {{duree}}.
- À son terme, il se renouvelle par tacite reconduction pour la même durée, sauf résiliation dans les conditions de l'article 7.

## 3. Missions de Fitted

- proposer à la Marque des créateurs adaptés à son univers et à ses objectifs ;
- préparer avec la Marque le brief de chaque campagne et le transmettre aux créateurs ;
- organiser la signature, pour chaque collaboration, d'un contrat écrit entre la Marque, le créateur et Fitted, conforme à la loi n° 2023-451 du 9 juin 2023 ;
- suivre les publications et transmettre à la Marque un bilan de chaque campagne.

Fitted est tenue d'une obligation de moyens.

## 4. Conditions financières

- Budget de la campagne : {{montant}} € HT.
- Rémunération de Fitted : {{commission}} % du montant HT des collaborations conclues par son intermédiaire.
- Les factures sont payables à {{delai_paiement}}. Tout retard entraîne des pénalités au taux d'intérêt légal majoré de trois points et une indemnité forfaitaire de 40 € pour frais de recouvrement.

## 5. Obligations de la Marque

- fournir des informations exactes sur ses produits et services, et des briefs conformes à la loi ;
- ne jamais demander à un créateur de masquer le caractère commercial d'un contenu ;
- respecter les interdictions et restrictions de promotion prévues par la loi n° 2023-451 du 9 juin 2023 ;
- régler les sommes dues aux créateurs et à Fitted dans les délais convenus.

## 6. Confidentialité

Chaque partie garde confidentielles les informations reçues de l'autre (tarifs, données d'audience, stratégie, coordonnées des créateurs) pendant toute la durée du contrat et trois ans après sa fin. La Marque s'interdit de contracter directement avec un créateur présenté par Fitted, sans l'intermédiaire de Fitted, pendant douze mois après la présentation.

## 7. Résiliation

- Chaque partie peut résilier le contrat à tout moment par écrit, moyennant un préavis de {{preavis}}.
- En cas de manquement grave non corrigé quinze jours après une mise en demeure, l'autre partie peut résilier sans préavis.
- Les collaborations déjà signées restent dues et se poursuivent jusqu'à leur terme.

## 8. Données personnelles

Chaque partie traite les données personnelles échangées (coordonnées des créateurs, des contacts de la Marque) conformément au règlement (UE) 2016/679 (RGPD) et à la loi Informatique et Libertés, uniquement pour exécuter le présent contrat. Les données ne sont conservées que le temps nécessaire et les personnes concernées peuvent exercer leurs droits auprès de {{fitted.email}}.

## 9. Droit applicable et litiges

Le présent contrat est soumis au droit français. À défaut d'accord amiable, tout litige relève des tribunaux compétents du ressort du siège de Fitted.

## 10. Signature électronique

Les parties signent le présent contrat par signature électronique simple, au sens du règlement (UE) n° 910/2014 (eIDAS) et des articles 1366 et 1367 du Code civil. Elles reconnaissent que cette signature les engage comme une signature manuscrite.
"""

COLLABORATION = """# Contrat de collaboration commerciale

Modèle à faire valider par un avocat avant usage.

Contrat conclu par écrit en application de l'article 8 de la loi n° 2023-451 du 9 juin 2023 visant à encadrer l'influence commerciale. Fait le {{date}}.

## Entre les soussignés

**{{marque.nom}}**, immatriculée sous le numéro SIREN {{marque.siren}}, dont le siège est situé {{marque.adresse}}, représentée par {{marque.representant}}, ci-après « **l'Annonceur** » ;

**{{createur.nom}}**, créateur de contenu, compte {{createur.reseau}} @{{createur.handle}}, demeurant {{createur.adresse}}, ci-après « **le Créateur** » ;

**{{fitted.raison_sociale}}**, {{fitted.forme}}, immatriculée sous le numéro SIREN {{fitted.siren}}, dont le siège est situé {{fitted.adresse}}, représentée par {{fitted.representant}}, intervenant en qualité d'intermédiaire, ci-après « **Fitted** ».

## 1. Nature des missions

Le Créateur s'engage à réaliser et publier des contenus présentant les produits ou services de l'Annonceur : {{campagne.description}}.

## 2. Livrables

- Publications : {{livrables.posts}}
- Stories : {{livrables.stories}}
- Plateformes : {{plateformes}}
- Calendrier de publication : {{livrables.dates}}

Chaque contenu est soumis à l'Annonceur, via Fitted, avant publication. L'Annonceur dispose de 48 heures pour demander des modifications raisonnables ; passé ce délai, le contenu est réputé validé. Le Créateur garde sa liberté de ton et de création.

## 3. Rémunération

- Rémunération du Créateur : {{montant}} € HT.
- Avantages en nature : {{avantages}}.
- Rémunération de Fitted, intermédiaire : {{commission}} % du montant HT de la collaboration, à la charge de l'Annonceur.
- Paiement à {{delai_paiement}}, après publication des contenus.

## 4. Mention de la collaboration commerciale

Conformément à l'article 5 de la loi n° 2023-451 du 9 juin 2023, le Créateur indique de façon claire, lisible et identifiable, sur chaque contenu et pendant toute sa durée de visibilité, la mention « **Publicité** » ou « **Collaboration commerciale** ». Les images retouchées ou générées portent en plus la mention « Image retouchée » ou « Image virtuelle » lorsque la loi l'exige. Aucune partie ne peut demander que cette mention soit retirée, réduite ou masquée.

## 5. Droits et obligations des parties

- L'Annonceur fournit un brief clair, des informations exactes sur ses produits et, le cas échéant, les produits nécessaires à la mission.
- Le Créateur publie les contenus prévus aux dates convenues, ne présente que des informations exactes et n'achète ni abonnés ni interactions.
- Les parties s'interdisent toute promotion interdite ou restreinte par la loi n° 2023-451 du 9 juin 2023 (notamment actes à visée esthétique, abstention thérapeutique, produits de la nicotine, certains produits financiers et jeux d'argent).
- Fitted coordonne la collaboration, transmet les briefs et les validations, et suit les publications.

## 6. Propriété intellectuelle et cession de droits

Le Créateur reste l'auteur des contenus. Sous réserve du paiement complet de sa rémunération, il cède à l'Annonceur, à titre non exclusif, les droits de reproduction et de représentation des contenus réalisés dans le cadre de ce contrat :

- durée : {{cession.duree}} à compter de la première publication ;
- territoire : {{cession.territoire}} ;
- supports : {{cession.supports}}.

Toute autre utilisation, notamment en publicité payante sponsorisée ou sur un autre support, fait l'objet d'un accord écrit et d'une rémunération complémentaire. Le Créateur garantit l'Annonceur contre tout recours de tiers sur les éléments qu'il a lui-même intégrés aux contenus.

## 7. Exclusivité

{{exclusivite}}.

## 8. Responsabilité solidaire

Conformément à l'article 8 de la loi n° 2023-451 du 9 juin 2023, l'Annonceur, son mandataire le cas échéant, et le Créateur sont solidairement responsables des dommages causés aux tiers dans l'exécution du présent contrat d'influence commerciale.

## 9. Résiliation

En cas de manquement grave d'une partie non corrigé huit jours après une mise en demeure écrite, les autres parties peuvent résilier le contrat. Les contenus déjà publiés et validés restent dus.

## 10. Confidentialité et données personnelles

Les conditions financières du présent contrat sont confidentielles. Les données personnelles échangées sont traitées conformément au RGPD, uniquement pour exécuter le contrat.

## 11. Droit applicable et litiges

Le présent contrat est soumis au droit français, y compris lorsque l'une des parties est établie hors de France, dès lors que les contenus visent le public français. À défaut d'accord amiable, tout litige relève des tribunaux français compétents.

## 12. Signature électronique

Les parties signent le présent contrat par signature électronique simple, au sens du règlement (UE) n° 910/2014 (eIDAS) et des articles 1366 et 1367 du Code civil. Elles reconnaissent que cette signature les engage comme une signature manuscrite.
"""

CHARTE = """# Charte d'inscription Créateur Fitted

Modèle à faire valider par un avocat avant usage.

Fait le {{date}}, entre **{{fitted.raison_sociale}}** (ci-après « **Fitted** ») et **{{createur.nom}}**, compte {{createur.reseau}} @{{createur.handle}}, email {{createur.email}} (ci-après « **le Créateur** »).

## 1. Objet

Le Créateur rejoint le réseau de créateurs vérifiés de Fitted. Fitted peut lui proposer des collaborations commerciales rémunérées avec des marques. Le Créateur reste libre d'accepter ou de refuser chaque proposition.

## 2. Inscription gratuite

L'inscription est gratuite et sans durée minimale. Chaque collaboration acceptée fait l'objet d'un contrat écrit distinct entre la marque, le Créateur et Fitted, qui précise les livrables, la rémunération et les droits cédés.

## 3. Engagements du Créateur

- donner des informations exactes sur son identité et ses statistiques d'audience, et ne jamais acheter d'abonnés ni d'interactions ;
- indiquer clairement « **Publicité** » ou « **Collaboration commerciale** » sur chaque contenu réalisé dans le cadre d'une collaboration, conformément à la loi n° 2023-451 du 9 juin 2023 ;
- refuser toute promotion interdite par cette loi ;
- respecter les délais convenus et prévenir Fitted de toute difficulté ;
- garder confidentielles les conditions financières des collaborations.

## 4. Engagements de Fitted

- ne proposer que des marques identifiées et des collaborations rémunérées ou clairement décrites ;
- transmettre des briefs complets et un contrat écrit pour chaque collaboration ;
- traiter les données du Créateur conformément au RGPD, uniquement pour gérer son inscription et ses collaborations. Le Créateur peut demander à tout moment l'accès à ses données, leur rectification ou leur suppression.

## 5. Fin de l'inscription

Le Créateur peut quitter le réseau à tout moment par simple email. Les collaborations déjà signées se poursuivent jusqu'à leur terme.

## 6. Droit applicable

La présente charte est soumise au droit français.

## 7. Signature électronique

Le Créateur signe la présente charte par signature électronique simple, au sens du règlement (UE) n° 910/2014 (eIDAS) et des articles 1366 et 1367 du Code civil, et reconnaît que cette signature l'engage comme une signature manuscrite.
"""

DEFAULTS = [
    dict(slug="partenariat-marque", kind="marque", titre="Contrat de partenariat Marque × Fitted",
         description="Mandat ou abonnement entre une marque et Fitted : commission, montant, durée, résiliation, confidentialité, RGPD.",
         body=PARTENARIAT, signers=["fitted", "marque"]),
    dict(slug="collaboration-createur", kind="tripartite", titre="Contrat de collaboration commerciale Créateur",
         description="Tripartite marque, créateur et Fitted. Contrat écrit obligatoire au-delà de 1 000 € HT (loi du 9 juin 2023).",
         body=COLLABORATION, signers=["marque", "createur", "fitted"]),
    dict(slug="charte-createur", kind="createur", titre="Charte d'inscription Créateur Fitted",
         description="Engagement simple du créateur envers Fitted. Une fois signée, le créateur passe « Inscrit ».",
         body=CHARTE, signers=["createur"]),
]
