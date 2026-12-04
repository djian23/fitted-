"""Ce que marques et créateurs ont en commun côté CRM."""
from fastapi import HTTPException

from db import execute, fetchone

KINDS = {
    "brand": {
        "table": "brands", "col": "brand_id", "domain": "secteur", "label": "nom",
        "email": "COALESCE(email_decideur, email_contact)",
        "statuses": ["discovered", "qualified", "contacted", "replied", "meeting", "signed", "lost"],
        "search": ["nom", "domaine", "instagram_handle", "email_contact", "ville"],
        "editable": ["nom", "domaine", "secteur", "ville", "email_contact", "email_decideur", "prenom_decideur",
                     "nom_decideur", "telephone", "instagram_handle", "linkedin_url", "categorie", "adresse", "status",
                     "tiktok_handle", "facebook_url", "description", "code_postal",
                     "montant_estime", "commission_pct", "probabilite", "signature_prevue", "motif_perte"],
        "sorts": {"score": "score DESC, created_at DESC", "recent": "created_at DESC", "nom": "lower(nom)",
                  "followers": "instagram_followers DESC NULLS LAST", "domaine": "secteur NULLS LAST, score DESC"},
        "export": ["nom", "secteur", "status", "score", "domaine", "email_contact", "email_decideur", "prenom_decideur",
                   "nom_decideur", "telephone", "instagram_handle", "instagram_followers", "linkedin_url", "categorie", "ville",
                   "adresse", "code_postal", "note_google", "avis_google", "google_maps_url", "est_ecommerce", "plateforme", "a_pub_meta",
                   "nb_pubs_meta", "tiktok_handle", "facebook_url", "contact_url", "siren", "code_naf", "date_creation", "effectif",
                   "chiffre_affaires", "annee_ca", "description", "montant_estime", "commission_pct", "probabilite",
                   "signature_prevue", "motif_perte", "source", "created_at"],
    },
    "creator": {
        "table": "creators", "col": "creator_id", "domain": "niche", "label": "instagram_handle",
        "email": "email",
        "statuses": ["discovered", "qualified", "contacted", "replied", "registered", "lost"],
        "search": ["instagram_handle", "nom", "email", "bio", "ville"],
        "editable": ["nom", "niche", "ville", "email", "telephone", "website", "status", "followers", "tiktok_handle", "youtube_url",
                     "motif_perte"],
        "sorts": {"score": "score DESC, created_at DESC", "recent": "created_at DESC", "nom": "instagram_handle",
                  "followers": "followers DESC NULLS LAST", "engagement": "engagement_rate DESC NULLS LAST",
                  "domaine": "niche NULLS LAST, score DESC"},
        "export": ["instagram_handle", "nom", "niche", "status", "score", "followers", "engagement_rate", "avg_views",
                   "avg_likes", "avg_comments", "partenariats_count", "marques_partenaires", "email", "telephone", "website",
                   "tiktok_handle", "youtube_url", "liens", "posts_par_semaine", "part_reels", "dernier_post_at", "hashtags",
                   "categorie", "ville", "pays", "bio", "created_at"],
    },
}

# Probabilité de signature par défaut selon l'étape (quand elle n'est pas saisie sur la fiche)
STAGE_PROBA = {"discovered": 0, "qualified": 0, "contacted": 5, "replied": 20, "meeting": 50, "signed": 100, "lost": 0}
PROBA_SQL = ("COALESCE(probabilite, CASE status WHEN 'contacted' THEN 5 WHEN 'replied' THEN 20 "
             "WHEN 'meeting' THEN 50 WHEN 'signed' THEN 100 ELSE 0 END)")

CLOSED = ("replied", "meeting", "signed", "registered", "lost")
STATUS_FR = {"discovered": "Découvert", "qualified": "Qualifié", "contacted": "Contacté", "replied": "Répondu",
             "meeting": "RDV", "signed": "Signé", "registered": "Inscrit", "lost": "Perdu"}


def kind_of(kind: str) -> dict:
    if kind not in KINDS:
        raise HTTPException(400, "Type de prospect inconnu")
    return KINDS[kind]


def get_prospect(kind: str, pid) -> dict:
    row = fetchone(f"SELECT * FROM {kind_of(kind)['table']} WHERE id = %s", [str(pid)])
    if not row:
        raise HTTPException(404, "Prospect introuvable")
    return row


def log(kind: str, pid, type_: str, body: str):
    execute(f"INSERT INTO activities ({KINDS[kind]['col']}, type, body) VALUES (%s, %s, %s)", [str(pid), type_, body])


def set_status(kind: str, pid, old: str, new: str):
    """Change le statut, journalise, et arrête les relances si le prospect n'est plus à relancer."""
    k = KINDS[kind]
    if new not in k["statuses"]:
        raise HTTPException(400, f"Statut invalide : {new}")
    if new == old:
        return
    execute(f"UPDATE {k['table']} SET status = %s WHERE id = %s", [new, str(pid)])
    log(kind, pid, "status", f"Statut : {STATUS_FR.get(old, old)} → {STATUS_FR.get(new, new)}")
    if new in CLOSED:
        execute(f"UPDATE prospect_sequences SET status = 'stopped' WHERE {k['col']} = %s AND status = 'active'", [str(pid)])
