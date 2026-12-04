"""Matching marque ↔ créateur : même domaine obligatoire, puis ville, engagement, expérience, joignabilité."""
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import creator_label, get_prospect, log
from db import execute, fetchall, fetchone

router = APIRouter()
STATUSES = ("proposed", "accepted", "declined", "live", "done")


class MatchCreate(BaseModel):
    brand_id: UUID
    creator_id: UUID
    note: Optional[str] = Field(None, max_length=2000)


class MatchUpdate(BaseModel):
    status: Optional[Literal["proposed", "accepted", "declined", "live", "done"]] = None
    note: Optional[str] = Field(None, max_length=2000)


def match_score(brand: dict, creator: dict) -> tuple[int, list[str]]:
    """Score sur 100 et raisons lisibles."""
    score, why = 0, []
    if brand.get("secteur") and brand["secteur"] == creator.get("niche"):
        score += 40; why.append("Même domaine")
    bv, cv = (brand.get("ville") or "").strip().lower(), (creator.get("ville") or "").strip().lower()
    if bv and bv == cv:
        score += 15; why.append(f"Même ville ({brand['ville']})")
    # Engagement : Instagram (par abonné, 5 % = 20 points) ou TikTok (par vue, 12 % = 20 points), le meilleur des deux
    eng, tt = float(creator.get("engagement_rate") or 0), float(creator.get("tiktok_engagement") or 0)
    pts_ig = min(20, round(eng / 5 * 20)) if eng >= 1 else 0
    pts_tt = min(20, round(tt / 12 * 20)) if tt >= 2 else 0
    if pts_ig or pts_tt:
        score += max(pts_ig, pts_tt)
        why.append((f"Engagement {eng:.1f} %" if pts_ig >= pts_tt else f"Engagement TikTok {tt:.1f} %").replace(".", ","))
    if (creator.get("partenariats_count") or 0) > 0:
        score += 10; why.append("A déjà fait des partenariats")
    handle = (brand.get("instagram_handle") or "").lower()
    if handle and handle in [m.lower() for m in (creator.get("marques_partenaires") or [])]:
        score += 10; why.append("A déjà cité la marque")
    if creator.get("email"):
        score += 5; why.append("Joignable par email")
    if max(creator.get("avg_views") or 0, creator.get("tiktok_avg_views") or 0) >= 5000:
        score += 5; why.append("Bonne audience vidéo")
    if creator.get("status") == "registered":
        score += 5; why.append("Déjà inscrit sur Fitted")
    return min(score, 100), why


# Libellé inséré tel quel dans « créateur de contenu … », « Un créateur … pour X » et « une marque … ».
# Mêmes identifiants que worker/domains.py.
DOMAIN_FR = {
    # Mode & accessoires
    "mode": "mode", "modehomme": "mode homme", "chaussures": "chaussures & sneakers", "maroquinerie": "maroquinerie",
    "lingerie": "lingerie", "lunettes": "lunettes & optique", "bijoux": "bijoux", "montres": "montres",
    "secondemain": "seconde main", "luxe": "luxe",
    # Beauté & bien-être
    "beaute": "beauté", "parfums": "parfum", "coiffure": "coiffure", "ongles": "ongles & esthétique",
    "bienetre": "bien-être", "yoga": "yoga & méditation", "nutrition": "nutrition", "spa": "spa & massages",
    # Santé & médical
    "pharmacie": "parapharmacie", "dentaire": "santé dentaire", "audition": "audition", "kine": "kiné & ostéo",
    "cliniques": "santé", "materielmedical": "matériel médical", "santementale": "santé mentale",
    # Alimentation & restauration
    "food": "food", "restaurants": "restauration", "boulangerie": "boulangerie-pâtisserie", "epicerie": "épicerie fine",
    "cafe": "café & thé", "vins": "vins & spiritueux", "bio": "bio & végétal", "traiteur": "food & traiteur",
    # Maison & quotidien
    "lifestyle": "lifestyle", "maison": "maison & déco", "mobilier": "mobilier", "jardin": "jardin & plantes",
    "bricolage": "bricolage", "cuisine": "cuisine & arts de la table", "electromenager": "électroménager",
    # Famille & animaux
    "famille": "famille", "bebe": "bébé & puériculture", "jouets": "jouets & jeux", "animaux": "animaux",
    # Sport & loisirs
    "sport": "sport", "fitness": "fitness", "outdoor": "outdoor & rando", "velo": "vélo", "glisse": "sports de glisse",
    "jeuxvideo": "jeux vidéo", "livres": "livres & culture", "musique": "musique", "photo": "photo & vidéo",
    "loisirscreatifs": "loisirs créatifs",
    # Voyage & sorties
    "voyage": "voyage", "hotels": "hôtellerie", "evenementiel": "événementiel", "mariage": "mariage",
    # Tech & services
    "tech": "tech", "applications": "applis & logiciels", "ecommerce": "e-commerce", "immobilier": "immobilier",
    "auto": "auto & moto", "finance": "finance & assurance", "formation": "formation", "emploi": "emploi & RH",
    "b2b": "B2B",
    # Engagé & local
    "ecologie": "écoresponsable", "associations": "solidaire", "artisans": "fait main",
}


def _n(v) -> str:
    return f"{int(v):,}".replace(",", " ")


def pitch(brand: dict, creator: dict) -> dict:
    """Quoi dire à chacun : deux messages prêts à envoyer, rédigés à partir des deux fiches.
    L'argument, le format conseillé et le moment à préparer dépendent du groupe du domaine (rapport commercial, § 7).
    Textes neutres en genre (« ce profil », « la marque ») ; aucun chiffre qui ne vienne pas des fiches."""
    from datetime import date

    slug = brand.get("secteur") or creator.get("niche") or ""
    dom = DOMAIN_FR.get(slug, slug)
    groupes = {
        "mode": "mode modehomme chaussures maroquinerie lingerie lunettes bijoux montres secondemain luxe",
        "beaute": "beaute parfums coiffure ongles bienetre yoga nutrition spa",
        "sante": "pharmacie dentaire audition kine cliniques materielmedical santementale",
        "food": "food restaurants boulangerie epicerie cafe vins bio traiteur",
        "maison": "lifestyle maison mobilier jardin bricolage cuisine electromenager",
        "famille": "famille bebe jouets animaux",
        "loisirs": "sport fitness outdoor velo glisse jeuxvideo livres musique photo loisirscreatifs",
        "voyage": "voyage hotels evenementiel mariage",
        "services": "tech applications ecommerce immobilier auto finance formation emploi b2b",
        "engage": "ecologie associations artisans",
    }
    groupe = next((g for g, slugs in groupes.items() if slug in slugs.split()), "")
    # (argument pour la marque, format conseillé, [(mois de début, moment à préparer)])
    conseils = {
        "mode": ("Ses contenus portés peuvent servir à la fois sur Instagram, sur vos fiches produit et en publicité.",
                 "un Reel d'essayage et quelques stories avec la taille portée",
                 [(1, "les soldes et les collections de printemps"), (3, "la fête des mères et les beaux jours"),
                  (6, "les soldes d'été"), (8, "la rentrée et l'automne-hiver"), (10, "le Black Friday et les cadeaux de fin d'année")]),
        "beaute": ("Un test détaillé (texture, routine, avis sincère) rassure avant l'achat.",
                   "un Reel de routine et une story de questions-réponses",
                   [(1, "les bonnes résolutions"), (3, "le solaire et la fête des mères"), (5, "l'été"),
                    (9, "la rentrée"), (10, "les coffrets de fin d'année")]),
        "sante": ("Ses contenus restent pédagogiques, sans promesse de résultat, et sont relus avant publication.",
                  "un Reel pédagogique « comment bien utiliser… » avec la mention « Collaboration commerciale »",
                  [(1, "les bonnes résolutions"), (5, "le solaire et les allergies"), (9, "la prévention de l'hiver")]),
        "food": ("Une dégustation filmée, avec un code, permet de suivre ce que la collaboration apporte.",
                 "un Reel de dégustation ou de recette et un code partagé en story",
                 [(2, "la Saint-Valentin et la Chandeleur"), (3, "Pâques"), (5, "les terrasses et la fête des pères"),
                  (9, "la rentrée"), (10, "les fêtes de fin d'année")]),
        "maison": ("Ses contenus montrent vos produits dans un vrai intérieur et restent utiles longtemps.",
                   "un Reel avant-après ou une visite de son intérieur",
                   [(1, "le rangement et les soldes"), (3, "le jardin et les travaux de printemps"),
                    (8, "la rentrée et les déménagements"), (10, "la déco de Noël")]),
        "famille": ("Un test sur plusieurs semaines rassure les parents comme les propriétaires d'animaux.",
                    "un format « un mois avec… » raconté en stories",
                    [(1, "les listes de naissance"), (4, "la fête des mères et les beaux jours"),
                     (7, "la rentrée scolaire"), (9, "les cadeaux de Noël")]),
        "loisirs": ("Un test en conditions réelles, dans sa pratique, parle plus qu'une fiche produit.",
                    "un Reel en situation (entraînement, sortie, session) puis un retour après quelques semaines",
                    [(1, "les bonnes résolutions"), (3, "la saison des courses et des sorties"), (6, "l'été"),
                     (9, "la rentrée"), (10, "Noël")]),
        "voyage": ("Un séjour raconté, avec un lien de réservation directe, aide à remplir les périodes creuses.",
                   "des Reels « week-end à… » et des stories pendant le séjour",
                   [(1, "les réservations d'été"), (3, "les ponts de mai"), (9, "l'arrière-saison"), (10, "les fêtes et le ski")]),
        "services": ("Une démonstration filmée explique le produit mieux qu'une page de présentation, et un code ou un lien suivi mesure le résultat.",
                     "un Reel de démonstration ou un format « je teste pendant 30 jours »",
                     [(1, "les bonnes résolutions"), (9, "la rentrée"), (11, "le Black Friday et Noël")]),
        "engage": ("Ses contenus racontent votre démarche et vos coulisses, sans gros budget publicitaire.",
                   "une visite des coulisses en Reel et une story qui renvoie vers le site de la marque",
                   [(3, "les beaux jours et les marchés"), (11, "les cadeaux et les dons de fin d'année")]),
        # Domaines encadrés hors du groupe Santé
        "nutrition": ("Ses contenus restent sur l'usage et la routine, sans allégation de santé non autorisée, et sont relus avant publication.",
                      "un Reel « dans ma routine » avec les mentions obligatoires",
                      [(1, "les bonnes résolutions"), (9, "la rentrée")]),
        "vins": ("Son audience est majeure et ses contenus restent informatifs (origine, savoir-faire), comme l'exige la loi Evin.",
                 "une visite du domaine ou de la cave, centrée sur le savoir-faire",
                 [(9, "les vendanges"), (11, "la fin d'année")]),
        "finance": ("Ses contenus restent pédagogiques, sans promesse de rendement, avec les mentions obligatoires.",
                    "un Reel pédagogique « comment fonctionne… »",
                    [(1, "les bonnes résolutions"), (9, "la rentrée")]),
    }
    encadre = groupe == "sante" or slug in ("nutrition", "vins", "finance")
    argument, fmt, moments = conseils.get(slug) or conseils.get(groupe) or (
        "Ses contenus peuvent servir sur Instagram comme sur votre site.", "un Reel et quelques stories", [])
    mois = date.today().month
    moment = next((t for m, t in moments if m > mois), moments[0][1] if moments else "")

    # Créateur TikTok sans compte Instagram : on parle de TikTok (compte, chiffres et format)
    tiktok_only = not creator.get("instagram_handle") and bool(creator.get("tiktok_handle"))
    handle = f"@{creator['tiktok_handle']} (TikTok)" if tiktok_only else creator_label(creator)
    if tiktok_only:
        fmt = fmt.replace("un Reel", "une vidéo TikTok").replace("des Reels", "des vidéos TikTok").replace("en Reel", "en vidéo TikTok")
        argument = argument.replace("sur Instagram", "sur TikTok")
    first = ((creator.get("nom") or "").split() or [""])[0]
    c_prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    facts = []
    if creator.get("followers"):
        facts.append(f"{_n(creator['followers'])} abonnés")
    if float(creator.get("engagement_rate") or 0) > 0:
        facts.append(f"{float(creator['engagement_rate']):.1f} % d'engagement".replace(".", ","))
    if (creator.get("avg_views") or 0) >= 1000:
        facts.append(f"environ {_n(creator['avg_views'])} vues par vidéo")
    if creator.get("tiktok_followers") and (tiktok_only or not creator.get("followers")):
        facts.append(f"{_n(creator['tiktok_followers'])} abonnés sur TikTok")
    if tiktok_only and float(creator.get("tiktok_engagement") or 0) > 0:
        facts.append(f"{float(creator['tiktok_engagement']):.1f} % d'engagement sur ses vidéos".replace(".", ","))
    if tiktok_only and (creator.get("tiktok_avg_views") or 0) >= 1000:
        facts.append(f"environ {_n(creator['tiktok_avg_views'])} vues par vidéo")
    b_handle = (brand.get("instagram_handle") or "").lower()
    partners = [m for m in (creator.get("marques_partenaires") or []) if m.lower() != b_handle][:2]
    deja_cite = bool(b_handle) and b_handle in [m.lower() for m in (creator.get("marques_partenaires") or [])]

    lines_b = [f"Bonjour{' ' + brand['prenom_decideur'] if brand.get('prenom_decideur') else ''},", "",
               f"J'ai un profil à vous proposer pour {brand['nom']} : {handle}, qui crée du contenu {dom}"
               f"{' à ' + creator['ville'] if creator.get('ville') else ''}"
               + (f" ({', '.join(facts)})." if facts else ".")]
    if deja_cite:
        lines_b.append(f"Ce profil a déjà parlé de {brand['nom']} dans ses publications.")
    if partners:
        lines_b.append(f"Ce profil a déjà collaboré avec {' et '.join('@' + p for p in partners)} et connaît donc l'exercice.")
    same_city = brand.get("ville") and (brand["ville"] or "").lower() == (creator.get("ville") or "").lower()
    if same_city:
        lines_b.append(f"Ce profil est basé à {brand['ville']}, comme vous : un tournage en boutique ou sur place est possible.")
    lines_b.append(argument)
    lines_b.append(f"Je vous propose {fmt}" + (f", à préparer pour {moment}." if moment else "."))
    if encadre:
        lines_b.append("Votre secteur est encadré : le contenu sera relu avant publication, sans promesse de résultat.")
    lines_b += ["", "Souhaitez-vous que je vous envoie son profil détaillé et ses tarifs ?"]

    lines_c = [f"Salut{' ' + c_prenom if c_prenom else ''},", "",
               f"Je pense à une marque {dom} qui pourrait te plaire : {brand['nom']}"
               + (f" ({brand['ville']})" if brand.get("ville") else "")
               + (f", site : {brand['domaine']}" if brand.get("domaine") else "")
               + (f", Instagram : @{brand['instagram_handle']}" if brand.get("instagram_handle") else "") + "."]
    if deja_cite:
        lines_c.append("Tu as déjà parlé de cette marque : ce serait une suite naturelle.")
    if brand.get("a_pub_meta"):
        # pas de « vrai budget » : on ne promet pas une rémunération que la fiche ne prouve pas
        lines_c.append("La marque investit déjà en publicité sur Instagram : elle sait ce qu'un bon contenu peut lui apporter.")
    if brand.get("est_ecommerce"):
        lines_c.append("Elle vend en ligne : une collaboration avec code promo ou lien suivi est facile à mettre en place.")
    lines_c.append(f"Le format que je te proposerais : {fmt}.")
    if encadre:
        lines_c.append("Le secteur est encadré : pas de promesse de résultat, et le contenu est relu avant publication.")
    # la marque n'a peut-être pas encore validé : on propose de présenter le profil, sans promettre la collaboration
    lines_c += ["", "Ça te dit que je présente ton profil à la marque ?"]
    return {
        "brand": {"subject": f"Un profil {dom} pour {brand['nom']}", "body": "\n".join(lines_b)},
        "creator": {"subject": f"Une collaboration avec {brand['nom']} ?", "body": "\n".join(lines_c)},
        "conseil": {"argument": argument, "format": fmt, "moment": moment, "encadre": encadre},
    }


@router.get("/suggest")
def suggest(brand_id: Optional[UUID] = Query(None), creator_id: Optional[UUID] = Query(None),
            limit: int = Query(30, ge=1, le=100)):
    if bool(brand_id) == bool(creator_id):
        raise HTTPException(400, "Indique une marque ou un créateur")
    if brand_id:
        brand = get_prospect("brand", brand_id)
        if not brand.get("secteur"):
            raise HTTPException(400, "Renseigne d'abord le domaine de cette marque")
        pool = fetchall(
            "SELECT c.*, m.id AS match_id, m.status AS match_status FROM creators c "
            "LEFT JOIN matches m ON m.creator_id = c.id AND m.brand_id = %s "
            "WHERE c.niche = %s AND c.status <> 'lost' ORDER BY c.score DESC, c.engagement_rate DESC NULLS LAST LIMIT 400",
            [str(brand_id), brand["secteur"]])
        scored = [(match_score(brand, c), c, pitch(brand, c)) for c in pool]
        base = brand
    else:
        creator = get_prospect("creator", creator_id)
        if not creator.get("niche"):
            raise HTTPException(400, "Renseigne d'abord le domaine de ce créateur")
        pool = fetchall(
            "SELECT b.*, m.id AS match_id, m.status AS match_status FROM brands b "
            "LEFT JOIN matches m ON m.brand_id = b.id AND m.creator_id = %s "
            "WHERE b.secteur = %s AND b.status <> 'lost' ORDER BY b.score DESC LIMIT 400",
            [str(creator_id), creator["niche"]])
        scored = [(match_score(b, creator), b, pitch(b, creator)) for b in pool]
        base = creator
    scored.sort(key=lambda x: -x[0][0])
    return {"base": base, "data": [{**row, "match_score": s, "match_reasons": why, "pitch": p}
                                   for (s, why), row, p in scored[:limit]]}


@router.get("")
def list_matches(status: Optional[str] = Query(None)):
    cond, params = "", []
    if status:
        cond, params = "WHERE m.status = %s", [status]
    rows = fetchall(f"""
        SELECT m.*, row_to_json(b) AS brand, row_to_json(c) AS creator
        FROM matches m JOIN brands b ON b.id = m.brand_id JOIN creators c ON c.id = m.creator_id
        {cond} ORDER BY m.updated_at DESC LIMIT 300""", params)
    for r in rows:
        r["pitch"] = pitch(r["brand"], r["creator"])
        _, r["reasons"] = match_score(r["brand"], r["creator"])
    return {"data": rows}


@router.post("", status_code=201)
def create_match(body: MatchCreate):
    brand, creator = get_prospect("brand", body.brand_id), get_prospect("creator", body.creator_id)
    score, _ = match_score(brand, creator)
    row = execute(
        "INSERT INTO matches (brand_id, creator_id, score, note) VALUES (%s, %s, %s, %s) "
        "ON CONFLICT (brand_id, creator_id) DO NOTHING RETURNING *",
        [str(body.brand_id), str(body.creator_id), score, body.note])
    if not row:
        raise HTTPException(409, "Ce match existe déjà")
    log("brand", brand["id"], "match", f"Match proposé avec {creator_label(creator)} ({score}/100)")
    log("creator", creator["id"], "match", f"Match proposé avec {brand['nom']} ({score}/100)")
    return row


@router.patch("/{match_id}")
def update_match(match_id: UUID, body: MatchUpdate):
    data = body.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "Rien à modifier")
    sets = ", ".join(f"{k} = %s" for k in data)
    row = execute(f"UPDATE matches SET {sets} WHERE id = %s RETURNING *", list(data.values()) + [str(match_id)])
    if not row:
        raise HTTPException(404, "Match introuvable")
    return row


@router.delete("/{match_id}", status_code=204)
def delete_match(match_id: UUID):
    execute("DELETE FROM matches WHERE id = %s", [str(match_id)])
