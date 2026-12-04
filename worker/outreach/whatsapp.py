"""Étape « WhatsApp » d'une séquence : rien n'est envoyé automatiquement par défaut.

L'API WhatsApp Business exige le consentement préalable du destinataire, et vérifier qu'un numéro est inscrit
à WhatsApp est contraire à ses conditions. À l'échéance de l'étape, on crée donc une tâche « À faire » avec
le lien wa.me prérempli : un humain relit le message et l'envoie depuis son téléphone, puis le note dans la fiche.
Exception : l'étape coche « envoyer automatiquement », la marque (B2B) a publié un numéro WhatsApp et un compte
WhatsApp est connecté par Unipile → envoi par outreach/unipile_send.py. Les créateurs restent toujours manuels.
"""
import logging

from database import creator_label, execute, fetchall, log_activity
from textutils import is_fr_mobile, phone_e164, render, wa_link

logger = logging.getLogger(__name__)


def target_number(kind: str, p: dict) -> tuple[str | None, bool]:
    """(numéro E.164, publié comme WhatsApp ?). Ordre : WhatsApp publié (fiche, contact principal, autres contacts),
    puis un mobile français (WhatsApp possible, non vérifié). Copie : dashboard/src/lib/whatsapp.js (whatsappTarget)."""
    col = "brand_id" if kind == "brand" else "creator_id"
    contacts = fetchall(f"SELECT whatsapp, telephone FROM contacts WHERE {col} = %s ORDER BY principal DESC, created_at",
                        [p["id"]])
    for n in [p.get("whatsapp")] + [c["whatsapp"] for c in contacts]:
        if phone_e164(n):
            return phone_e164(n), True
    for n in [p.get("telephone")] + [c["telephone"] for c in contacts]:
        if is_fr_mobile(n):
            return phone_e164(n), False
    return None, False


def whatsapp_steps(limit: int = 100) -> int:
    """Étapes WhatsApp arrivées à échéance → une tâche avec le lien prérempli. Renvoie le nombre de tâches créées."""
    from outreach import sequences as seqs
    rows = fetchall(
        """SELECT ps.*, row_to_json(s) AS seq, row_to_json(b) AS brand, row_to_json(c) AS creator
           FROM prospect_sequences ps
           JOIN sequences s ON s.id = ps.sequence_id AND s.active
           LEFT JOIN brands b ON b.id = ps.brand_id LEFT JOIN creators c ON c.id = ps.creator_id
           WHERE ps.status = 'active' AND ps.next_send_at <= NOW()
             AND s.steps -> ps.current_step ->> 'canal' = 'whatsapp'
           ORDER BY ps.next_send_at LIMIT %s""", [limit])
    created = 0
    for ps in rows:
        kind, p = ("brand", ps["brand"]) if ps["brand"] else ("creator", ps["creator"])
        steps, idx = ps["seq"]["steps"], ps["current_step"]
        if not p or p["status"] in seqs.CLOSED:
            execute("UPDATE prospect_sequences SET status = 'stopped' WHERE id = %s", [ps["id"]])
            continue
        from outreach.unipile_send import wa_auto
        if wa_auto(ps, steps[idx], kind, p):     # option « envoyer automatiquement » + compte WhatsApp connecté
            continue                             # → envoyé par Unipile (outreach/unipile_send.py)
        if not seqs._claim(ps):
            continue
        why = seqs.excluded(kind, p, seqs.prospect_email(kind, p))
        if why:
            seqs._stop(kind, ps, p, why)
            continue
        name = p.get("nom") if kind == "brand" else creator_label(p)
        number, published = target_number(kind, p)
        if not number:
            log_activity(kind, p["id"], "sequence", "Étape WhatsApp passée : aucun WhatsApp publié ni mobile connu")
            seqs._advance(ps, steps, idx)
            continue
        text = render(steps[idx].get("body", ""), seqs.variables(kind, p))
        title = f"WhatsApp : écrire à {name}" + ("" if published else " (mobile, WhatsApp non vérifié)")
        col = "brand_id" if kind == "brand" else "creator_id"
        execute(f"INSERT INTO tasks ({col}, title, link) VALUES (%s, %s, %s)", [p["id"], title[:200], wa_link(number, text)])
        log_activity(kind, p["id"], "sequence", "Étape WhatsApp : message prérempli ajouté aux tâches, à envoyer à la main")
        seqs._advance(ps, steps, idx)
        created += 1
    if created:
        logger.info(f"Étapes WhatsApp : {created} tâche(s) créée(s)")
    return created
