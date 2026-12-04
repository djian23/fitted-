"""Formulaires fournis par défaut : qualification marque, inscription créateur, brief de campagne.
Insérés une fois (slug), puis modifiables dans le CRM. Marques : vouvoiement ; créateurs : tutoiement."""


def opt(value, label, points=0, **extra):
    return {"value": value, "label": label, "points": points, **extra}


def q(id_, type_, label, **kw):
    return {"id": id_, "type": type_, "label": label, "required": kw.pop("required", False), **kw}


CONSENT_BRAND = ("J'accepte que Fitted utilise ces réponses pour étudier mon projet et me recontacter. "
                 "Je peux m'y opposer à tout moment.")
CONSENT_CREATOR = ("J'accepte que Fitted garde ces informations pour me proposer des collaborations avec des marques. "
                   "Je peux demander leur suppression à tout moment.")

QUALIFICATION_MARQUE = {
    "slug": "qualification-marque",
    "public_slug": "marques",
    "target": "brand",
    "titre": "Qualification marque",
    "intro": "2 minutes pour nous dire ce que vous cherchez. Nous revenons vers vous avec des profils adaptés.",
    "is_default": True,
    "settings": {
        "seuil": 60, "public": True, "alerte": "score", "tache": "Rappeler sous 24 h", "rendez_vous": "",
        "fin": "Merci, c'est bien reçu. Nous étudions vos réponses et revenons vers vous très vite avec des profils "
               "de créateurs adaptés à votre projet.",
    },
    "questions": [
        q("objectif", "single", "Quel est votre objectif principal ?", required=True, groupe="objectif", options=[
            opt("notoriete", "Faire connaître la marque", 2), opt("ventes", "Vendre davantage", 3),
            opt("lancement", "Lancer un produit ou une collection", 3),
            opt("contenus_pubs", "Avoir des contenus pour nos publicités", 3)]),
        q("produit", "text", "Quel produit ou service voulez-vous mettre en avant ?", groupe="objectif",
          placeholder="Ex. notre nouvelle gamme de soins", points=1),
        q("budget", "range", "Quel budget envisagez-vous par campagne ?", required=True, map="montant_estime",
          help="Une fourchette suffit : elle nous aide à proposer le bon nombre de profils.", options=[
              opt("lt1k", "Moins de 1 000 €", 0, min=0, max=1000), opt("1-3k", "1 000 à 3 000 €", 2, min=1000, max=3000),
              opt("3-8k", "3 000 à 8 000 €", 4, min=3000, max=8000), opt("8-20k", "8 000 à 20 000 €", 5, min=8000, max=20000),
              opt("gt20k", "Plus de 20 000 €", 5, min=20000, max=None), opt("nsp", "Je ne sais pas encore", 1)]),
        q("delai", "single", "Quand aimeriez-vous lancer la campagne ?", required=True, map="signature_prevue", options=[
            opt("mois", "Ce mois-ci", 5, days=15), opt("3mois", "Dans les 3 mois", 3, days=60),
            opt("plus_tard", "Plus tard dans l'année", 1, days=150), opt("aucune", "Pas de date prévue", 0)]),
        q("nb_createurs", "single", "Avec combien de créateurs souhaitez-vous travailler ?", required=True, options=[
            opt("1-2", "1 ou 2", 1), opt("3-5", "3 à 5", 3), opt("6-10", "6 à 10", 4), opt("10+", "Plus de 10", 4)]),
        q("experience", "single", "Avez-vous déjà travaillé avec des influenceurs ?", required=True, options=[
            opt("regulier", "Oui, régulièrement", 2), opt("une_fois", "Oui, une ou deux fois", 2),
            opt("jamais", "Non, jamais", 1)]),
        q("plateformes", "multiple", "Sur quelles plateformes ?", required=True, cap=2, options=[
            opt("instagram", "Instagram", 1), opt("tiktok", "TikTok", 1), opt("youtube", "YouTube", 1),
            opt("pinterest", "Pinterest", 1), opt("nsp", "À définir ensemble", 0)]),
        q("role", "single", "Quel est votre rôle ?", required=True, map="contact_role", options=[
            opt("dirigeant", "Fondateur ou dirigeant", 3), opt("marketing", "Marketing ou communication", 2),
            opt("autre", "Autre", 1)]),
        q("marque", "text", "Nom de la marque", required=True, map="nom", groupe="coordonnees"),
        q("contact_nom", "text", "Votre prénom et votre nom", required=True, map="contact_nom", groupe="coordonnees",
          placeholder="Camille Martin"),
        q("email", "email", "Votre email professionnel", required=True, map="email_decideur", groupe="coordonnees"),
        q("telephone", "phone", "Votre téléphone", map="telephone", groupe="coordonnees"),
        q("site", "url", "Le site de la marque", map="domaine", groupe="coordonnees", placeholder="marque.fr"),
        q("contact_pref", "single", "Comment préférez-vous échanger ?", required=True, map="contact_pref", groupe="rappel",
          options=[opt("appel", "Un appel", 0), opt("visio", "Une visio", 0), opt("email", "Par email", 0)]),
        q("creneau", "text", "Un créneau qui vous arrange ?", map="creneau", groupe="rappel",
          placeholder="Ex. mardi matin, ou après 17 h"),
        q("consentement", "consent", CONSENT_BRAND, required=True, groupe="rappel"),
    ],
}

INSCRIPTION_CREATEUR = {
    "slug": "inscription-createur",
    "public_slug": "createurs",
    "target": "creator",
    "titre": "Inscription créateur",
    "intro": "Quelques questions pour te proposer des collaborations qui collent à ton contenu. Ça prend 2 minutes.",
    "is_default": True,
    "settings": {
        "seuil": 60, "public": True, "alerte": "score", "tache": "Rappeler sous 24 h", "rendez_vous": "",
        "fin": "Merci, ton profil est bien reçu. On revient vers toi dès qu'une marque correspond à ton univers.",
    },
    "questions": [
        q("instagram", "text", "Ton compte Instagram", required=True, map="instagram_handle", groupe="reseaux",
          placeholder="@toncompte"),
        q("abonnes", "number", "Combien d'abonnés sur Instagram ?", required=True, map="followers", groupe="reseaux",
          bands=[{"min": 5000, "max": 100000, "points": 5}, {"min": 2000, "max": 250000, "points": 2}]),
        q("tiktok", "text", "Ton compte TikTok (si tu en as un)", map="tiktok_handle", groupe="reseaux", points=1),
        q("youtube", "url", "Ta chaîne YouTube (si tu en as une)", map="youtube_url", groupe="reseaux"),
        q("niche", "single", "Ton univers principal", required=True, map="niche", options=[
            opt("mode", "Mode", 2), opt("beaute", "Beauté", 2), opt("bijoux", "Bijoux", 2), opt("lifestyle", "Lifestyle", 2),
            opt("food", "Food", 2), opt("sport", "Sport", 2), opt("maison", "Maison et déco", 2),
            opt("bienetre", "Bien-être", 2), opt("autre", "Autre", 1)]),
        q("ville", "text", "Ta ville", required=True, map="ville", placeholder="Lyon"),
        q("contenus", "multiple", "Quels contenus aimes-tu créer ?", required=True, cap=3, options=[
            opt("reels", "Reels et vidéos courtes", 1), opt("photos", "Photos", 1), opt("stories", "Stories", 1),
            opt("tutos", "Tutos et conseils", 1), opt("ugc", "Vidéos pour les pubs des marques (UGC)", 1)]),
        q("tarif", "range", "Ton tarif indicatif pour un Reel", help="Juste un ordre d'idée : rien n'est figé.", options=[
            opt("lt150", "Moins de 150 €", 2, min=0, max=150), opt("150-400", "150 à 400 €", 2, min=150, max=400),
            opt("400-800", "400 à 800 €", 1, min=400, max=800), opt("gt800", "Plus de 800 €", 1, min=800, max=None),
            opt("nsp", "Je ne sais pas encore", 1)]),
        q("dispo", "single", "Tu es disponible…", required=True, options=[
            opt("maintenant", "Dès maintenant", 3), opt("mois", "Dans le mois", 2), opt("plus_tard", "Plus tard", 0)]),
        q("nom", "text", "Ton prénom et ton nom", required=True, map="nom", groupe="coordonnees"),
        q("email", "email", "Ton email", required=True, map="email", groupe="coordonnees"),
        q("kit_media", "url", "Le lien de ton kit média (si tu en as un)", map="website", groupe="coordonnees", points=2),
        q("consentement", "consent", CONSENT_CREATOR, required=True, groupe="coordonnees"),
    ],
}

BRIEF_CAMPAGNE = {
    "slug": "brief-campagne",
    "public_slug": None,
    "target": "brand",
    "titre": "Brief de campagne",
    "intro": "Pour préparer votre campagne : quelques informations sur le produit, les messages et le calendrier.",
    "is_default": False,
    "settings": {
        "seuil": None, "public": False, "alerte": "toujours", "tache": "Lire le brief de campagne", "rendez_vous": "",
        "fin": "Merci, votre brief est bien reçu. Nous préparons la sélection de créateurs et revenons vers vous rapidement.",
    },
    "questions": [
        q("produit", "textarea", "Quel produit ou service mettre en avant ?", required=True,
          placeholder="Nom, prix, ce qui le rend différent"),
        q("messages", "textarea", "Les messages clés à faire passer", required=True,
          help="Deux ou trois idées suffisent : les créateurs les diront avec leurs mots."),
        q("lancement", "date", "Date de début de la campagne", required=True, groupe="dates"),
        q("fin", "date", "Date de fin (si elle est connue)", groupe="dates"),
        q("livrables", "multiple", "Les contenus attendus", required=True, options=[
            opt("reels", "Reels"), opt("stories", "Stories"), opt("posts", "Publications photo"), opt("tiktok", "Vidéos TikTok"),
            opt("ugc", "Vidéos pour vos publicités (UGC)")]),
        q("nb_createurs", "number", "Nombre de créateurs souhaités"),
        q("budget", "range", "Budget de la campagne", required=True, map="montant_estime", options=[
            opt("lt1k", "Moins de 1 000 €", min=0, max=1000), opt("1-3k", "1 000 à 3 000 €", min=1000, max=3000),
            opt("3-8k", "3 000 à 8 000 €", min=3000, max=8000), opt("8-20k", "8 000 à 20 000 €", min=8000, max=20000),
            opt("gt20k", "Plus de 20 000 €", min=20000, max=None)]),
        q("eviter", "textarea", "Ce qu'il faut éviter (mots, concurrents, sujets)"),
        q("references", "url", "Un exemple de contenu que vous aimez"),
    ],
}

DEFAULTS = [QUALIFICATION_MARQUE, INSCRIPTION_CREATEUR, BRIEF_CAMPAGNE]
