"""Identité légale d'une marque : raison sociale, SIREN / SIRET, siège, dirigeant.

Source : l'API publique « Recherche d'entreprises » de l'État (recherche-entreprises.api.gouv.fr), gratuite et
sans clé, limitée à 7 requêtes par seconde : on reste sous 4 par seconde, tous fils confondus.
Rapprochement prudent :
1. par le SIREN (ou SIRET, ou n° de TVA) écrit sur le site, mentions légales comprises : sûr ;
2. sinon par le nom ET le code postal, et seulement si un seul résultat porte exactement ce nom ;
3. sans code postal, on ne devine rien.
"""
import logging
import re
import threading
import time
import unicodedata

import httpx

from config import USER_AGENT

logger = logging.getLogger(__name__)

API_URL = "https://recherche-entreprises.api.gouv.fr/search"
MIN_INTERVAL = 0.25            # 4 requêtes par seconde au plus (limite publiée : 7)
_lock = threading.Lock()
_last = [0.0]

# « SIREN : 123 456 789 », « RCS Lyon 123 456 789 », « SIRET 123 456 789 00012 », « TVA FR 12 123456789 »
SIREN_RE = re.compile(
    r"(?:siren|siret|r\.?\s?c\.?\s?s\.?|registre du commerce[^0-9]{0,40}?|immatricul[ée]+e?[^0-9]{0,40}?)"
    r"[^0-9]{0,40}?(\d{3}[\s. ]?\d{3}[\s. ]?\d{3})(?:[\s. ]?(\d{5}))?\b"
    r"|\bFR[\s. ]?\d{2}[\s. ]?(\d{3}[\s. ]?\d{3}[\s. ]?\d{3})\b", re.I)
LEGAL_HINTS = ("mentions-legales", "mentions_legales", "mentions-légales", "legal-notice", "legal", "mentions", "cgv",
               "conditions-generales")
CHIEF = ("président", "presidente", "gérant", "gerante", "directeur général", "directrice générale", "dirigeant")


def luhn_ok(number: str) -> bool:
    """Clé de contrôle d'un SIREN / SIRET (algorithme de Luhn). La Poste est l'exception connue."""
    if not number.isdigit() or len(number) not in (9, 14):
        return False
    if number.startswith("356000000"):
        return True
    total = 0
    for i, ch in enumerate(reversed(number)):
        d = int(ch) * (2 if i % 2 else 1)
        total += d - 9 if d > 9 else d
    return total % 10 == 0


def find_siren(text: str) -> tuple[str | None, str | None]:
    """(SIREN, SIRET) écrits sur une page, contrôle de Luhn compris ; (None, None) sinon."""
    for m in SIREN_RE.finditer(text or ""):
        siren = re.sub(r"\D", "", m.group(1) or m.group(3) or "")
        if len(siren) != 9 or not luhn_ok(siren) or siren == "000000000":
            continue
        siret = siren + m.group(2) if m.group(2) else None
        return siren, siret if siret and luhn_ok(siret) else None
    return None, None


def legal_links(links: list[str]) -> list[str]:
    """Pages de mentions légales parmi les liens d'une page (les plus probables d'abord)."""
    scored = []
    for url in links:
        low = url.lower()
        rank = next((i for i, h in enumerate(LEGAL_HINTS) if h in low), None)
        if rank is not None and url not in [u for _, u in scored]:
            scored.append((rank, url))
    return [u for _, u in sorted(scored)][:2]


def fold(text) -> str:
    t = unicodedata.normalize("NFD", str(text or "").lower())
    t = re.sub("[̀-ͯ]", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


LEGAL_FORMS = re.compile(r"\b(sas|sasu|sarl|eurl|sa|sci|snc|selarl|scop|ei|eirl|micro entreprise|societe|ste)\b")


def _names(c: dict) -> set[str]:
    siege = c.get("siege") or {}
    names = [c.get("nom_complet"), c.get("nom_raison_sociale"), c.get("sigle"), siege.get("nom_commercial")]
    names += siege.get("liste_enseignes") or []
    out = set()
    for n in names:
        raw = str(n or "")
        # « MAISON LUNE (LUNE PARIS) » : la raison sociale et le nom entre parenthèses comptent chacun
        for part in [re.sub(r"\(.*?\)", " ", raw)] + re.findall(r"\((.*?)\)", raw):
            f = re.sub(r"\s+", " ", LEGAL_FORMS.sub(" ", fold(part))).strip()
            if f:
                out.add(f)
    return out


def _get(client: httpx.Client, params: dict) -> list[dict] | None:
    """Une requête, à 4 par seconde au plus ; 429 : une pause puis un seul nouvel essai. None si l'API ne répond pas."""
    for attempt in (1, 2):
        with _lock:
            wait = _last[0] + MIN_INTERVAL - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.monotonic()
        try:
            r = client.get(API_URL, params={**params, "per_page": 5}, timeout=15, headers={"User-Agent": USER_AGENT})
        except httpx.HTTPError as e:
            logger.info(f"Recherche d'entreprises injoignable : {e}")
            return None
        if r.status_code == 429 and attempt == 1:
            time.sleep(1.5)
            continue
        if r.status_code != 200:
            return None
        try:
            data = r.json()
        except ValueError:
            return None
        return data.get("results") if isinstance(data, dict) and isinstance(data.get("results"), list) else None
    return None


def by_siren(client: httpx.Client, siren: str) -> dict | None:
    results = _get(client, {"q": siren}) or []
    return next((c for c in results if c.get("siren") == siren), None)


def by_name(client: httpx.Client, nom: str, code_postal: str | None) -> dict | None:
    """Rapprochement par nom : seulement avec un code postal, et un seul résultat portant exactement ce nom."""
    target = LEGAL_FORMS.sub(" ", fold(nom)).strip()
    target = re.sub(r"\s+", " ", target)
    if not code_postal or not re.fullmatch(r"\d{5}", str(code_postal)) or len(target) < 3:
        return None
    results = _get(client, {"q": nom, "code_postal": code_postal, "etat_administratif": "A"}) or []
    exact = [c for c in results if target in _names(c)]
    return exact[0] if len(exact) == 1 else None


def _dirigeant(c: dict) -> tuple[str | None, str | None, str | None]:
    """(libellé « Prénom Nom, Président », prénom, nom) du dirigeant principal (personne physique d'abord)."""
    people = [d for d in c.get("dirigeants") or [] if isinstance(d, dict)]
    people.sort(key=lambda d: (d.get("type_dirigeant") != "personne physique",
                               not any(k in fold(d.get("qualite")) for k in map(fold, CHIEF))))
    for d in people:
        if d.get("type_dirigeant") == "personne physique" and d.get("nom"):
            prenom = (d.get("prenoms") or "").split(" ")[0].split(",")[0].strip().title() or None
            nom = d["nom"].title()
            qualite = (d.get("qualite") or "").strip()
            label = " ".join(x for x in (prenom, nom) if x) + (f", {qualite}" if qualite and qualite.lower() != "autre" else "")
            return label, prenom, nom
        if d.get("denomination"):
            qualite = (d.get("qualite") or "").strip()
            return d["denomination"].title() + (f", {qualite}" if qualite and qualite.lower() != "autre" else ""), None, None
    return None, None, None


def _title(text: str | None) -> str | None:
    if not text:
        return None
    return text.title() if text.isupper() else text


def legal_fields(c: dict) -> dict:
    """Champs de la fiche marque tirés d'un résultat de l'API (vides retirés)."""
    from sources.brands import EFFECTIFS
    siege = c.get("siege") or {}
    label, prenom, nom = _dirigeant(c)
    out = {
        "siren": c.get("siren"),
        "siret": siege.get("siret"),
        "raison_sociale": _title(c.get("nom_raison_sociale") or c.get("nom_complet")),
        "adresse_siege": _title(siege.get("adresse")),
        "dirigeant": label,
        "prenom_decideur": prenom, "nom_decideur": nom,
        "code_naf": (c.get("activite_principale") or "")[:6] or None,
        "date_creation": c.get("date_creation"),
        "ville": _title(siege.get("libelle_commune")),
        "code_postal": siege.get("code_postal"),
        "effectif": EFFECTIFS.get(str(c.get("tranche_effectif_salarie") or siege.get("tranche_effectif_salarie") or "")),
    }
    return {k: v for k, v in out.items() if v}


def lookup(client: httpx.Client, siren: str | None, nom: str | None, code_postal: str | None) -> dict:
    """Identité légale : par SIREN si on l'a, sinon par nom + code postal. {} si rien de sûr."""
    try:
        c = by_siren(client, siren) if siren else by_name(client, nom or "", code_postal)
    except Exception as e:                      # l'enrichissement du site ne doit jamais tomber pour ça
        logger.info(f"Recherche d'entreprises : {e}")
        return {}
    return legal_fields(c) if c else {}
