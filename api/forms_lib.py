"""Formulaires de qualification : questions, pré-remplissage, score, report sur la fiche, liens, anti-spam.
Partagé par routers/forms.py (CRM) et routers/form_public.py (pages publiques /f/…).
Conception : docs/equipe/formulaires.md."""
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, Request

import form_templates as tpl
from crm import STATUS_FR
from db import cursor, fetchone, get_setting, set_setting
from routers.settings import dashboard_url

LINK_DAYS = 60                      # un lien personnel reste valable 60 jours
MIN_SECONDS = 3                     # lien public : délai minimal de remplissage
RATE_MAX, RATE_WINDOW = 5, 3600     # lien public : 5 réponses par heure et par adresse IP
INVALID = "Ce lien n'est pas valide ou n'est plus disponible."
HONEYPOT = "website"                # champ caché : un humain ne le remplit jamais

TYPES = {
    "text": "Texte court", "textarea": "Texte long", "single": "Choix unique", "multiple": "Choix multiple",
    "number": "Nombre", "range": "Tranche", "date": "Date", "email": "Email", "phone": "Téléphone", "url": "Lien (URL)",
    "consent": "Case de consentement",
}
CHOICE = ("single", "multiple", "range")

# Champs de la fiche qu'une question peut remplir : (libellé, types compatibles)
MAPS = {
    "brand": {
        "montant_estime": ("Montant estimé de l'affaire (milieu de la tranche)", ("range", "number")),
        "signature_prevue": ("Signature prévue (délai de l'option)", ("single", "date")),
        "nom": ("Nom de la marque", ("text",)),
        "contact_nom": ("Prénom et nom du contact", ("text",)),
        "contact_role": ("Rôle du contact", ("single", "text")),
        "email_decideur": ("Email du décideur", ("email",)),
        "telephone": ("Téléphone", ("phone",)),
        "domaine": ("Site web", ("url", "text")),
        "instagram_handle": ("Compte Instagram", ("text", "url")),
        "ville": ("Ville", ("text",)),
        "secteur": ("Domaine (mode, beauté…)", ("single",)),
        "contact_pref": ("Préférence de contact (tâche de rappel)", ("single",)),
        "creneau": ("Créneau de rappel (tâche de rappel)", ("text",)),
    },
    "creator": {
        "instagram_handle": ("Compte Instagram", ("text", "url")),
        "nom": ("Nom", ("text",)),
        "email": ("Email", ("email",)),
        "telephone": ("Téléphone", ("phone",)),
        "ville": ("Ville", ("text",)),
        "niche": ("Domaine (mode, beauté…)", ("single",)),
        "followers": ("Abonnés Instagram", ("number", "range")),
        "tiktok_handle": ("Compte TikTok", ("text", "url")),
        "youtube_url": ("Chaîne YouTube", ("url",)),
        "website": ("Site ou kit média", ("url",)),
        "contact_pref": ("Préférence de contact (tâche de rappel)", ("single",)),
        "creneau": ("Créneau de rappel (tâche de rappel)", ("text",)),
    },
}
TASK_ONLY = ("contact_pref", "creneau")          # servent au titre de la tâche, pas à la fiche
DOMAIN_SLUGS = ("mode", "beaute", "bijoux", "lifestyle", "food", "sport", "maison", "bienetre", "voyage", "famille",
                "tech", "animaux", "pharmacie", "artisans", "vins", "finance", "sante", "enfants")
STATUS_RANK = {"discovered": 0, "qualified": 1, "contacted": 2, "replied": 3, "meeting": 4, "signed": 5, "registered": 5}
TABLE = {"brand": ("brands", "brand_id"), "creator": ("creators", "creator_id")}
WEBMAIL = {"gmail.com", "googlemail.com", "hotmail.com", "hotmail.fr", "outlook.com", "outlook.fr", "live.com", "live.fr",
           "msn.com", "yahoo.com", "yahoo.fr", "icloud.com", "me.com", "mac.com", "orange.fr", "wanadoo.fr", "free.fr",
           "sfr.fr", "neuf.fr", "laposte.net", "bbox.fr", "aol.com", "gmx.fr", "gmx.com", "protonmail.com", "proton.me"}
EMAIL_RE = re.compile(r"^[^@\s<>]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,24}$")
ID_RE = re.compile(r"^[a-z0-9_]{1,40}$")

DRAFTS = {
    "brand": ("2 minutes pour préciser votre projet",
              "Bonjour {prenom},\n\nPour vous proposer des créateurs vraiment adaptés à {marque}, j'aimerais mieux comprendre "
              "votre projet. J'ai préparé un questionnaire très court (2 minutes, surtout des cases à cocher) : objectif, "
              "budget, calendrier.\n\n{lien_formulaire}\n\nÀ partir de vos réponses, je reviens vers vous avec une sélection "
              "de profils.\n\nBelle journée,"),
    "creator": ("Ton profil Fitted en 2 minutes",
                "Salut {prenom},\n\nPour te proposer des collaborations qui collent vraiment à ton contenu, j'ai besoin de "
                "quelques infos : ton univers, tes formats, tes disponibilités. Ça prend 2 minutes :\n\n{lien_formulaire}\n\n"
                "À très vite,"),
    "brief": ("Le brief de votre campagne",
              "Bonjour {prenom},\n\nPour préparer votre campagne, pouvez-vous remplir ce brief ? Il reprend le produit, "
              "les messages clés, les dates et les contenus attendus (5 minutes environ).\n\n{lien_formulaire}\n\nMerci,"),
}
CONTACT_MESSAGE = ("Bonjour,\n\nFitted sélectionne pour les marques françaises des micro-influenceurs vérifiés (5 000 à 100 000 "
                   "abonnés), avec une audience réelle. Pour {marque}, j'aimerais comprendre vos projets avant de vous proposer "
                   "des profils : ce questionnaire prend 2 minutes.\n\n{lien}\n\nBelle journée,\nL'équipe Fitted")


# ── Outils ────────────────────────────────────────────────────────────────────

def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(24)
    return token, sha256(token)


def now() -> datetime:
    return datetime.now(timezone.utc)


def form_url(token: str) -> str:
    return f"{dashboard_url()}/f/{token}"


def public_url(public_slug: str | None) -> str | None:
    return f"{dashboard_url()}/f/public/{public_slug}" if public_slug else None


def _secret() -> bytes:
    return (os.environ.get("API_SECRET_KEY", "") or "fitted").encode()


def client_ip(request: Request) -> str:
    real = request.headers.get("x-real-ip", "").strip()
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return real or forwarded or (request.client.host if request.client else "?")


def ip_hash(request: Request) -> str:
    """Empreinte salée de l'adresse IP : sert à limiter les envois, l'adresse elle-même n'est jamais gardée."""
    return hmac.new(_secret(), f"ip:{client_ip(request)}".encode(), hashlib.sha256).hexdigest()[:32]


def ticket(scope: str) -> str:
    """Horodatage signé remis avec la page publique : sert à vérifier le délai minimal de remplissage."""
    ts = str(int(time.time()))
    return f"{ts}.{hmac.new(_secret(), f'form:{scope}:{ts}'.encode(), hashlib.sha256).hexdigest()[:24]}"


def ticket_age(scope: str, value: str | None) -> float | None:
    try:
        ts, sig = (value or "").split(".", 1)
        expected = hmac.new(_secret(), f"form:{scope}:{ts}".encode(), hashlib.sha256).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected):
            return None
        return time.time() - int(ts)
    except (ValueError, TypeError):
        return None


def fold(text) -> str:
    t = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


def clean_domain(value: str | None) -> str | None:
    v = re.sub(r"^[a-z]+://", "", (value or "").strip().lower())
    v = re.sub(r"^www\.", "", v).split("/")[0].split("?")[0].split(":")[0].strip(".")
    return v if re.fullmatch(r"[a-z0-9][a-z0-9.\-]*\.[a-z]{2,24}", v) else None


def clean_handle(value: str | None, site: str = "instagram") -> str | None:
    v = (value or "").strip().lower()
    v = re.sub(rf"^(?:https?://)?(?:www\.)?{site}\.com/", "", v).strip("/ ").lstrip("@").split("/")[0].split("?")[0]
    return v if re.fullmatch(r"[a-z0-9_.]{1,30}", v) else None


def fmt_eur(n) -> str:
    return f"{int(round(n)):,}".replace(",", " ") + " €"


def mailbox_email() -> str:
    mail, _ = get_setting("mail")
    return mail.get("email") or ""


def rgpd(target: str) -> dict:
    """Mention d'information affichée sur chaque formulaire public (finalité, durée, droits)."""
    contact = mailbox_email()
    if target == "creator":
        text = ("Fitted utilise tes réponses pour te proposer des collaborations avec des marques et te recontacter. "
                "Elles sont conservées 3 ans après notre dernier échange. Tu peux t'y opposer, y accéder ou les faire "
                "effacer à tout moment" + (f" en écrivant à {contact} ou" if contact else "") + " en répondant STOP à nos messages.")
    else:
        text = ("Fitted utilise vos réponses pour étudier votre projet et vous recontacter. Elles sont conservées 3 ans "
                "après notre dernier échange. Vous pouvez vous y opposer, y accéder ou les faire effacer à tout moment"
                + (f" en écrivant à {contact} ou" if contact else "") + " en répondant STOP à nos messages.")
    return {"text": text, "contact": contact or None}


# ── Modèles fournis ───────────────────────────────────────────────────────────

def ensure_forms():
    """Insère les formulaires fournis s'ils n'existent pas encore (un formulaire archivé ou modifié reste tel quel)."""
    with cursor() as cur:
        for f in tpl.DEFAULTS:
            cur.execute("SELECT 1 FROM forms WHERE slug = %s", [f["slug"]])
            if cur.fetchone():
                continue
            cur.execute("SELECT 1 FROM forms WHERE target = %s AND is_default AND active", [f["target"]])
            default = f["is_default"] and not cur.fetchone()
            pub = f["public_slug"]
            if pub:
                cur.execute("SELECT 1 FROM forms WHERE public_slug = %s", [pub])
                if cur.fetchone():
                    pub = None
            cur.execute("INSERT INTO forms (slug, public_slug, target, titre, intro, questions, settings, is_default) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (slug) DO NOTHING",
                        [f["slug"], pub, f["target"], f["titre"], f["intro"], json.dumps(f["questions"]),
                         json.dumps(f["settings"]), default])
    # Le robot construit {lien_formulaire} avec la même adresse que les liens créés ici
    if get_setting("forms_base_url")[0].get("url") != dashboard_url():
        set_setting("forms_base_url", {"url": dashboard_url()}, {})


def draft_kind(form: dict) -> str:
    return "brief" if form.get("slug") == "brief-campagne" else form["target"]


# ── Questions : contrôle de ce que l'éditeur enregistre ───────────────────────

def _int(v, lo, hi, default=0):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _num(v):
    if v in (None, ""):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def clean_questions(questions: list, target: str) -> list:
    if not isinstance(questions, list) or not questions:
        raise HTTPException(400, "Ajoute au moins une question")
    if len(questions) > 40:
        raise HTTPException(400, "40 questions au plus")
    out, seen = [], set()
    for i, raw in enumerate(questions):
        if not isinstance(raw, dict):
            raise HTTPException(400, f"Question {i + 1} invalide")
        label = re.sub(r"\s+", " ", str(raw.get("label") or "")).strip()
        if not label:
            raise HTTPException(400, f"La question {i + 1} n'a pas de libellé")
        type_ = raw.get("type")
        if type_ not in TYPES:
            raise HTTPException(400, f"« {label[:40]} » : type de question inconnu")
        qid = str(raw.get("id") or "").strip().lower() or fold(label)[:32] or f"q{i + 1}"
        if not ID_RE.match(qid):
            qid = fold(qid)[:40] or f"q{i + 1}"
        base, n = qid, 2
        while qid in seen:
            qid, n = f"{base[:36]}_{n}", n + 1
        seen.add(qid)
        q = {"id": qid, "type": type_, "label": label[:300], "required": bool(raw.get("required"))}
        for key, size in (("help", 300), ("placeholder", 120)):
            if str(raw.get(key) or "").strip():
                q[key] = str(raw[key]).strip()[:size]
        groupe = fold(raw.get("groupe"))[:40]
        if groupe:
            q["groupe"] = groupe
        if type_ in CHOICE:
            opts, values = [], set()
            for j, o in enumerate(raw.get("options") or []):
                if not isinstance(o, dict) or not str(o.get("label") or "").strip():
                    continue
                olabel = str(o["label"]).strip()[:120]
                value = fold(o.get("value") or olabel)[:40] or f"o{j + 1}"
                while value in values:
                    value = f"{value[:36]}_{j + 1}"
                values.add(value)
                item = {"value": value, "label": olabel, "points": _int(o.get("points"), -10, 20)}
                if type_ == "range":
                    item["min"], item["max"] = _num(o.get("min")), _num(o.get("max"))
                if type_ == "single" and o.get("days") not in (None, ""):
                    item["days"] = _int(o.get("days"), 0, 730)
                opts.append(item)
            if not opts:
                raise HTTPException(400, f"« {label[:40]} » : ajoute au moins un choix")
            if len(opts) > 20:
                raise HTTPException(400, f"« {label[:40]} » : 20 choix au plus")
            q["options"] = opts
            if type_ == "multiple" and raw.get("cap") not in (None, ""):
                q["cap"] = _int(raw.get("cap"), 0, 100)
        else:
            if _int(raw.get("points"), -10, 20):
                q["points"] = _int(raw.get("points"), -10, 20)
        if type_ == "number" and isinstance(raw.get("bands"), list):
            q["bands"] = [{"min": _num(b.get("min")), "max": _num(b.get("max")), "points": _int(b.get("points"), -10, 20)}
                          for b in raw["bands"][:10] if isinstance(b, dict)]
        m = raw.get("map")
        if m:
            if m not in MAPS[target]:
                raise HTTPException(400, f"« {label[:40]} » : champ de fiche inconnu ({m})")
            if type_ not in MAPS[target][m][1]:
                raise HTTPException(400, f"« {label[:40]} » : ce type de question ne peut pas remplir « {MAPS[target][m][0]} »")
            q["map"] = m
        out.append(q)
    maps = [q["map"] for q in out if q.get("map")]
    dup = next((m for m in maps if maps.count(m) > 1), None)
    if dup:
        raise HTTPException(400, f"Deux questions remplissent le même champ : {MAPS[target][dup][0]}")
    return out


def clean_settings(settings: dict, current: dict | None = None) -> dict:
    s = {**(current or {})}
    for k, v in (settings or {}).items():
        if k == "seuil":
            s[k] = None if v in (None, "") else _int(v, 0, 100, 60)
        elif k == "public":
            s[k] = bool(v)
        elif k == "alerte":
            s[k] = v if v in ("score", "toujours", "jamais") else "score"
        elif k == "rendez_vous":
            url = str(v or "").strip()[:300]
            if url and not re.match(r"^https://[^\s]+\.[^\s]+$", url):
                raise HTTPException(400, "Le lien de prise de rendez-vous doit commencer par https://")
            s[k] = url
        elif k in ("fin", "tache", "email_sujet", "email_corps"):
            s[k] = str(v or "").strip()[:{"fin": 600, "tache": 120, "email_sujet": 200, "email_corps": 4000}[k]]
    return s


def public_questions(questions: list) -> list:
    """Ce que voit la personne qui répond : ni les points ni les champs de la fiche."""
    out = []
    for q in questions:
        item = {k: v for k, v in q.items() if k not in ("points", "map", "bands", "cap")}
        if "options" in q:
            item["options"] = [{"value": o["value"], "label": o["label"]} for o in q["options"]]
        out.append(item)
    return out


# ── Pré-remplissage ───────────────────────────────────────────────────────────

def _option_for_amount(q: dict, amount) -> str | None:
    if amount is None:
        return None
    for o in q.get("options") or []:
        lo, hi = o.get("min"), o.get("max")
        if lo is None and hi is None:
            continue
        if (lo is None or amount >= lo) and (hi is None or amount < hi):
            return o["value"]
    return None


def prefill(form: dict, kind: str, p: dict | None) -> dict:
    """Ce que le CRM sait déjà, mis dans les réponses de départ (la personne peut tout corriger)."""
    if not p:
        return {}
    known = {
        "nom": p.get("nom"), "ville": p.get("ville"), "telephone": p.get("telephone"),
        "instagram_handle": f"@{p['instagram_handle']}" if p.get("instagram_handle") else None,
    }
    if kind == "brand":
        known.update({
            "contact_nom": " ".join(x for x in (p.get("prenom_decideur"), p.get("nom_decideur")) if x) or None,
            "email_decideur": p.get("email_decideur") or p.get("email_contact"), "domaine": p.get("domaine"),
            "secteur": p.get("secteur"),
        })
    else:
        known.update({"email": p.get("email"), "niche": p.get("niche"), "followers": p.get("followers"),
                      "tiktok_handle": p.get("tiktok_handle"), "youtube_url": p.get("youtube_url"),
                      "website": p.get("website")})
    out = {}
    for q in form["questions"]:
        m = q.get("map")
        if not m:
            continue
        if m == "montant_estime" and p.get("montant_estime") is not None:
            v = _option_for_amount(q, float(p["montant_estime"])) if q["type"] == "range" else int(p["montant_estime"])
        elif m == "signature_prevue":
            v = p["signature_prevue"].isoformat() if q["type"] == "date" and p.get("signature_prevue") else None
        elif m == "followers" and q["type"] == "range":
            v = _option_for_amount(q, p.get("followers"))
        elif q["type"] == "single":
            v = known.get(m) if known.get(m) in [o["value"] for o in q.get("options") or []] else None
        else:
            v = known.get(m)
        if v not in (None, ""):
            out[q["id"]] = v
    return out


# ── Réponses : contrôle, score, affichage ─────────────────────────────────────

def _bad(q: dict, message: str):
    raise HTTPException(400, {"message": message, "question": q["id"]})


def clean_answers(questions: list, raw: dict) -> dict:
    """Réponses contrôlées question par question ; erreur claire sur la première qui ne va pas."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for q in questions:
        v, t = raw.get(q["id"]), q["type"]
        values = [o["value"] for o in q.get("options") or []]
        if isinstance(v, str):
            v = v.strip()
        if t == "multiple":
            v = [x for x in dict.fromkeys(v if isinstance(v, list) else []) if x in values]
        elif t in ("single", "range"):
            if v not in (None, "") and v not in values:
                _bad(q, f"« {q['label']} » : choisissez une des réponses proposées.")
        elif t == "consent":
            v = v is True
        elif t == "number" and v not in (None, ""):
            s = re.sub(r"[\s  ]", "", str(v)).lower().replace(",", ".")
            mult = 1000 if s.endswith("k") else 1
            try:
                n = float(s.rstrip("k")) * mult
            except ValueError:
                _bad(q, f"« {q['label']} » : indiquez un nombre.")
            if not 0 <= n <= 1e9:
                _bad(q, f"« {q['label']} » : ce nombre n'est pas valable.")
            v = int(n) if n == int(n) else round(n, 2)
        elif t == "date" and v not in (None, ""):
            try:
                d = date.fromisoformat(str(v)[:10])
            except ValueError:
                _bad(q, f"« {q['label']} » : date invalide.")
            if not 2000 <= d.year <= 2100:
                _bad(q, f"« {q['label']} » : date invalide.")
            v = d.isoformat()
        elif t == "email" and v:
            v = str(v).lower()
            if not EMAIL_RE.match(v) or len(v) > 200:
                _bad(q, f"« {q['label']} » : cette adresse email ne semble pas valide.")
        elif t == "phone" and v:
            s = re.sub(r"[^\d+]", "", str(v))
            if not 6 <= len(s.lstrip("+")) <= 15:
                _bad(q, f"« {q['label']} » : ce numéro ne semble pas valide.")
            v = str(v)[:30]
        elif t == "url" and v:
            s = str(v)[:300]
            if not re.match(r"^https?://", s, re.I):
                s = "https://" + s
            if not re.match(r"^https?://[^\s/]+\.[^\s]+", s, re.I) or " " in s:
                _bad(q, f"« {q['label']} » : ce lien ne semble pas valide.")
            v = s
        elif t in ("text", "textarea") and v:
            v = str(v)[: 500 if t == "text" else 4000]
        elif v is not None and not isinstance(v, (str, int, float)):
            v = None
        empty = v in (None, "", [], False)
        if empty and q.get("required"):
            _bad(q, "Merci de cocher la case pour continuer." if t == "consent" else f"« {q['label']} » est obligatoire.")
        if not empty:
            out[q["id"]] = v
    return out


def _option(q: dict, value) -> dict | None:
    return next((o for o in q.get("options") or [] if o["value"] == value), None)


def score(questions: list, answers: dict) -> int | None:
    """Points obtenus sur le maximum possible, ramenés sur 100 ; None si aucune question ne rapporte de points."""
    got = top = 0
    for q in questions:
        v = answers.get(q["id"])
        if q["type"] in ("single", "range"):
            pts = [o.get("points", 0) for o in q["options"]]
            top += max(0, *pts)
            o = _option(q, v)
            got += o.get("points", 0) if o else 0
        elif q["type"] == "multiple":
            positive = sum(max(0, o.get("points", 0)) for o in q["options"])
            cap = q.get("cap")
            top += min(positive, cap) if cap is not None else positive
            s = sum(o.get("points", 0) for o in q["options"] if o["value"] in (v or []))
            got += min(s, cap) if cap is not None else s
        elif q["type"] == "number" and q.get("bands"):
            top += max(0, *[b["points"] for b in q["bands"]])
            if isinstance(v, (int, float)):
                band = next((b for b in q["bands"] if (b["min"] is None or v >= b["min"]) and (b["max"] is None or v <= b["max"])), None)
                got += band["points"] if band else 0
        elif q.get("points"):
            top += max(0, q["points"])
            got += q["points"] if v not in (None, "", []) else 0
    if top <= 0:
        return None
    return max(0, min(100, round(got / top * 100)))


def answer_text(q: dict, v) -> str:
    if v in (None, "", []):
        return ""
    if q["type"] in ("single", "range"):
        o = _option(q, v)
        return o["label"] if o else str(v)
    if q["type"] == "multiple":
        return ", ".join((_option(q, x) or {"label": x})["label"] for x in v)
    if q["type"] == "consent":
        return "Oui" if v else "Non"
    if q["type"] == "date":
        try:
            return date.fromisoformat(v).strftime("%d/%m/%Y")
        except ValueError:
            return str(v)
    if q["type"] == "number":
        return f"{v:,}".replace(",", " ") if isinstance(v, int) else str(v).replace(".", ",")
    return str(v)


def display(questions: list, answers: dict) -> list:
    return [{"id": q["id"], "label": q["label"], "type": q["type"], "text": answer_text(q, answers.get(q["id"]))}
            for q in questions if answers.get(q["id"]) not in (None, "", [])]


# ── Liste d'exclusion et dédoublonnage (lead entrant) ─────────────────────────

def identity(form: dict, answers: dict) -> dict:
    """Ce qui permet de reconnaître la personne : email, domaine, compte Instagram, nom."""
    ident = {"email": None, "domain": None, "handle": None, "nom": None}
    for q in form["questions"]:
        m, v = q.get("map"), answers.get(q["id"])
        if not v:
            continue
        if m in ("email_decideur", "email"):
            ident["email"] = str(v).lower()
        elif m == "domaine":
            ident["domain"] = clean_domain(str(v))
        elif m == "instagram_handle":
            ident["handle"] = clean_handle(str(v))
        elif m == "nom":
            ident["nom"] = str(v).strip()[:200]
    if ident["email"] and not ident["domain"] and form["target"] == "brand":
        d = ident["email"].split("@")[-1]
        ident["email_domain"] = d if d not in WEBMAIL else None
    return ident


def suppressed(cur, emails=(), domains=(), handles=()) -> str | None:
    emails = [e.lower() for e in emails if e]
    domains = [d.lower() for d in list(domains) + [e.split("@")[-1] for e in emails] if d]
    domains += [".".join(d.split(".")[-2:]) for d in domains]          # boutique.lune.fr → lune.fr aussi
    domains = [d for d in dict.fromkeys(domains) if d not in WEBMAIL]
    handles = [h.lower().lstrip("@") for h in handles if h]
    cur.execute("SELECT kind, value, reason FROM suppressions WHERE (kind = 'email' AND value = ANY(%s)) "
                "OR (kind = 'domain' AND value = ANY(%s)) OR (kind = 'instagram' AND value = ANY(%s)) LIMIT 1",
                [emails, domains, handles])
    row = cur.fetchone()
    return f"{row['value']} ({row['reason'] or 'manuel'})" if row else None


def prospect_suppressed(cur, kind: str, p: dict) -> str | None:
    emails = [p.get("email_contact"), p.get("email_decideur")] if kind == "brand" else [p.get("email")]
    return suppressed(cur, emails=emails, domains=[p.get("domaine")] if kind == "brand" else [],
                      handles=[p.get("instagram_handle")])


def find_prospect(cur, kind: str, ident: dict) -> dict | None:
    table = TABLE[kind][0]
    email, handle = ident.get("email"), ident.get("handle")
    domains = [d for d in (ident.get("domain"), ident.get("email_domain")) if d]
    if email:
        cond = "lower(email_contact) = %s OR lower(email_decideur) = %s" if kind == "brand" else "lower(email) = %s"
        cur.execute(f"SELECT * FROM {table} WHERE {cond} ORDER BY created_at LIMIT 1", [email] * cond.count("%s"))
        row = cur.fetchone()
        if row:
            return row
        cur.execute("SELECT to_regclass('contacts') AS t")
        if cur.fetchone()["t"]:
            col = TABLE[kind][1]
            cur.execute(f"SELECT p.* FROM contacts c JOIN {table} p ON p.id = c.{col} WHERE lower(c.email) = %s "
                        "ORDER BY p.created_at LIMIT 1", [email])
            row = cur.fetchone()
            if row:
                return row
    if kind == "brand" and domains:
        cur.execute("SELECT * FROM brands WHERE lower(domaine) = ANY(%s) ORDER BY created_at LIMIT 1", [domains])
        row = cur.fetchone()
        if row:
            return row
    if handle:
        cur.execute(f"SELECT * FROM {table} WHERE lower(instagram_handle) = %s ORDER BY created_at LIMIT 1", [handle])
        return cur.fetchone()
    return None


def create_prospect(cur, form: dict, ident: dict) -> dict:
    """Lead entrant inconnu : nouvelle fiche, source « formulaire »."""
    if form["target"] == "brand":
        nom = ident.get("nom") or ident.get("domain") or ident.get("email_domain")
        if not nom:
            raise HTTPException(400, {"message": "Indiquez le nom de votre marque.", "question": None})
        cur.execute("INSERT INTO brands (nom, source, status) VALUES (%s, 'formulaire', 'discovered') RETURNING *", [nom])
    else:
        if not ident.get("handle"):
            raise HTTPException(400, {"message": "Indique ton compte Instagram.", "question": None})
        cur.execute("INSERT INTO creators (instagram_handle, source_tag, status) VALUES (%s, 'formulaire', 'discovered') "
                    "ON CONFLICT (instagram_handle) DO NOTHING RETURNING *", [ident["handle"]])
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT * FROM creators WHERE instagram_handle = %s", [ident["handle"]])
            return cur.fetchone()
        return row
    return cur.fetchone()


# ── Report sur la fiche, score, statut, tâche, séquences ──────────────────────

def _log(cur, kind: str, pid, type_: str, body: str):
    cur.execute(f"INSERT INTO activities ({TABLE[kind][1]}, type, body) VALUES (%s, %s, %s)", [str(pid), type_, body])


def _same(a, b) -> bool:
    if isinstance(a, (date, datetime)) or isinstance(b, (date, datetime)):
        return str(a)[:10] == str(b)[:10]
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        try:
            return float(a) == float(b)
        except (TypeError, ValueError):
            return False
    return str(a or "").strip().lower() == str(b or "").strip().lower()


def _values(form: dict, kind: str, answers: dict) -> dict:
    """Valeurs à reporter sur la fiche, champ par champ (avec leur libellé lisible)."""
    out = {}
    for q in form["questions"]:
        m, v = q.get("map"), answers.get(q["id"])
        if not m or v in (None, "", []):
            continue
        if m in TASK_ONLY:
            out[m] = (answer_text(q, v), answer_text(q, v))
        elif m == "montant_estime":
            if q["type"] == "number":
                amount = int(v)
            else:
                o = _option(q, v) or {}
                lo, hi = o.get("min"), o.get("max")
                amount = None if lo is None and hi is None else int(round(((lo or 0) + hi) / 2 / 100) * 100) if hi else int(lo)
            if amount is not None:
                out[m] = (amount, f"{fmt_eur(amount)} ({answer_text(q, v)})" if q["type"] == "range" else fmt_eur(amount))
        elif m == "signature_prevue":
            if q["type"] == "date":
                d = date.fromisoformat(v)
            else:
                o = _option(q, v) or {}
                d = date.today() + timedelta(days=o["days"]) if o.get("days") is not None else None
            if d:
                out[m] = (d, f"{d:%d/%m/%Y} ({answer_text(q, v)})" if q["type"] != "date" else f"{d:%d/%m/%Y}")
        elif m == "followers":
            n = int(v) if q["type"] == "number" else None
            if q["type"] == "range":
                o = _option(q, v) or {}
                n = int(((o.get("min") or 0) + o["max"]) / 2) if o.get("max") else o.get("min")
            if n:
                out[m] = (int(n), f"{int(n):,}".replace(",", " "))
        elif m in ("domaine",):
            d = clean_domain(str(v))
            if d:
                out[m] = (d, d)
        elif m in ("instagram_handle", "tiktok_handle"):
            h = clean_handle(str(v), "instagram" if m == "instagram_handle" else "tiktok")
            if h:
                out[m] = (h, f"@{h}")
        elif m in ("secteur", "niche"):
            if v in DOMAIN_SLUGS:
                out[m] = (v, answer_text(q, v))
        elif m == "contact_role":
            out[m] = (answer_text(q, v), answer_text(q, v))
        else:
            out[m] = (str(v).strip(), str(v).strip())
    return out


def _apply_fields(cur, form: dict, kind: str, p: dict, answers: dict) -> tuple[list, dict]:
    """Remplit les champs vides de la fiche ; une valeur déjà présente est conservée et l'écart est noté."""
    table = TABLE[kind][0]
    vals = _values(form, kind, answers)
    labels = MAPS[kind]
    applied, updates = [], {}

    def offer(field, value, text, label):
        current = p.get(field)
        if current in (None, ""):
            updates[field] = value
            applied.append({"field": field, "label": label, "value": text, "status": "rempli"})
        elif not _same(current, value):
            shown = fmt_eur(current) if field == "montant_estime" else (
                current.strftime("%d/%m/%Y") if isinstance(current, date) else str(current))
            applied.append({"field": field, "label": label, "value": text, "status": "conservé", "current": shown})

    for m, (value, text) in vals.items():
        if m in TASK_ONLY or m == "contact_role":
            continue
        if m == "contact_nom" and kind == "brand":
            parts = value.split()
            offer("prenom_decideur", parts[0][:80], parts[0], "Prénom du contact")
            if len(parts) > 1:
                offer("nom_decideur", " ".join(parts[1:])[:120], " ".join(parts[1:]), "Nom du contact")
            continue
        if m == "domaine" and not p.get("domaine"):
            cur.execute("SELECT 1 FROM brands WHERE lower(domaine) = %s AND id <> %s", [value, str(p["id"])])
            if cur.fetchone():
                applied.append({"field": m, "label": labels[m][0], "value": text, "status": "conservé",
                                "current": "site déjà utilisé par une autre fiche"})
                continue
        if m == "instagram_handle" and kind == "creator":
            continue                                 # c'est l'identifiant de la fiche : jamais changé
        if m == "tiktok_handle" and kind == "creator" and not p.get("tiktok_handle"):
            cur.execute("SELECT 1 FROM creators WHERE lower(tiktok_handle) = %s AND id <> %s", [value.lower(), str(p["id"])])
            if cur.fetchone():
                applied.append({"field": m, "label": labels[m][0], "value": text, "status": "conservé",
                                "current": "compte TikTok déjà sur une autre fiche"})
                continue
        offer(m, value, text, labels[m][0])
    if updates:
        sets = ", ".join(f"{k} = %s" for k in updates)
        cur.execute(f"UPDATE {table} SET {sets} WHERE id = %s", list(updates.values()) + [str(p["id"])])
    # Rôle du contact : dans la table des contacts quand elle existe, toujours dans le journal
    role = vals.get("contact_role", (None,))[0]
    if role:
        applied.append({"field": "contact_role", "label": "Rôle du contact", "value": role, "status": "journal"})
        _save_contact(cur, kind, p, vals, role)
    return applied, vals


def _save_contact(cur, kind: str, p: dict, vals: dict, role: str):
    cur.execute("SELECT to_regclass('contacts') AS t")
    if not cur.fetchone()["t"]:
        return
    col = TABLE[kind][1]
    email = (vals.get("email_decideur") or vals.get("email") or (None,))[0]
    nom = (vals.get("contact_nom") or vals.get("nom") or (None,))[0] if kind == "brand" else (vals.get("nom") or (None,))[0]
    tel = (vals.get("telephone") or (None,))[0]
    try:
        cur.execute("SAVEPOINT form_contact")
        if email:
            cur.execute(f"SELECT id FROM contacts WHERE {col} = %s AND lower(email) = %s LIMIT 1", [str(p["id"]), email])
            row = cur.fetchone()
            if row:
                cur.execute("UPDATE contacts SET role = COALESCE(NULLIF(role, ''), %s), nom = COALESCE(nom, %s), "
                            "telephone = COALESCE(telephone, %s) WHERE id = %s", [role, nom, tel, row["id"]])
                cur.execute("RELEASE SAVEPOINT form_contact")
                return
        cur.execute(f"SELECT 1 FROM contacts WHERE {col} = %s AND principal", [str(p["id"])])
        principal = cur.fetchone() is None
        cur.execute(f"INSERT INTO contacts ({col}, nom, role, email, telephone, source, principal) "
                    "VALUES (%s, %s, %s, %s, %s, 'formulaire', %s)", [str(p["id"]), nom, role, email, tel, principal])
        cur.execute("RELEASE SAVEPOINT form_contact")
    except Exception:
        cur.execute("ROLLBACK TO SAVEPOINT form_contact")   # table des contacts d'un autre format : le journal suffit


def is_hot(form: dict, s: int | None) -> bool:
    st = form.get("settings") or {}
    alerte = st.get("alerte") or "score"
    if alerte == "toujours":
        return True
    if alerte == "jamais" or s is None:
        return False
    return s >= int(st.get("seuil") if st.get("seuil") is not None else 60)


def after_submit(cur, form: dict, kind: str, p: dict, answers: dict, source: str, link_id=None, excluded: str | None = None,
                 created_new: bool = False, consent=None, iph=None, duration=None) -> dict:
    """Tout ce qu'une réponse déclenche, dans la même transaction."""
    col = TABLE[kind][1]
    pid = str(p["id"])
    s = score(form["questions"], answers)
    hot = is_hot(form, s) and not excluded
    applied, vals = _apply_fields(cur, form, kind, p, answers)
    cur.execute(
        f"INSERT INTO form_submissions (form_id, link_id, {col}, form_titre, target, source, answers, questions, score, hot, "
        "applied, created_new, excluded, consent, ip_hash, duration_s) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        [str(form["id"]), str(link_id) if link_id else None, pid, form["titre"], form["target"], source,
         json.dumps(answers), json.dumps(form["questions"]), s, hot, json.dumps(applied, default=str), created_new,
         excluded, consent, iph, duration])
    sub = cur.fetchone()

    # Journal : réponses principales et ce qui a été reporté sur la fiche
    key = [f"{d['label'].rstrip(' ?')} : {d['text']}" for d in display(form["questions"], answers)
           if d["type"] in ("single", "range", "multiple")][:4]
    head = f"Formulaire « {form['titre']} » rempli" + (" (lien public)" if source == "public" else "")
    _log(cur, kind, pid, "form", head + (f" · score {s}/100" if s is not None else "") + (" · " + " · ".join(key) if key else ""))
    kept = [a for a in applied if a["status"] == "conservé"]
    for a in kept:
        _log(cur, kind, pid, "form", f"Formulaire : {a['label'].lower()} indiqué « {a['value']} », valeur de la fiche conservée ({a['current']})")
    if "contact_role" in vals:
        _log(cur, kind, pid, "form", f"Formulaire : rôle du contact « {vals['contact_role'][0]} »")
    if excluded:
        _log(cur, kind, pid, "form", f"Dans la liste d'exclusion ({excluded}) : ni tâche ni relance automatique")
        return sub

    # Les relances s'arrêtent : la personne a répondu (comme une réponse par email)
    cur.execute(f"UPDATE prospect_sequences SET status = 'replied' WHERE {col} = %s AND status = 'active' RETURNING id", [pid])
    stopped = len(cur.fetchall())
    if stopped:
        _log(cur, kind, pid, "sequence", f"Formulaire rempli : {stopped} séquence{'s' if stopped > 1 else ''} arrêtée{'s' if stopped > 1 else ''}")

    # Statut : au moins « Répondu » (un client signé ou inscrit garde son statut ; un perdu revient s'il est chaud)
    cur.execute(f"SELECT status FROM {TABLE[kind][0]} WHERE id = %s", [pid])
    old = cur.fetchone()["status"]
    if STATUS_RANK.get(old, 0) < STATUS_RANK["replied"] and (old != "lost" or hot):
        cur.execute(f"UPDATE {TABLE[kind][0]} SET status = 'replied' WHERE id = %s", [pid])
        _log(cur, kind, pid, "status", f"Statut : {STATUS_FR.get(old, old)} → {STATUS_FR['replied']} (formulaire rempli)")

    # Lead chaud : tâche du jour, avec la préférence et le créneau indiqués
    if hot:
        base = ((form.get("settings") or {}).get("tache") or "Rappeler sous 24 h").strip()
        extra = []
        if "contact_pref" in vals:
            extra.append(f"préfère : {vals['contact_pref'][0].lower()}")
        if "creneau" in vals:
            extra.append(vals["creneau"][0])
        title = f"{base} : {form['titre']}" + (f", score {s}/100" if s is not None else "") + (f" ({', '.join(extra)})" if extra else "")
        cur.execute(f"SELECT 1 FROM tasks WHERE {col} = %s AND done_at IS NULL AND title LIKE %s", [pid, f"{base} : {form['titre']}%"])
        if not cur.fetchone():
            cur.execute(f"INSERT INTO tasks ({col}, title, due_date) VALUES (%s, %s, CURRENT_DATE)", [pid, title[:200]])
    return sub


def form_public_view(form: dict) -> dict:
    st = form.get("settings") or {}
    return {"id": form["id"], "titre": form["titre"], "intro": form.get("intro"), "target": form["target"],
            "questions": public_questions(form["questions"]), "fin": st.get("fin") or "Merci, c'est bien reçu.",
            "rendez_vous": st.get("rendez_vous") or None, "rgpd": rgpd(form["target"]),
            "tutoiement": form["target"] == "creator"}
