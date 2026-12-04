"""Liste d'exclusion permanente : adresses, domaines, comptes Instagram et TikTok, profils LinkedIn et numéros WhatsApp
à ne plus jamais contacter.
Alimentée automatiquement par le robot (STOP, refus, rebond définitif) et par la suppression d'une fiche ;
consultable et modifiable à la main depuis Réglages."""
import re
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from db import count, execute, fetchall, fetchone

router = APIRouter()

KINDS = ("email", "domain", "instagram", "tiktok", "linkedin", "whatsapp")
BASE_KINDS = ("email", "domain", "instagram")       # toujours comptés ; TikTok, LinkedIn et WhatsApp seulement s'il y en a
REASONS = ("stop", "refus", "rebond", "suppression", "manuel", "parti")
_EMAIL_OK = re.compile(r"^[^@\s<>]+@[a-z0-9.\-]+\.[a-z]{2,24}$")
_DOMAIN_OK = re.compile(r"^[a-z0-9][a-z0-9.\-]*\.[a-z]{2,24}$")
_HANDLE_OK = re.compile(r"^[a-z0-9_.]{1,30}$")
WEBMAIL = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.com", "live.fr",
           "msn.com", "yahoo.com", "yahoo.fr", "icloud.com", "me.com", "mac.com", "orange.fr", "wanadoo.fr", "free.fr",
           "sfr.fr", "neuf.fr", "laposte.net", "bbox.fr", "aol.com", "gmx.fr", "gmx.com", "protonmail.com", "proton.me"}


def normalize(kind: str, value: str | None) -> str | None:
    """Même règle que le robot (worker/database.py) : minuscules, sans mailto:, www. ni @."""
    v = (value or "").strip().lower()
    if kind == "email":
        v = re.sub(r"^mailto:", "", v).split("?")[0].strip("<> ")
        return v if _EMAIL_OK.match(v) else None
    if kind == "domain":
        v = v.split("@")[-1]
        v = re.sub(r"^[a-z]+://", "", v).split("/")[0].split(":")[0].strip(".")
        v = re.sub(r"^www\.", "", v)
        return v if _DOMAIN_OK.match(v) else None
    if kind == "instagram":
        v = re.sub(r"^(?:https?://)?(?:www\.)?instagram\.com/", "", v).strip("/ ").lstrip("@").split("/")[0].split("?")[0]
        return v if _HANDLE_OK.match(v) else None
    if kind == "tiktok":
        v = re.sub(r"^(?:https?://)?(?:www\.|m\.)?tiktok\.com/", "", v).strip("/ ").lstrip("@").split("/")[0].split("?")[0]
        return v.strip(".") if _HANDLE_OK.match(v.strip(".")) else None
    if kind == "linkedin":                         # identifiant public du profil (même règle que unipile.py)
        from unipile import public_identifier
        return public_identifier(value)
    if kind == "whatsapp":
        from crm import phone_e164
        return phone_e164(value)
    return None


def guess_kind(value: str) -> str:
    v = value.strip().lower()
    if "linkedin.com/" in v:
        return "linkedin"
    if "tiktok.com/" in v:
        return "tiktok"
    if v.startswith("@") or "instagram.com/" in v:
        return "instagram"
    if re.fullmatch(r"\+?[\d\s.\-()]{8,20}", v):
        return "whatsapp"
    if "@" in v:
        return "email"
    return "domain"


def add(kind: str, value: str | None, reason: str) -> bool:
    v = normalize(kind, value)
    if not v:
        return False
    return execute("INSERT INTO suppressions (kind, value, reason) VALUES (%s, %s, %s) "
                   "ON CONFLICT (kind, value) DO NOTHING RETURNING id", [kind, v, reason]) is not None


def suppress_prospect(kind: str, p: dict, reason: str = "suppression") -> int:
    """Toutes les coordonnées d'une fiche : adresses, compte Instagram et, pour une marque, son domaine."""
    emails = [p.get("email_contact"), p.get("email_decideur")] if kind == "brand" else [p.get("email")]
    added = sum(add("email", e, reason) for e in dict.fromkeys(e for e in emails if e))
    added += add("instagram", p.get("instagram_handle"), reason)
    if kind == "creator":
        added += add("tiktok", p.get("tiktok_handle"), reason)
    dom = p.get("domaine") if kind == "brand" else None
    if dom and dom.lower() not in WEBMAIL:
        added += add("domain", dom, reason)
    return added


class NewSuppression(BaseModel):
    value: str = Field(min_length=2, max_length=200)
    kind: Optional[str] = None                     # email | domain | instagram | tiktok | linkedin | whatsapp ; deviné si absent
    reason: str = "manuel"


@router.get("")
def list_suppressions(search: Optional[str] = Query(None), kind: Optional[str] = Query(None),
                      limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
    cond, params = ["TRUE"], []
    if kind:
        if kind not in KINDS:
            raise HTTPException(400, "Type inconnu : email, domain, instagram, tiktok, linkedin ou whatsapp")
        cond.append("kind = %s"); params.append(kind)
    if search and search.strip():
        cond.append("value ILIKE %s"); params.append(f"%{search.strip().lower().lstrip('@')}%")
    w = " AND ".join(cond)
    rows = fetchall(f"SELECT * FROM suppressions WHERE {w} ORDER BY created_at DESC, value LIMIT %s OFFSET %s",
                    params + [limit, offset])
    counts = {r["kind"]: r["n"] for r in fetchall("SELECT kind, COUNT(*) AS n FROM suppressions GROUP BY 1")}
    return {"data": rows, "total": count(f"SELECT COUNT(*) FROM suppressions WHERE {w}", params),
            "counts": {**{k: counts.get(k, 0) for k in BASE_KINDS}, **{k: counts[k] for k in KINDS if k not in BASE_KINDS and counts.get(k)}}}


@router.get("/check")
def check(value: str = Query(..., min_length=2)):
    """Cette adresse / ce domaine / ce compte est-il exclu ? (domaine de l'adresse compris)"""
    kind = guess_kind(value)
    v = normalize(kind, value)
    if not v:
        return {"excluded": False, "match": None}
    pairs = [(kind, v)]
    if kind == "email":
        pairs.append(("domain", v.split("@")[1]))
    for k, x in pairs:
        row = fetchone("SELECT * FROM suppressions WHERE kind = %s AND value = %s", [k, x])
        if row:
            return {"excluded": True, "match": row}
    return {"excluded": False, "match": None}


@router.post("", status_code=201)
def create(body: NewSuppression):
    kind = body.kind or guess_kind(body.value)
    if kind not in KINDS:
        raise HTTPException(400, "Type inconnu : email, domain, instagram, tiktok, linkedin ou whatsapp")
    if body.reason not in REASONS:
        raise HTTPException(400, "Motif inconnu")
    v = normalize(kind, body.value)
    if not v:
        raise HTTPException(400, {"email": "Adresse email invalide", "domain": "Domaine invalide (ex. : marque.fr)",
                                  "instagram": "Compte Instagram invalide", "tiktok": "Compte TikTok invalide",
                                  "linkedin": "Profil LinkedIn invalide (ex. : https://www.linkedin.com/in/prenom-nom/)",
                                  "whatsapp": "Numéro invalide (ex. : +33 6 12 34 56 78)"}[kind])
    if kind == "domain" and v in WEBMAIL:
        raise HTTPException(400, f"{v} est une messagerie grand public : exclure ce domaine bloquerait des milliers "
                                 "d'adresses. Ajoute plutôt l'adresse complète.")
    row = execute("INSERT INTO suppressions (kind, value, reason) VALUES (%s, %s, %s) "
                  "ON CONFLICT (kind, value) DO NOTHING RETURNING *", [kind, v, body.reason])
    if not row:
        raise HTTPException(409, "Déjà dans la liste d'exclusion")
    # Les relances en cours vers ce contact s'arrêtent tout de suite
    stopped = _stop_sequences(kind, v)
    return {**row, "stopped": stopped}


def _stop_sequences(kind: str, v: str) -> int:
    if kind == "email":
        b, c = ("lower(b.email_contact) = %s OR lower(b.email_decideur) = %s", [v, v]), ("lower(c.email) = %s", [v])
    elif kind == "domain":
        b = ("lower(b.domaine) = %s OR split_part(lower(COALESCE(b.email_decideur, b.email_contact)), '@', 2) = %s", [v, v])
        c = ("split_part(lower(c.email), '@', 2) = %s", [v])
    elif kind == "instagram":
        b, c = ("lower(b.instagram_handle) = %s", [v]), ("lower(c.instagram_handle) = %s", [v])
    elif kind == "tiktok":
        b, c = ("lower(b.tiktok_handle) = %s", [v]), ("lower(c.tiktok_handle) = %s", [v])
    elif kind == "linkedin":
        like = f"%linkedin.com/in/{v}%"
        b = ("lower(b.linkedin_url) LIKE %s OR b.id IN (SELECT brand_id FROM contacts WHERE lower(linkedin) LIKE %s)", [like, like])
        c = ("c.id IN (SELECT creator_id FROM contacts WHERE lower(linkedin) LIKE %s)", [like])
    else:
        digits = re.sub(r"\D", "", v)
        tel = "regexp_replace(COALESCE({x}, ''), '\\D', '', 'g') = %s"
        b = (f"{tel.format(x='b.whatsapp')} OR b.id IN (SELECT brand_id FROM contacts WHERE {tel.format(x='whatsapp')})", [digits, digits])
        c = (f"{tel.format(x='c.whatsapp')} OR c.id IN (SELECT creator_id FROM contacts WHERE {tel.format(x='whatsapp')})", [digits, digits])
    n = 0
    for col, table, alias, (cond, params) in (("brand_id", "brands", "b", b), ("creator_id", "creators", "c", c)):
        row = execute(
            f"WITH s AS (UPDATE prospect_sequences ps SET status = 'stopped', last_error = 'Dans la liste d''exclusion' "
            f"FROM {table} {alias} WHERE ps.{col} = {alias}.id AND ps.status = 'active' AND ({cond}) RETURNING 1) "
            "SELECT COUNT(*) AS n FROM s", params)
        n += row["n"] if row else 0
    return n


@router.delete("/{sid}", status_code=204)
def remove(sid: UUID):
    if not execute("DELETE FROM suppressions WHERE id = %s RETURNING id", [str(sid)]):
        raise HTTPException(404, "Entrée introuvable")


REASON_LABELS = {"stop": "a répondu STOP", "refus": "a refusé", "rebond": "adresse en échec définitif",
                 "suppression": "fiche supprimée", "manuel": "ajout manuel", "parti": "a quitté l'entreprise"}


def prospect_exclusion(kind: str, p: dict) -> dict | None:
    """Première entrée de la liste d'exclusion qui vise cette fiche : ses adresses (et leur domaine), celles de ses
    contacts, son site et ses comptes Instagram et TikTok. Même logique que le robot (worker/outreach/sequences.py, excluded)."""
    col = "brand_id" if kind == "brand" else "creator_id"
    emails = [p.get("email_contact"), p.get("email_decideur")] if kind == "brand" else [p.get("email")]
    emails += [r["email"] for r in fetchall(f"SELECT email FROM contacts WHERE {col} = %s AND email IS NOT NULL", [str(p["id"])])]
    pairs = []
    for e in dict.fromkeys(normalize("email", e) for e in emails if e):
        if e:
            pairs += [("email", e), ("domain", e.split("@")[1])]
    if kind == "brand" and normalize("domain", p.get("domaine")):
        pairs.append(("domain", normalize("domain", p.get("domaine"))))
    if normalize("instagram", p.get("instagram_handle")):
        pairs.append(("instagram", normalize("instagram", p.get("instagram_handle"))))
    if kind == "creator" and normalize("tiktok", p.get("tiktok_handle")):
        pairs.append(("tiktok", normalize("tiktok", p.get("tiktok_handle"))))
    links = [p.get("linkedin_url")] + [r["linkedin"] for r in fetchall(
        f"SELECT linkedin FROM contacts WHERE {col} = %s AND linkedin IS NOT NULL", [str(p["id"])])]
    pairs += [("linkedin", x) for x in (normalize("linkedin", u) for u in links if u) if x]
    phones = [p.get("whatsapp")] + [r["whatsapp"] for r in fetchall(
        f"SELECT whatsapp FROM contacts WHERE {col} = %s AND whatsapp IS NOT NULL", [str(p["id"])])]
    pairs += [("whatsapp", x) for x in (normalize("whatsapp", n) for n in phones if n) if x]
    pairs = [x for x in dict.fromkeys(pairs) if not (x[0] == "domain" and x[1] in WEBMAIL)]
    if not pairs:
        return None
    row = fetchone("SELECT * FROM suppressions WHERE (kind, value) IN (" + ", ".join(["(%s, %s)"] * len(pairs)) + ") "
                   "ORDER BY created_at LIMIT 1", [x for pair in pairs for x in pair])
    return {**row, "reason_label": REASON_LABELS.get(row["reason"], row["reason"])} if row else None
