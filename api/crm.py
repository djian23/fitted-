"""Ce que marques et créateurs ont en commun côté CRM."""
import re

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
                     "montant_estime", "commission_pct", "probabilite", "signature_prevue", "motif_perte",
                     "whatsapp", "youtube_url", "pinterest_url", "contact_url", "raison_sociale", "siren", "siret",
                     "adresse_siege", "dirigeant"],
        "sorts": {"score": "score DESC, created_at DESC", "recent": "created_at DESC", "nom": "lower(nom)",
                  "followers": "instagram_followers DESC NULLS LAST", "domaine": "secteur NULLS LAST, score DESC"},
        "export": ["nom", "secteur", "status", "score", "domaine", "email_contact", "email_decideur", "prenom_decideur",
                   "nom_decideur", "telephone", "instagram_handle", "instagram_followers", "linkedin_url", "categorie", "ville",
                   "adresse", "code_postal", "note_google", "avis_google", "google_maps_url", "est_ecommerce", "plateforme", "a_pub_meta",
                   "nb_pubs_meta", "tiktok_handle", "facebook_url", "contact_url", "siren", "code_naf", "date_creation", "effectif",
                   "raison_sociale", "siret", "adresse_siege", "dirigeant", "whatsapp", "whatsapp_source", "youtube_url",
                   "pinterest_url", "instagram_engagement", "instagram_dernier_post_at",
                   "chiffre_affaires", "annee_ca", "description", "montant_estime", "commission_pct", "probabilite",
                   "signature_prevue", "motif_perte", "source", "created_at"],
    },
    "creator": {
        "table": "creators", "col": "creator_id", "domain": "niche", "label": "COALESCE(instagram_handle, tiktok_handle)",
        "email": "email",
        "statuses": ["discovered", "qualified", "contacted", "replied", "registered", "lost"],
        "search": ["instagram_handle", "tiktok_handle", "nom", "email", "bio", "ville"],
        "editable": ["nom", "niche", "ville", "email", "telephone", "website", "status", "followers", "tiktok_handle", "youtube_url",
                     "motif_perte", "whatsapp", "tiktok_followers", "tiktok_engagement", "tiktok_avg_views"],
        # tri : un créateur TikTok seul est classé sur son pseudo et ses chiffres TikTok
        "sorts": {"score": "score DESC, created_at DESC", "recent": "created_at DESC",
                  "nom": "lower(COALESCE(instagram_handle, tiktok_handle))",
                  "followers": "GREATEST(followers, tiktok_followers) DESC NULLS LAST",
                  "engagement": "GREATEST(engagement_rate, tiktok_engagement) DESC NULLS LAST",
                  "domaine": "niche NULLS LAST, score DESC"},
        "export": ["instagram_handle", "nom", "niche", "status", "score", "followers", "engagement_rate", "avg_views",
                   "avg_likes", "avg_comments", "partenariats_count", "marques_partenaires", "email", "telephone", "website",
                   "tiktok_handle", "youtube_url", "liens", "posts_par_semaine", "part_reels", "dernier_post_at", "hashtags",
                   "whatsapp", "whatsapp_source", "tiktok_url", "tiktok_followers", "tiktok_engagement", "tiktok_avg_views",
                   "tiktok_videos", "tiktok_last_post_at",
                   "categorie", "ville", "pays", "bio", "source", "created_at"],
    },
}

# Probabilité de signature par défaut selon l'étape (quand elle n'est pas saisie sur la fiche)
STAGE_PROBA = {"discovered": 0, "qualified": 0, "contacted": 5, "replied": 20, "meeting": 50, "signed": 100, "lost": 0}
PROBA_SQL = ("COALESCE(probabilite, CASE status WHEN 'contacted' THEN 5 WHEN 'replied' THEN 20 "
             "WHEN 'meeting' THEN 50 WHEN 'signed' THEN 100 ELSE 0 END)")

CLOSED = ("replied", "meeting", "signed", "registered", "lost")
STATUS_FR = {"discovered": "Découvert", "qualified": "Qualifié", "contacted": "Contacté", "replied": "Répondu",
             "meeting": "RDV", "signed": "Signé", "registered": "Inscrit", "lost": "Perdu"}


def creator_label(p: dict | None) -> str:
    """Compte principal d'un créateur : « @lea » (Instagram) ou « @lea · TikTok » (créateur TikTok sans Instagram).
    Copie : worker/database.py (creator_label) et dashboard/src/lib/tiktok.js (creatorLabel)."""
    p = p or {}
    if p.get("instagram_handle"):
        return f"@{p['instagram_handle']}"
    if p.get("tiktok_handle"):
        return f"@{p['tiktok_handle']} · TikTok"
    return "le créateur"


def prospect_name(kind: str, p: dict | None) -> str:
    return ((p or {}).get("nom") or "la marque") if kind == "brand" else creator_label(p)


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


def phone_e164(raw) -> str | None:
    """Même règle que le robot (worker/textutils.py, phone_e164) : « 06 12 34 56 78 » → « +33612345678 »."""
    s = str(raw or "").strip()
    if not s:
        return None
    s = re.sub(r"\(0\)", "", s)
    plus = s.startswith("+")
    digits = re.sub(r"\D", "", s)
    if not plus and digits.startswith("00"):
        digits, plus = digits[2:], True
    if not plus:
        if len(digits) == 10 and digits.startswith("0"):
            digits = "33" + digits[1:]
        elif not (len(digits) == 11 and digits.startswith("33")) and len(digits) < 10:
            return None
    if digits.startswith("330") and len(digits) == 12:
        digits = "33" + digits[3:]
    if not 8 <= len(digits) <= 15 or digits.startswith("0") or (digits.startswith("33") and len(digits) != 11):
        return None
    return "+" + digits


def mark_manual(kind: str, pid, fields) -> None:
    """Ces champs ont été saisis à la main : le robot ne les remplacera plus (colonne champs_manuels)."""
    fields = [f for f in fields if f != "status"]
    if fields:
        execute(f"UPDATE {KINDS[kind]['table']} SET champs_manuels = ARRAY(SELECT DISTINCT unnest(champs_manuels || %s::text[])) "
                "WHERE id = %s", [list(fields), str(pid)])
