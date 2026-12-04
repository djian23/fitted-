"""Séquences : inscription automatique des prospects qualifiés, envois et relances."""
import logging
import math
import random
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from config import DEFAULT_DAILY_EMAILS, MAX_DMS_PER_DAY
from database import creator_label, execute, fetchall, fetchone, log_activity, save_message
from domains import DOMAINS
from outreach.mailer import MailError, compose, get_mailer, load_config
from textutils import render
from errorlog import ctx

logger = logging.getLogger(__name__)

CLOSED = ("replied", "meeting", "signed", "registered", "lost")
# Pied ajouté à chaque email de séquence : origine des coordonnées (recommandation CNIL) puis opposition.
# Formules STABLES, une par ligne : outreach/replies.py doit retirer ces lignes (FOOTER_LINES) d'une réponse
# avant de la classer, pour que notre propre « STOP » cité ne soit jamais pris pour une désinscription.
# Elles évitent volontairement les tournures repérées comme négatives (« ne plus recevoir », « désinscri »…).
OPT_OUT = "Si vous ne souhaitez plus recevoir de messages de Fitted, répondez simplement STOP."
OPT_OUT_CREATOR = "Si tu ne veux plus recevoir de messages de Fitted, réponds simplement STOP."
ORIGIN = {"brand": "Votre adresse professionnelle a été trouvée ou déduite à partir de sources publiques (site, réseaux sociaux, registre des entreprises).",
          "creator": "Tes coordonnées proviennent de ton profil public ou de ton site."}
FOOTER_LINES = (ORIGIN["brand"], OPT_OUT, ORIGIN["creator"], OPT_OUT_CREATOR)


def prospect_email(kind: str, p: dict) -> str | None:
    return (p.get("email_decideur") or p.get("email_contact")) if kind == "brand" else p.get("email")


# ── Accroche par règles ───────────────────────────────────────────────────────
# Copie exacte dans dashboard/src/lib/templates.js (accroche) : toute modification se fait dans les deux fichiers.
# Signaux repérés sur la fiche (texte replié : minuscules, sans accents), du plus parlant au moins parlant.
BRAND_SIGNALS = [
    (r"\b(programme ambassad|devenir ambassad)", "propose un programme ambassadeur"),
    (r"\b(collab|ugc|influenceu|ambassad|createurs bienvenus)", "parle déjà de collaborations avec des créateurs"),
    (r"\bnouvelle collection", "présente une nouvelle collection"),
    (r"\bprecommande", "propose des précommandes"),
    (r"\bedition limitee", "propose une édition limitée"),
    (r"\b(lancement|bientot disponible|drop)\b", "prépare un lancement"),
    (r"\bnouveaute", "présente des nouveautés"),
    (r"\bcodes? promo", "propose déjà des codes promo"),
    (r"\boffre de bienvenue", "propose une offre de bienvenue"),
    (r"\bparrainage", "a un programme de parrainage"),
    (r"\bnouvelle boutique", "annonce une nouvelle boutique"),
    (r"\b(nous recrutons|on recrute|rejoignez l equipe)", "recrute"),
    (r"\blevee de fonds", "annonce une levée de fonds"),
    (r"\b(ulule|kisskiss)", "a fait appel au financement participatif"),
    (r"\bfaite?s? main\b", "mise sur le fait main"),
    (r"\b(made in france|fabrique en france|fabrication francaise)", "met en avant la fabrication française"),
    (r"\bartisanale?s?\b", "mise sur un savoir-faire artisanal"),
    (r"\b(slow fashion|eco ?responsable)", "met en avant une démarche éco-responsable"),
    (r"\bvegan", "propose des produits vegan"),
    (r"\bbio\b", "met en avant le bio"),
]
CREATOR_SIGNALS = [
    (r"\bcodes? promo", "J'ai vu que tu partages déjà des codes promo avec ta communauté"),
    (r"\b(collab|partenariat|kit media|media kit|contact pro|booking)", "J'ai vu que les collaborations font déjà partie de ton activité"),
]
SHOP_PLATFORMS = ("Shopify", "WooCommerce", "PrestaShop", "Wix", "Squarespace", "WiziShop", "Magento", "BigCommerce", "Webflow")
# Hashtags trop génériques pour dire quelque chose du contenu
GENERIC_TAGS = set(
    "love instagood photooftheday picoftheday instadaily instamood instagram insta explore explorepage fyp foryou "
    "viral trending reels reel happy beautiful style fashion ootd selfie moi nofilter follow followme like4like "
    "likeforlike bonjour weekend france paris lyon marseille bordeaux lille nantes toulouse nice pub gifted collab "
    "collaboration collaborationcommerciale partenariat partenariatremunere sponsorise".split())


def _fold(text) -> str:
    t = unicodedata.normalize("NFD", str(text or "").lower())
    return re.sub(r"[^a-z0-9]+", " ", re.sub("[̀-ͯ]", "", t)).strip()


def _que(nom: str) -> str:
    """« que Maison Lune », « qu'Atelier Perlimpin »."""
    return ("qu'" if re.match(r"[aeiouyàâäéèêëîïôöùûü]", nom, re.I) else "que ") + nom


def _int_fr(n) -> str:
    return f"{int(n):,}".replace(",", " ")


def _num(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def accroche(kind: str, p: dict, label: str) -> str:
    """Phrase d'ouverture tirée du meilleur fait connu de la fiche (sans point final, sans emoji).
    Vouvoiement pour une marque, tutoiement pour un créateur. N'utilise que des champs remplis : rien n'est inventé."""
    signaux = [_fold(s) for s in (p.get("signaux") or []) if s]
    if kind == "brand":
        nom = (p.get("nom") or "").strip() or "votre marque"
        site, handle = (p.get("domaine") or "").strip(), (p.get("instagram_handle") or "").strip().lstrip("@")
        cites = int(_num(p.get("cite_par_createurs")))
        if cites == 1:
            return f"J'ai vu {_que(nom)} a déjà collaboré avec un profil Instagram que nous suivons"
        if cites > 1:
            return f"J'ai vu {_que(nom)} a déjà collaboré avec {cites} profils Instagram que nous suivons"
        if p.get("a_pub_meta"):
            pubs = int(_num(p.get("nb_pubs_meta")))
            if pubs > 1:
                return f"J'ai repéré {pubs} publicités en cours pour {nom} sur Instagram et Facebook"
            return f"J'ai vu {_que(nom)} fait déjà de la publicité sur Instagram et Facebook"
        engagement = _num(p.get("instagram_engagement"))
        if handle and engagement >= 1:     # mesuré sur ses 12 dernières publications (enrichment/profiles.py)
            taux = f"{math.floor(engagement * 10 + 0.5) / 10:.1f}".replace(".", ",")
            return f"J'ai remarqué que votre compte Instagram @{handle} a un taux d'engagement de {taux} % sur ses dernières publications"
        for pattern, fait in BRAND_SIGNALS:
            if any(re.search(pattern, s) for s in signaux):
                return f"J'ai vu {_que(nom)} {fait}"
        if p.get("est_ecommerce"):
            plateforme = next((x for x in SHOP_PLATFORMS if x.lower() == (p.get("plateforme") or "").strip().lower()), "")
            if site:
                return f"J'ai parcouru votre boutique {plateforme} {site}" if plateforme else f"J'ai parcouru votre boutique en ligne {site}"
            return "J'ai parcouru votre boutique en ligne"
        if handle:
            followers = int(_num(p.get("instagram_followers")))
            if followers >= 1000:
                return f"J'ai découvert votre compte Instagram @{handle}, suivi par {_int_fr(followers)} personnes"
            return f"J'ai découvert votre compte Instagram @{handle}"
        ville = (p.get("ville") or "").strip()
        return f"J'ai découvert {nom}" + (f" à {ville}" if ville else "")

    partners = []
    for m in p.get("marques_partenaires") or []:
        m = str(m or "").strip().lstrip("@")
        if m and m not in partners:
            partners.append(m)
    if len(partners) > 1:
        return f"J'ai vu tes collaborations avec @{partners[0]} et @{partners[1]}"
    if partners:
        return f"J'ai vu ta collaboration avec @{partners[0]}"
    for pattern, phrase in CREATOR_SIGNALS:
        if any(re.search(pattern, s) for s in signaux):
            return phrase
    # Créateur TikTok sans compte Instagram connu : ses chiffres et sa plateforme sont ceux de TikTok
    tiktok_only = not (p.get("instagram_handle") or "").strip() and bool((p.get("tiktok_handle") or "").strip())
    engagement = _num(p.get("engagement_rate"))
    if engagement >= 3 and not tiktok_only:
        taux = f"{math.floor(engagement * 10 + 0.5) / 10:.1f}".replace(".", ",")
        return f"J'ai remarqué que ta communauté réagit beaucoup à tes publications, avec {taux} % d'engagement"
    tt_engagement = _num(p.get("tiktok_engagement"))   # médiane (j'aime + commentaires + partages) / vues
    if tt_engagement >= 5:
        taux = f"{math.floor(tt_engagement * 10 + 0.5) / 10:.1f}".replace(".", ",")
        return f"J'ai remarqué que tes vidéos TikTok font beaucoup réagir, avec {taux} % d'engagement sur tes dernières vidéos"
    rythme = _num(p.get("tiktok_posts_semaine" if tiktok_only else "posts_par_semaine"))
    if rythme >= 2:
        n = math.floor(rythme + 0.5)
        return "J'ai vu que tu publies presque tous les jours" if n >= 7 else f"J'ai vu que tu publies environ {n} fois par semaine"
    if _num(p.get("part_reels")) >= 60 and not tiktok_only:
        return "J'ai vu que la plupart de tes dernières publications sont des Reels"
    for tag in p.get("hashtags") or []:
        tag = str(tag or "").strip().lstrip("#").lower()
        if re.fullmatch(r"[^\W]{4,30}", tag) and _fold(tag) not in GENERIC_TAGS:
            return f"J'ai découvert tes publications autour de #{tag}"
    contenu = " ".join(f"J'ai découvert ton contenu {(label or '').lower()} sur {'TikTok' if tiktok_only else 'Instagram'}".split())
    ville = (p.get("ville") or "").strip()
    return f"{contenu}, et j'ai vu que tu es à {ville}" if ville else contenu


from outreach.form_links import FormLink, redact as redact_form_links, redact_message  # noqa: E402  {lien_formulaire}


def _creator_handle(p: dict) -> str:
    """Compte principal d'un créateur dans un message : Instagram, sinon TikTok."""
    h = (p.get("instagram_handle") or p.get("tiktok_handle") or "").strip().lstrip("@")
    return f"@{h}" if h else ""


def variables(kind: str, p: dict) -> dict:
    domaine = p.get("secteur") if kind == "brand" else p.get("niche")
    label = (DOMAINS.get(domaine) or {}).get("label", domaine or "")
    # L'accroche rédigée par l'IA prime toujours ; on retire un éventuel point final (le modèle écrit « {accroche}. »)
    hook = (p.get("accroche_ia") or "").strip().rstrip(".").strip() or accroche(kind, p, label)
    if kind == "brand":
        return {"prenom": p.get("prenom_decideur"), "nom": p.get("nom_decideur"), "marque": p.get("nom"),
                "domaine": label.lower(), "ville": p.get("ville"), "site": p.get("domaine"), "accroche": hook,
                "handle": f"@{p['instagram_handle']}" if p.get("instagram_handle") else "",
                "lien_formulaire": FormLink(kind, p)}
    first = ((p.get("nom") or "").split() or [""])[0]
    prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    return {"prenom": prenom, "nom": p.get("nom"), "marque": "", "domaine": label.lower(), "accroche": hook,
            "ville": p.get("ville"), "site": p.get("website"), "handle": _creator_handle(p),
            "abonnes": _int_fr(p.get("followers") or p.get("tiktok_followers") or 0) if (p.get("followers") or p.get("tiktok_followers")) else "",
            "lien_formulaire": FormLink(kind, p)}


def footer(kind: str = "brand") -> str:
    """Pied d'un email de séquence : origine des coordonnées puis opposition, vouvoiement ou tutoiement."""
    return "\n".join((ORIGIN["creator"], OPT_OUT_CREATOR) if kind == "creator" else (ORIGIN["brand"], OPT_OUT))


def with_footer(body: str, cfg: dict, opt_out: bool, kind: str = "brand") -> str:
    """Corps + signature + pied. kind = 'brand' (vouvoiement, par défaut) ou 'creator' (tutoiement)."""
    parts = [body.strip()]
    if cfg.get("signature"):
        parts.append(cfg["signature"].strip())
    if opt_out:
        parts.append(footer(kind))
    return "\n\n".join(parts)


def sent_today(type_: str) -> int:
    return fetchone(
        # un rebond a bien été envoyé : il compte dans le plafond du jour (B7)
        "SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND type = %s AND status IN ('sent', 'bounced') "
        "AND sent_at >= date_trunc('day', NOW() AT TIME ZONE 'Europe/Paris') AT TIME ZONE 'Europe/Paris'",
        [type_])["n"]


# ── Inscription automatique ───────────────────────────────────────────────────

def auto_enroll() -> int:
    total = 0
    for seq in fetchall("SELECT * FROM sequences WHERE active AND auto_enroll"):
        brand = seq["target_type"] == "brand"
        table, col, dom = ("brands", "brand_id", "secteur") if brand else ("creators", "creator_id", "niche")
        if seq["canal"] == "email":
            channel = "COALESCE(p.email_decideur, p.email_contact) IS NOT NULL" if brand else "p.email IS NOT NULL"
        elif seq["canal"] == "linkedin":
            from outreach.unipile_send import configured as unipile_ready
            if not unipile_ready():              # LinkedIn par Unipile : rien tant qu'il n'est pas configuré
                continue
            own = "p.linkedin_url ILIKE '%%linkedin.com/in/%%' OR " if brand else ""
            channel = (f"({own}EXISTS (SELECT 1 FROM contacts x WHERE x.{col} = p.id AND x.linkedin IS NOT NULL))")
        else:
            from outreach.instagram_dm import configured
            if not configured():                 # DMs désactivés tant qu'aucun compte Instagram n'est configuré
                continue
            channel = "p.instagram_pk IS NOT NULL"
        # Liste d'exclusion : adresse, domaine (site ou adresse) ou compte Instagram
        emails = "lower(p.email_contact), lower(p.email_decideur)" if brand else "lower(p.email)"
        domains = (f"lower(p.domaine), split_part(lower(COALESCE(p.email_decideur, p.email_contact)), '@', 2)" if brand
                   else "split_part(lower(p.email), '@', 2)")
        channel += (" AND NOT EXISTS (SELECT 1 FROM suppressions z WHERE (z.kind = 'email' AND z.value IN (" + emails + ")) "
                    "OR (z.kind = 'domain' AND z.value IN (" + domains + ")) "
                    "OR (z.kind = 'instagram' AND z.value = lower(p.instagram_handle))"
                    + ("" if brand else " OR (z.kind = 'tiktok' AND z.value = lower(p.tiktok_handle))") + ")")
        cond, params = "", [seq["id"], seq["auto_score_min"]]
        if seq.get("auto_domaine"):
            cond, params = f"AND p.{dom} = %s", params + [seq["auto_domaine"]]
        with_new = execute(
            f"WITH added AS (INSERT INTO prospect_sequences (sequence_id, {col}, next_send_at) "
            f"SELECT %s, p.id, NOW() FROM {table} p WHERE p.status = 'qualified' AND p.score >= %s AND {channel} {cond} "
            f"AND NOT EXISTS (SELECT 1 FROM prospect_sequences x WHERE x.{col} = p.id) "
            f"ORDER BY p.score DESC LIMIT 200 ON CONFLICT DO NOTHING RETURNING 1) SELECT COUNT(*) AS n FROM added",
            params)
        total += with_new["n"]
    if total:
        logger.info(f"Inscription automatique : {total} prospect(s)")
    return total


# ── Envois ────────────────────────────────────────────────────────────────────
# Imports propres à l'envoi, regroupés ici pour ne pas toucher à l'en-tête du fichier.
import re  # noqa: E402,F811
import threading  # noqa: E402
from database import prospect_suppression, suppress_prospect  # noqa: E402
from outreach import instagram_dm as igdm  # noqa: E402
from outreach.mailer import (AuthError, BlockedError, QuotaError, RecipientError,  # noqa: E402
                             TransientError, mail_paused, set_mail_health, using_account)
from outreach import accounts as mail_accounts  # noqa: E402

MAX_QUEUED_TRIES = 5
_queued_retry: dict = {}         # message en file → pas de nouvel essai avant cette heure (après une panne réseau)
SUPPRESSION_REASONS = {"stop": "a répondu STOP", "refus": "ne veut plus être contacté", "rebond": "adresse inexistante",
                       "suppression": "fiche supprimée", "manuel": "ajouté à la main", "parti": "a quitté la société"}


class Skip(Exception):
    """Ce prospect ne doit pas recevoir le message (pas d'adresse, liste d'exclusion)."""

    def __init__(self, message: str, status: str = "failed"):
        super().__init__(message)
        self.status = status


def excluded(kind: str, p: dict, email: str | None = None, linkedin=(), whatsapp=()) -> str | None:
    """Motif lisible si le prospect (ou l'adresse, le profil LinkedIn, le numéro visés) est dans la liste d'exclusion."""
    row = prospect_suppression(kind, p, email, linkedin=linkedin, whatsapp=whatsapp)
    if not row:
        return None
    return f"Dans la liste d'exclusion ({SUPPRESSION_REASONS.get(row['reason'], row['reason'] or 'ajouté à la main')} : {row['value']})"


def _fail(ps: dict, error: str, final: bool = False, delay_minutes: int = 24 * 60):
    """Échec imputé au prospect : 3 essais au plus, espacés (1 jour par défaut)."""
    attempts = ps["attempts"] + 1
    if final or attempts >= 3:
        execute("UPDATE prospect_sequences SET status = 'failed', attempts = %s, last_error = %s WHERE id = %s",
                [attempts, error[:300], ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET attempts = %s, last_error = %s, "
                "next_send_at = NOW() + %s * interval '1 minute' WHERE id = %s",
                [attempts, error[:300], delay_minutes, ps["id"]])


def _postpone(ps: dict, error: str, minutes: int):
    """Panne qui ne vient pas du prospect : on le repousse sans compter d'essai (la file n'est jamais bloquée)."""
    execute("UPDATE prospect_sequences SET last_error = %s, next_send_at = NOW() + %s * interval '1 minute' WHERE id = %s",
            [error[:300], minutes, ps["id"]])


def _stop(kind: str, ps: dict, p: dict, reason: str):
    execute("UPDATE prospect_sequences SET status = 'stopped', last_error = %s WHERE id = %s", [reason[:300], ps["id"]])
    log_activity(kind, p["id"], "system", f"Relances arrêtées : {reason}")


def _advance(ps: dict, steps: list, idx: int):
    nxt = idx + 1
    if nxt < len(steps):
        delay = max(1, int(steps[nxt].get("delay_days") or 3))
        from calendar_fr import next_office_slot          # relance un jour ouvré (ni week-end ni jour férié), 9 h - 18 h
        execute("UPDATE prospect_sequences SET current_step = %s, attempts = 0, last_error = NULL, next_send_at = %s "
                "WHERE id = %s", [nxt, next_office_slot(datetime.now(timezone.utc) + timedelta(days=delay)), ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET status = 'completed', current_step = %s WHERE id = %s", [nxt, ps["id"]])


def _mark_contacted(kind: str, p: dict):
    table = "brands" if kind == "brand" else "creators"
    execute(f"UPDATE {table} SET status = 'contacted' WHERE id = %s AND status IN ('discovered', 'qualified')", [p["id"]])


def send_step_email(mailer, cfg: dict, ps: dict, kind: str, p: dict, step: dict, idx: int) -> None:
    to = prospect_email(kind, p)
    if not to:
        raise Skip("Pas d'adresse email")
    why = excluded(kind, p, to)
    if why:
        raise Skip(why, status="stopped")
    col = "brand_id" if kind == "brand" else "creator_id"
    v = variables(kind, p)
    previous = fetchone(
        f"SELECT external_id, thread_ref, subject FROM messages WHERE {col} = %s AND sequence_id = %s "
        "AND direction = 'outbound' AND status = 'sent' ORDER BY created_at DESC LIMIT 1", [p["id"], ps["sequence_id"]])
    subject = render(step.get("subject") or "", v)
    if not subject:
        base = (previous or {}).get("subject") or "Fitted"
        subject = base if base.lower().startswith("re:") else f"Re: {base}"
    body = with_footer(render(step.get("body", ""), v), cfg, opt_out=True, kind=kind)
    to_name = " ".join(x for x in (v.get("prenom"), v.get("nom") if kind == "brand" else None) if x) or p.get("nom") or ""
    msg = compose(cfg, to, to_name, subject, body, reply_to_id=(previous or {}).get("external_id"), unsubscribe=True)
    record = {"type": "email", "direction": "outbound", col: p["id"], "sequence_id": ps["sequence_id"], "step": idx + 1,
              "subject": subject, "body": redact_form_links(body), "to_email": to, "from_email": cfg["email"],
              **({"mail_account_id": cfg["account_id"]} if cfg.get("account_id") else {})}
    try:
        result = mailer.send(msg, thread_ref=(previous or {}).get("thread_ref") if cfg["mode"] == "google" else None)
    except RecipientError as e:          # trace dans la fiche : on voit quelle adresse a été refusée et pourquoi
        save_message({**record, "status": "failed", "error": str(e)[:300], "created_at": datetime.now(timezone.utc)})
        raise
    save_message({**record, "status": "sent", "external_id": result["external_id"],
                  "thread_ref": (previous or {}).get("thread_ref") or result["thread_ref"],
                  "sent_at": datetime.now(timezone.utc)})


def _claim(ps: dict) -> bool:
    """Réserve la ligne juste avant l'envoi : si un autre passage (job manuel + cron, ou deux workers pendant un
    déploiement) l'a déjà prise, on ne l'envoie pas une seconde fois. La réservation expire au bout de 10 min."""
    return bool(execute("UPDATE prospect_sequences SET next_send_at = NOW() + interval '10 minutes' "
                        "WHERE id = %s AND status = 'active' AND next_send_at <= NOW() RETURNING id", [ps["id"]]))


def _release(ps: dict):
    """La boîte est en pause (quota, accès) : la fiche repart dès la fin de la pause, sans attendre la réservation."""
    execute("UPDATE prospect_sequences SET next_send_at = NOW() WHERE id = %s AND status = 'active'", [ps["id"]])


def pending(canal: str, limit: int, cfg: dict | None = None) -> list[dict]:
    """Inscriptions à envoyer. cfg d'une boîte (mail_accounts) : seulement les séquences qui partent de cette boîte
    (la boîte par défaut prend aussi celles sans boîte, ou dont la boîte est déconnectée)."""
    account, params = "", []
    if cfg and cfg.get("account_id"):
        account = ("AND (s.mail_account_id = %s OR (%s AND (s.mail_account_id IS NULL OR s.mail_account_id NOT IN "
                   "(SELECT id FROM mail_accounts WHERE active AND disconnected_at IS NULL AND secret IS NOT NULL))))")
        params = [cfg["account_id"], bool(cfg.get("is_default"))]
    return fetchall(
        f"""SELECT ps.*, row_to_json(s) AS seq, row_to_json(b) AS brand, row_to_json(c) AS creator
           FROM prospect_sequences ps
           JOIN sequences s ON s.id = ps.sequence_id AND s.active AND s.canal = %s
           LEFT JOIN brands b ON b.id = ps.brand_id LEFT JOIN creators c ON c.id = ps.creator_id
           WHERE ps.status = 'active' AND ps.next_send_at <= NOW() {account}
           ORDER BY ps.next_send_at LIMIT %s""", [canal, *params, limit])


def _send_emails(cfg: dict, room: int, mailer, pause) -> int:
    """Un passage d'envoi. Chaque erreur est triée : seul un problème du destinataire pénalise le prospect."""
    sent, refused, unexpected, own = 0, 0, 0, mailer is None
    # quelques lignes de plus : une fiche écartée ne consomme pas d'envoi ; une boîte de mail_accounts : ses séquences
    rows = pending("email", room + 10, cfg) if cfg.get("account_id") else pending("email", room + 10)
    try:
        for i, ps in enumerate(rows):
            if sent >= room:
                break
            kind, p = ("brand", ps["brand"]) if ps["brand"] else ("creator", ps["creator"])
            steps, idx = ps["seq"]["steps"], ps["current_step"]
            if not p or p["status"] in CLOSED or idx >= len(steps):
                execute("UPDATE prospect_sequences SET status = %s WHERE id = %s",
                        ["completed" if idx >= len(steps) else "stopped", ps["id"]])
                continue
            if steps[idx].get("canal") in ("whatsapp", "linkedin"):   # WhatsApp : tâche ou Unipile ; LinkedIn : Unipile
                continue
            if not _claim(ps):                           # déjà pris par un autre passage
                continue
            try:
                mailer = mailer or get_mailer(cfg)
                send_step_email(mailer, cfg, ps, kind, p, steps[idx], idx)
            except Skip as e:
                if e.status == "stopped":
                    _stop(kind, ps, p, str(e))
                else:
                    _fail(ps, str(e), final=True)
                continue
            except RecipientError as e:                  # adresse invalide, 550… : ce prospect seulement
                _fail(ps, str(e), final=True)
                if e.permanent:
                    suppress_prospect(kind, p, "rebond", emails=[prospect_email(kind, p)], whole=False)
                log_activity(kind, p["id"], "system", f"Email refusé, relances arrêtées : {e}")
                refused += 1
                if refused >= 3:                         # trois refus d'affilée : sans doute un souci de notre côté
                    set_mail_health("refused", f"Trois adresses refusées d'affilée (dernière : {e}). "
                                               "Envois suspendus 1 h par précaution.", minutes=60)
                    break
                continue
            except QuotaError as e:
                _release(ps)
                set_mail_health("quota", str(e), minutes=e.minutes)
                break
            except AuthError as e:
                _release(ps)
                set_mail_health("auth", str(e), minutes=10)
                break
            except BlockedError as e:
                _release(ps)
                set_mail_health("blocked", f"{e}. Envois suspendus 24 h : vérifie SPF, DKIM et DMARC.", minutes=24 * 60)
                break
            except TransientError as e:
                if e.per_recipient:                      # refus temporaire de CE serveur : on réessaiera plus tard
                    _fail(ps, str(e), delay_minutes=e.minutes)
                    continue
                _postpone(ps, str(e), e.minutes)
                set_mail_health("network", str(e))
                break
            except MailError as e:                       # erreur inconnue : on repousse cette fiche, sans pénalité
                _postpone(ps, str(e), 30)
                logger.error(f"Envoi interrompu : {e}", extra=_ctx(ps, kind, p, cfg))
                break
            except Exception as e:                       # ex. adresse non ASCII ou retour à la ligne dans le nom :
                logger.exception(f"Envoi séquence {ps['id']} en échec", extra=_ctx(ps, kind, p, cfg))   # compose() lève, la fiche ne doit pas bloquer la file
                _fail(ps, f"Erreur inattendue : {e}")
                unexpected += 1
                if unexpected >= 3:                      # trois d'affilée : bug de notre côté, on n'use pas toute la file
                    break
                continue
            refused = unexpected = 0
            sent += 1
            set_mail_health("ok")
            _advance(ps, steps, idx)
            _mark_contacted(kind, p)
            if sent < room and i < len(rows) - 1:
                time.sleep(random.uniform(*pause))
    finally:
        if own and mailer is not None and hasattr(mailer, "close"):
            mailer.close()
    return sent


def _dm_replied(ps: dict, p: dict, checker) -> bool:
    """Avant une relance DM : le créateur a-t-il répondu dans le fil ? Si oui, on arrête et on crée une tâche."""
    prev = fetchone("SELECT external_id FROM messages WHERE creator_id = %s AND sequence_id = %s AND type = 'instagram_dm' "
                    "AND direction = 'outbound' AND external_id IS NOT NULL ORDER BY created_at DESC LIMIT 1",
                    [p["id"], ps["sequence_id"]])
    if not prev or not checker(prev["external_id"]):
        return False
    execute("UPDATE prospect_sequences SET status = 'replied' WHERE id = %s", [ps["id"]])
    execute("UPDATE creators SET status = 'replied' WHERE id = %s AND status IN ('discovered', 'qualified', 'contacted')",
            [p["id"]])
    title = f"Répondre à {creator_label(p)} (DM Instagram)"
    if not fetchone("SELECT 1 FROM tasks WHERE creator_id = %s AND done_at IS NULL AND title = %s", [p["id"], title]):
        execute("INSERT INTO tasks (creator_id, title) VALUES (%s, %s)", [p["id"], title])
    log_activity("creator", p["id"], "status", "Réponse reçue en DM Instagram, relances arrêtées")
    return True


def _send_dms(room: int, dm_sender, dm_reply_checker) -> int:
    if dm_sender is None:                # envoi réel : seulement si un compte Instagram est configuré et pas en pause
        from outreach import unipile_send
        if unipile_send.configured() and unipile_send.usable("INSTAGRAM"):
            return 0                     # compte Instagram connecté par Unipile : c'est lui qui envoie (unipile_send)
        if not igdm.configured():
            return 0
        if igdm.dm_paused():
            return 0
        dm_sender, dm_reply_checker = igdm.send_dm, dm_reply_checker or igdm.thread_has_reply
    sent = 0
    for ps in pending("instagram_dm", room + 5):
        if sent >= room:
            break
        p = ps["creator"]
        steps, idx = ps["seq"]["steps"], ps["current_step"]
        if not p or p["status"] in CLOSED or idx >= len(steps):
            execute("UPDATE prospect_sequences SET status = 'stopped' WHERE id = %s", [ps["id"]])
            continue
        if steps[idx].get("canal") in ("whatsapp", "linkedin"):   # WhatsApp : tâche ou Unipile ; LinkedIn : Unipile
            continue
        if not p.get("instagram_pk"):
            _fail(ps, "Identifiant Instagram inconnu", final=True)
            continue
        why = excluded("creator", p, p.get("email"))
        if why:
            _stop("creator", ps, p, why)
            continue
        if not _claim(ps):                       # déjà pris par un autre passage : pas de double DM
            continue
        text = render(steps[idx].get("body", ""), variables("creator", p))
        try:
            if idx > 0 and dm_reply_checker and _dm_replied(ps, p, dm_reply_checker):
                continue
            thread_id = dm_sender(p["instagram_pk"], text)
        except igdm.DMAccountError as e:                 # compte bloqué / déconnecté : pause, le prospect n'y est pour rien
            igdm.pause_dms(str(e))
            break
        except igdm.DMRecipientError as e:
            _fail(ps, str(e), final=True)
            log_activity("creator", p["id"], "system", f"DM impossible, relances arrêtées : {e}")
            continue
        except Exception as e:
            _fail(ps, f"Instagram : {e}")
            logger.error(f"DM {creator_label(p)} : {e}", extra=_ctx(ps, "creator", p))
            break
        save_message({"type": "instagram_dm", "direction": "outbound", "status": "sent", "creator_id": p["id"],
                      "sequence_id": ps["sequence_id"], "step": idx + 1, "body": redact_form_links(text),
                      "external_id": thread_id, "sent_at": datetime.now(timezone.utc)})
        sent += 1
        _advance(ps, steps, idx)
        _mark_contacted("creator", p)
    return sent


_sending = threading.Lock()     # le job manuel « Envois et relances » et le cron ne tournent jamais en même temps


def process_sequences(max_emails: int = 6, max_dms: int = 2, pause=(20, 45), mailer=None, cfg=None, dm_sender=None,
                      dm_reply_checker=None) -> dict:
    if not _sending.acquire(blocking=False):
        logger.info("Envois déjà en cours dans ce worker : passage ignoré")
        return {"email": 0, "instagram_dm": 0}
    try:
        return _process_sequences(max_emails, max_dms, pause, mailer, cfg, dm_sender, dm_reply_checker)
    finally:
        _sending.release()


def _process_sequences(max_emails, max_dms, pause, mailer, cfg, dm_sender, dm_reply_checker) -> dict:
    sent = {"email": 0, "instagram_dm": 0}
    from outreach.whatsapp import whatsapp_steps     # étapes WhatsApp : une tâche avec le lien, rien n'est envoyé
    whatsapp_steps()
    configs = [] if cfg else mail_accounts.active_configs()
    cfg = cfg or (None if configs else load_config())

    # Emails : une passe par boîte connectée (sa pause, sa limite du jour, ses séquences)
    for acct in configs:
        with using_account(acct):
            paused = mail_paused()
            room = min(max_emails, int(acct.get("daily_limit") or DEFAULT_DAILY_EMAILS) - mail_accounts.sent_today(acct["email"]))
            if paused:
                logger.warning(f"Envois d'emails en pause ({acct['email']}) : {paused}",
                               extra=ctx(mail_account=acct["email"], mail_account_id=acct.get("account_id")))
            elif room > 0:
                sent["email"] += _send_emails(acct, room, mailer, pause)
    if cfg:
        paused = mail_paused()
        room = min(max_emails, int(cfg.get("daily_limit") or DEFAULT_DAILY_EMAILS) - sent_today("email"))
        if paused:
            logger.warning(f"Envois d'emails en pause : {paused}")
        elif room > 0:
            sent["email"] = _send_emails(cfg, room, mailer, pause)

    # DMs Instagram (créateurs uniquement)
    room = min(max_dms, MAX_DMS_PER_DAY - sent_today("instagram_dm"))
    if room > 0:
        sent["instagram_dm"] = _send_dms(room, dm_sender, dm_reply_checker)
    if sent["email"] or sent["instagram_dm"]:
        logger.info(f"Séquences : {sent['email']} email(s), {sent['instagram_dm']} DM")
    return sent


# ── Emails écrits à la main depuis une fiche ──────────────────────────────────

def _tries(error: str | None) -> int:
    m = re.match(r"Essai (\d+)/", error or "")
    return int(m.group(1)) if m else 0


def send_queued(mailer=None, cfg=None) -> int:
    now = datetime.now(timezone.utc)
    rows = fetchall("SELECT * FROM messages WHERE status = 'queued' AND direction = 'outbound' AND type = 'email' "
                    "ORDER BY created_at LIMIT 40")
    rows = [m for m in rows if _queued_retry.get(m["id"], now) <= now][:10]
    if not rows:
        return 0
    configs = [] if cfg else mail_accounts.active_configs()
    if not configs:
        return _send_queued_rows(rows, cfg or load_config(), mailer)
    # Plusieurs boîtes : chaque message part de la sienne (celle qui a reçu ou envoyé le fil), sinon de la boîte par défaut
    by_id = {c["account_id"]: c for c in configs}
    default = next((c for c in configs if c["is_default"]), configs[0])
    groups: dict = {}
    for m in rows:
        acct = by_id.get(str(m.get("mail_account_id") or "")) or default
        groups.setdefault(acct["account_id"], (acct, []))[1].append(m)
    done = 0
    for acct, group in groups.values():
        with using_account(acct):
            done += _send_queued_rows(group, acct, mailer)
    return done


def _ctx(ps: dict, kind: str, p: dict | None, cfg: dict | None = None) -> dict:
    """Contexte d'une erreur d'envoi pour le journal d'erreurs : inscription, séquence, prospect, boîte."""
    idx = ps.get("current_step")
    return ctx(prospect_sequence_id=ps.get("id"), sequence_id=ps.get("sequence_id"), prospect_kind=kind,
               prospect_id=(p or {}).get("id"), mail_account=(cfg or {}).get("email"),
               step=idx + 1 if isinstance(idx, int) else None)


def _log_msg(kind: str, pid, body: str):
    if pid:                                              # réponse à un inconnu depuis la boîte mail : pas de fiche
        log_activity(kind, pid, "system", body)


def _send_queued_rows(rows: list, cfg: dict | None, mailer=None) -> int:
    now = datetime.now(timezone.utc)
    if cfg and mail_paused():
        return 0                                         # les messages restent en file
    done, own = 0, mailer is None
    try:
        for m in rows:
            kind, col = ("brand", "brand_id") if m.get("brand_id") else ("creator", "creator_id")
            try:
                if not cfg:
                    raise MailError("Aucune boîte mail connectée (Réglages → Email)")
                p = fetchone(f"SELECT * FROM {'brands' if kind == 'brand' else 'creators'} WHERE id = %s", [m[col]]) or {}
                why = excluded(kind, p, m["to_email"])
                if why:
                    raise Skip(f"Pas envoyé : {why[0].lower()}{why[1:]}")
                mailer = mailer or get_mailer(cfg)
                # Réponse écrite depuis la boîte de réception : dans le fil du message auquel on répond (reply_to)
                last = (fetchone("SELECT external_id, thread_ref FROM messages WHERE id = %s AND external_id IS NOT NULL",
                                 [m["reply_to"]]) if m.get("reply_to") else None) or fetchone(
                    f"SELECT external_id, thread_ref FROM messages WHERE {col} = %s AND id <> %s AND external_id IS NOT NULL "
                    "AND type = 'email' AND status IN ('sent', 'received') ORDER BY created_at DESC LIMIT 1", [m[col], m["id"]])
                msg = compose(cfg, m["to_email"], "", m["subject"] or "Fitted", with_footer(m["body"], cfg, opt_out=False),
                              reply_to_id=(last or {}).get("external_id"))
                result = mailer.send(msg, thread_ref=(last or {}).get("thread_ref") if cfg["mode"] == "google" else None)
                execute("UPDATE messages SET status = 'sent', external_id = %s, thread_ref = %s, from_email = %s, "
                        "sent_at = NOW(), error = NULL, mail_account_id = COALESCE(mail_account_id, %s) WHERE id = %s",
                        [result["external_id"], (last or {}).get("thread_ref") or result["thread_ref"], cfg["email"],
                         cfg.get("account_id"), m["id"]])
                _queued_retry.pop(m["id"], None)
                redact_message(m["id"])                         # lien personnel de formulaire : jeton masqué une fois parti
                set_mail_health("ok")
                _mark_contacted(kind, {"id": m[col]})
                done += 1
            except (QuotaError, AuthError, BlockedError) as e:      # la boîte est en cause : le message reste en file
                state = "quota" if isinstance(e, QuotaError) else "auth" if isinstance(e, AuthError) else "blocked"
                minutes = e.minutes if isinstance(e, QuotaError) else 10 if isinstance(e, AuthError) else 24 * 60
                set_mail_health(state, str(e), minutes=minutes)
                execute("UPDATE messages SET error = %s WHERE id = %s", [f"En attente : {e}"[:300], m["id"]])
                break
            except TransientError as e:                             # réseau : nouvel essai avec un délai croissant
                tries = _tries(m.get("error")) + 1
                if tries >= MAX_QUEUED_TRIES:
                    execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s",
                            [f"Échec après {tries} essais : {e}"[:300], m["id"]])
                    _log_msg(kind, m[col], f"Email non envoyé après {tries} essais : {e}")
                else:
                    execute("UPDATE messages SET error = %s WHERE id = %s",
                            [f"Essai {tries}/{MAX_QUEUED_TRIES} raté, nouvel essai bientôt : {e}"[:300], m["id"]])
                    _queued_retry[m["id"]] = now + timedelta(minutes=5 * 2 ** (tries - 1))
                if not e.per_recipient:
                    break
            except (Skip, MailError) as e:                          # destinataire refusé, exclu, ou pas de boîte
                execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s", [str(e)[:300], m["id"]])
                if isinstance(e, RecipientError) and e.permanent:
                    suppress_prospect(kind, {}, "rebond", emails=[m["to_email"]], whole=False)
                _log_msg(kind, m[col], f"Email non envoyé : {e}")
            except Exception as e:                                  # adresse mal formée, etc. : sans ça, ce message
                logger.exception(f"Email en file {m['id']} en échec",   # resterait
                                 extra=ctx(message_id=m["id"], prospect_kind=kind, prospect_id=m.get(col),
                                           mail_account=(cfg or {}).get("email")))  # en tête de file et bloquerait les autres
                execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s",
                        [f"Erreur inattendue : {e}"[:300], m["id"]])
                _log_msg(kind, m[col], f"Email non envoyé : {e}")
    finally:
        if own and mailer is not None and hasattr(mailer, "close"):
            mailer.close()
    return done
