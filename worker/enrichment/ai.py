"""Analyse des prospects par IA gratuite : adéquation sur 100, raison en une phrase,
première phrase personnalisée et, si besoin, domaine deviné.

On n'envoie que des informations publiques de la fiche (nom, bio, site, chiffres) :
jamais d'email, de téléphone ni le contenu des échanges.
"""
import json
import logging
import re

import llm
from database import execute, fetchall
from domains import DOMAINS

logger = logging.getLogger(__name__)

BATCH = 5           # prospects par question
PER_RUN = 30        # prospects analysés par passage (les quotas gratuits sont bas)

SYSTEM = """Tu es le responsable commercial de Fitted (fitted.fr), une plateforme française qui met en relation des marques avec des micro-influenceurs vérifiés (5 000 à 100 000 abonnés) pour des collaborations rémunérées.
Pour chaque prospect fourni, tu rends :
- "score" : entier de 0 à 100. Pour une marque : probabilité qu'elle achète une campagne avec des micro-influenceurs (marque grand public française, vend en ligne, a besoin de visibilité sur Instagram/TikTok, budget plausible). Pour un créateur : intérêt pour Fitted (vrai créateur de contenu actif, audience française, contenu soigné, ouvert aux collaborations ; un commerce, un média ou un compte inactif = score bas).
- "raison" : une phrase courte en français qui justifie le score, à partir des faits fournis uniquement.
- "accroche" : la première phrase d'un message de prospection, en français, personnelle et précise, sans point final, sans emoji, sans flatterie creuse. Vouvoiement pour une marque, tutoiement pour un créateur. Elle ne cite QUE des faits présents dans la fiche (jamais de chiffre ou d'événement inventé).
- "domaine" : l'identifiant du domaine le plus proche parmi la liste fournie, ou null.
Réponds uniquement par un tableau JSON : [{"id": "...", "score": 0, "raison": "...", "accroche": "...", "domaine": "..."}]."""

BRAND_FIELDS = ["nom", "secteur", "domaine", "description", "categorie", "ville", "instagram_handle", "instagram_followers",
                "est_ecommerce", "plateforme", "a_pub_meta", "nb_pubs_meta", "effectif", "chiffre_affaires", "note_google"]
CREATOR_FIELDS = ["instagram_handle", "nom", "niche", "bio", "followers", "engagement_rate", "avg_views", "ville", "pays",
                  "categorie", "marques_partenaires", "hashtags", "posts_par_semaine", "part_reels", "est_business",
                  "tiktok_handle", "tiktok_followers", "tiktok_engagement", "tiktok_avg_views", "tiktok_posts_semaine"]

EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿️]")
# Une bio contient souvent un email, un numéro ou un lien : on les retire avant d'envoyer la fiche à l'IA.
PRIVATE = [
    re.compile(r"[\w.+-]+\s*(?:@|\(at\)|\[at\]|\s+at\s+)\s*[\w-]+(?:\s*(?:\.|\(dot\)|\[dot\])\s*[\w-]+)+", re.I),
    re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:fr|com|net|org|io|co|shop|store|be|ch|eu|me|link|ee|bio)(?:/\S*)?\b", re.I),
    re.compile(r"(?:\+|00)\d[\d .-]{7,}\d|\b0\d(?:[ .-]?\d{2}){4}\b"),
]


def scrub(text: str) -> str:
    for rx in PRIVATE:
        text = rx.sub("[retiré]", text)
    return text


def _card(kind: str, p: dict) -> dict:
    fields = BRAND_FIELDS if kind == "brand" else CREATOR_FIELDS
    card = {"id": str(p["id"])}
    for f in fields:
        v = p.get(f)
        if v in (None, "", [], False):
            continue
        if f == "bio" and isinstance(v, str):
            v = scrub(v)[:300]
        if f == "description" and isinstance(v, str):
            v = scrub(v)[:400]
        card[f] = float(v) if hasattr(v, "as_integer_ratio") and not isinstance(v, (int, bool)) else v
    return card


def clean_hook(text) -> str | None:
    if not isinstance(text, str):
        return None
    t = EMOJI.sub("", text).strip().strip('"').strip()
    t = re.sub(r"\s+", " ", t).rstrip(".!")
    if not 15 <= len(t) <= 240 or "{" in t or "http" in t:
        return None
    return t


def _apply(kind: str, batch: list[dict], answers) -> int:
    table, dom_col = ("brands", "secteur") if kind == "brand" else ("creators", "niche")
    by_id = {str(p["id"]): p for p in batch}
    done = 0
    for a in answers if isinstance(answers, list) else []:
        if not isinstance(a, dict) or str(a.get("id")) not in by_id:
            continue
        p = by_id.pop(str(a["id"]))
        try:
            score = max(0, min(100, int(round(float(a.get("score"))))))
        except (TypeError, ValueError):
            score = None
        raison = a.get("raison") if isinstance(a.get("raison"), str) else None
        domaine = a.get("domaine") if a.get("domaine") in DOMAINS else None
        execute(f"UPDATE {table} SET score_ia = %s, analyse_ia = %s, accroche_ia = %s, analysed_at = NOW(), "
                f"{dom_col} = COALESCE({dom_col}, %s) WHERE id = %s",
                [score, (raison or "").strip()[:300] or None, clean_hook(a.get("accroche")), domaine, p["id"]])
        done += 1
    return done


def analyse(limit: int = PER_RUN, client=None) -> int:
    """Analyse les prospects jamais analysés (ou modifiés depuis), les meilleurs d'abord."""
    if not llm.available():
        return 0
    domains = ", ".join(f"{k} ({v['label']})" for k, v in DOMAINS.items())
    total = 0
    for kind, table in (("brand", "brands"), ("creator", "creators")):
        rows = fetchall(
            f"SELECT * FROM {table} WHERE status NOT IN ('lost', 'signed', 'registered') "
            f"AND (analysed_at IS NULL OR analysed_at < updated_at - interval '7 days') "
            f"ORDER BY analysed_at NULLS FIRST, score DESC LIMIT %s", [limit // 2])
        for i in range(0, len(rows), BATCH):
            batch = rows[i:i + BATCH]
            user = (f"Type de prospects : {'marques' if kind == 'brand' else 'créateurs de contenu'}\n"
                    f"Domaines possibles : {domains}\n"
                    "Fiches :\n" + json.dumps([_card(kind, p) for p in batch], ensure_ascii=False, default=str))
            try:
                answers = llm.ask_json(SYSTEM, user, client=client)
            except llm.LLMUnavailable as e:
                logger.info(f"Analyse IA arrêtée : {e}")
                return total
            total += _apply(kind, batch, answers)
    if total:
        logger.info(f"Analyse IA : {total} prospect(s)")
    return total
