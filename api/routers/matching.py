"""Matching marque ↔ créateur : même domaine obligatoire, puis ville, engagement, expérience, joignabilité."""
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from crm import get_prospect, log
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
    eng = float(creator.get("engagement_rate") or 0)
    if eng >= 1:
        score += min(20, round(eng / 5 * 20)); why.append(f"Engagement {eng:.1f} %")
    if (creator.get("partenariats_count") or 0) > 0:
        score += 10; why.append("A déjà fait des partenariats")
    handle = (brand.get("instagram_handle") or "").lower()
    if handle and handle in [m.lower() for m in (creator.get("marques_partenaires") or [])]:
        score += 10; why.append("A déjà cité la marque")
    if creator.get("email"):
        score += 5; why.append("Joignable par email")
    if (creator.get("avg_views") or 0) >= 5000:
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
    """Quoi dire à chacun : deux messages prêts à envoyer, rédigés à partir des deux fiches."""
    dom = DOMAIN_FR.get(brand.get("secteur") or creator.get("niche") or "", brand.get("secteur") or creator.get("niche") or "")
    handle = f"@{creator['instagram_handle']}"
    first = ((creator.get("nom") or "").split() or [""])[0]
    c_prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    facts = []
    if creator.get("followers"):
        facts.append(f"{_n(creator['followers'])} abonnés")
    if float(creator.get("engagement_rate") or 0) > 0:
        facts.append(f"{float(creator['engagement_rate']):.1f} % d'engagement".replace(".", ","))
    if (creator.get("avg_views") or 0) >= 1000:
        facts.append(f"environ {_n(creator['avg_views'])} vues par vidéo")
    partners = [m for m in (creator.get("marques_partenaires") or []) if m != (brand.get("instagram_handle") or "").lower()][:2]
    lines_b = [f"Bonjour{' ' + brand['prenom_decideur'] if brand.get('prenom_decideur') else ''},", "",
               f"J'ai un profil à vous proposer pour {brand['nom']} : {handle}, "
               f"créateur de contenu {dom}{' à ' + creator['ville'] if creator.get('ville') else ''}"
               + (f" ({', '.join(facts)})." if facts else ".")]
    if partners:
        lines_b.append(f"Ce profil a déjà collaboré avec {' et '.join('@' + p for p in partners)} et connaît donc l'exercice.")
    same_city = brand.get("ville") and (brand["ville"] or "").lower() == (creator.get("ville") or "").lower()
    if same_city:
        lines_b.append(f"Ce profil est basé à {brand['ville']}, comme vous : un tournage en boutique ou sur place est possible.")
    lines_b += ["Son audience correspond à votre univers et à vos clients.", "",
                "Souhaitez-vous que je vous envoie son profil détaillé et ses tarifs ?"]
    lines_c = [f"Salut{' ' + c_prenom if c_prenom else ''},", "",
               f"J'ai une marque {dom} qui pourrait te plaire : {brand['nom']}"
               + (f" ({brand['ville']})" if brand.get("ville") else "")
               + (f", leur site : {brand['domaine']}" if brand.get("domaine") else "")
               + (f", leur Instagram : @{brand['instagram_handle']}" if brand.get("instagram_handle") else "") + "."]
    if brand.get("a_pub_meta"):
        lines_c.append("Ils investissent déjà en publicité sur Instagram, donc il y a un vrai budget derrière.")
    if brand.get("est_ecommerce"):
        lines_c.append("Ils vendent en ligne : une collaboration avec code promo ou lien suivi est facile à mettre en place.")
    lines_c += ["Ton contenu colle bien à leur univers.", "", "Ça te dit que je te mette en relation avec eux ?"]
    return {
        "brand": {"subject": f"Un créateur {dom} pour {brand['nom']}", "body": "\n".join(lines_b)},
        "creator": {"subject": f"Une collaboration avec {brand['nom']} ?", "body": "\n".join(lines_c)},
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
    log("brand", brand["id"], "match", f"Match proposé avec @{creator['instagram_handle']} ({score}/100)")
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
