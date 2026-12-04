"""« Suggérer une réponse » : brouillon rédigé par l'IA gratuite (llm.ask_json), à la demande, depuis la boîte de réception.

L'API ne peut pas appeler l'IA elle-même (clés et fournisseurs côté robot) : elle marque la conversation
« suggestion en attente » (conversation_state.suggestion_status = 'pending') et demande le job « suggest_replies ».
Le robot le lance dans les 10 secondes (scheduler._tick), écrit le brouillon, et le dashboard le récupère.

Ce qui part chez le fournisseur d'IA : le type de prospect, son prénom et le nom de la marque, son domaine,
et le texte des derniers échanges, sans adresse email, lien ni numéro (scrub), sans notre pied de message.
"""
import logging
import re

import llm
from database import execute, fetchall, fetchone
from domains import DOMAINS
from enrichment.ai import EMOJI, scrub

logger = logging.getLogger(__name__)

SYSTEM = """Tu es chargé de la relation avec les marques et les créateurs chez Fitted (fitted.fr), une plateforme française qui met en relation des marques avec des micro-influenceurs vérifiés (5 000 à 100 000 abonnés) pour des collaborations rémunérées, encadrées par un contrat écrit. L'inscription des créateurs est gratuite.
Rédige la prochaine réponse de Fitted dans cette conversation :
- en français, 90 mots au plus, ton chaleureux et professionnel, sans emoji ;
- vouvoiement pour une marque, tutoiement pour un créateur ;
- commence par « Bonjour <prénom>, » pour une marque ou « Salut <prénom>, » pour un créateur (sans prénom : « Bonjour, » / « Salut, ») ;
- réponds précisément à ce que la personne a écrit en dernier, puis termine par une seule question ou une proposition concrète (un créneau, des profils, le lien d'inscription) ;
- n'invente aucun tarif, chiffre, nom de client, date ou résultat ; pour les tarifs, propose d'en parler ou un devis ;
- pas d'objet, pas de signature (elle est ajoutée automatiquement).
Réponds uniquement en JSON : {"reponse": "..."}"""

PER_RUN = 5
FOOTER_HINTS = ("répondez simplement STOP", "réponds simplement STOP", "sources publiques", "profil public ou de ton site")


def _clean(text: str, signature: str = "") -> str:
    """Corps d'un message, sans citation, sans notre pied ni notre signature, sans coordonnées."""
    from outreach.replies import strip_quoted
    lines = [l for l in strip_quoted(text or "").split("\n") if not any(h in l for h in FOOTER_HINTS)]
    t = "\n".join(lines)
    for sig in [s.strip() for s in (signature or "").split("\n") if len(s.strip()) > 2]:
        t = t.replace(sig, "")
    return scrub(re.sub(r"\n{3,}", "\n\n", t)).strip()[:900]


def build_prompt(kind: str, p: dict, messages: list[dict], signature: str = "") -> str:
    domaine = p.get("secteur") if kind == "brand" else p.get("niche")
    label = (DOMAINS.get(domaine) or {}).get("label", "") if domaine else ""
    if kind == "brand":
        who = f"Une marque, « {scrub(p.get('nom') or '')} » (vouvoiement)"
        prenom = p.get("prenom_decideur") or ""
    else:
        who = "Un créateur ou une créatrice de contenu sur Instagram (tutoiement)"
        first = ((p.get("nom") or "").split() or [""])[0]
        prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    lines = [f"Interlocuteur : {who}", f"Prénom : {prenom or 'inconnu'}"]
    if label:
        lines.append(f"Domaine : {label}")
    lines.append("Derniers échanges, du plus ancien au plus récent :")
    for m in messages[-5:]:
        body = _clean(m.get("body") or "", signature)
        if not body:
            continue
        who_said = "Fitted" if m["direction"] == "outbound" else ("La marque" if kind == "brand" else "Le créateur")
        canal = {"email": "email", "instagram_dm": "DM Instagram", "whatsapp": "WhatsApp"}.get(m.get("type"), m.get("type") or "")
        lines.append(f"--- {who_said} ({canal}) :\n{body}")
    return "\n".join(lines)


def clean_suggestion(text) -> str | None:
    if not isinstance(text, str):
        return None
    t = EMOJI.sub("", text).replace("\r", "").strip().strip('"').strip()
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t[:2000] if len(t) >= 20 else None


def suggest_one(row: dict, client=None) -> None:
    kind, col, table = ("brand", "brand_id", "brands") if row.get("brand_id") else ("creator", "creator_id", "creators")
    pid = row[col]
    p = fetchone(f"SELECT * FROM {table} WHERE id = %s", [pid]) or {}
    msgs = fetchall(f"SELECT type, direction, body FROM messages WHERE {col} = %s AND body IS NOT NULL "
                    "AND COALESCE(sentiment, '') NOT IN ('bounce') ORDER BY COALESCE(sent_at, created_at) DESC LIMIT 5", [pid])[::-1]
    from outreach.mailer import load_config
    try:
        signature = (load_config() or {}).get("signature") or ""
    except Exception:
        signature = ""
    user = build_prompt(kind, p, msgs, signature)
    try:
        data = llm.ask_json(SYSTEM, user, max_tokens=700, client=client)
    except llm.LLMUnavailable as e:
        execute("UPDATE conversation_state SET suggestion_status = 'failed', suggestion_error = %s, updated_at = NOW() "
                "WHERE id = %s", [str(e)[:300], row["id"]])
        return
    text = clean_suggestion(data.get("reponse") if isinstance(data, dict) else None)
    if not text:
        execute("UPDATE conversation_state SET suggestion_status = 'failed', suggestion_error = %s, updated_at = NOW() "
                "WHERE id = %s", ["Réponse de l'IA illisible : réessaie dans un instant", row["id"]])
        return
    execute("UPDATE conversation_state SET suggestion = %s, suggestion_status = 'done', suggestion_error = NULL, "
            "suggestion_at = NOW(), updated_at = NOW() WHERE id = %s", [text, row["id"]])


def suggest_replies(client=None) -> int:
    """Traite les demandes de suggestion en attente (les plus anciennes d'abord)."""
    rows = fetchall("SELECT * FROM conversation_state WHERE suggestion_status = 'pending' ORDER BY updated_at LIMIT %s",
                    [PER_RUN])
    for row in rows:
        try:
            suggest_one(row, client=client)
        except Exception as e:
            logger.exception("Suggestion de réponse en échec")
            execute("UPDATE conversation_state SET suggestion_status = 'failed', suggestion_error = %s WHERE id = %s",
                    [f"Erreur inattendue : {e}"[:300], row["id"]])
    return len(rows)
