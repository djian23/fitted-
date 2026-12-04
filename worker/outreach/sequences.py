"""Séquences : inscription automatique des prospects qualifiés, envois et relances."""
import logging
import math
import random
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from config import DEFAULT_DAILY_EMAILS, MAX_DMS_PER_DAY
from database import execute, fetchall, fetchone, log_activity, save_message
from domains import DOMAINS
from outreach.mailer import MailError, compose, get_mailer, load_config
from textutils import render

logger = logging.getLogger(__name__)

CLOSED = ("replied", "meeting", "signed", "registered", "lost")
# Pied ajouté à chaque email de séquence : origine des coordonnées (recommandation CNIL) puis opposition.
# Formules STABLES, une par ligne : outreach/replies.py doit retirer ces lignes (FOOTER_LINES) d'une réponse
# avant de la classer, pour que notre propre « STOP » cité ne soit jamais pris pour une désinscription.
# Elles évitent volontairement les tournures repérées comme négatives (« ne plus recevoir », « désinscri »…).
OPT_OUT = "Si vous ne souhaitez plus recevoir de messages de Fitted, répondez simplement STOP."
OPT_OUT_CREATOR = "Si tu ne veux plus recevoir de messages de Fitted, réponds simplement STOP."
ORIGIN = {"brand": "Vos coordonnées proviennent de votre site ou de vos pages publiques.",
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
                return f"J'ai vu {_que(nom)} diffuse {pubs} publicités sur Instagram et Facebook"
            return f"J'ai vu {_que(nom)} fait déjà de la publicité sur Instagram et Facebook"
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
    engagement = _num(p.get("engagement_rate"))
    if engagement >= 3:
        taux = f"{math.floor(engagement * 10 + 0.5) / 10:.1f}".replace(".", ",")
        return f"J'ai remarqué que ta communauté réagit beaucoup à tes publications, avec {taux} % d'engagement"
    rythme = _num(p.get("posts_par_semaine"))
    if rythme >= 2:
        n = math.floor(rythme + 0.5)
        return "J'ai vu que tu publies presque tous les jours" if n >= 7 else f"J'ai vu que tu publies environ {n} fois par semaine"
    if _num(p.get("part_reels")) >= 60:
        return "J'ai vu que la plupart de tes dernières publications sont des Reels"
    for tag in p.get("hashtags") or []:
        tag = str(tag or "").strip().lstrip("#").lower()
        if re.fullmatch(r"[^\W]{4,30}", tag) and _fold(tag) not in GENERIC_TAGS:
            return f"J'ai découvert tes publications autour de #{tag}"
    contenu = " ".join(f"J'ai découvert ton contenu {(label or '').lower()} sur Instagram".split())
    ville = (p.get("ville") or "").strip()
    return f"{contenu}, et j'ai vu que tu es à {ville}" if ville else contenu


def variables(kind: str, p: dict) -> dict:
    domaine = p.get("secteur") if kind == "brand" else p.get("niche")
    label = (DOMAINS.get(domaine) or {}).get("label", domaine or "")
    # L'accroche rédigée par l'IA prime toujours ; on retire un éventuel point final (le modèle écrit « {accroche}. »)
    hook = (p.get("accroche_ia") or "").strip().rstrip(".").strip() or accroche(kind, p, label)
    if kind == "brand":
        return {"prenom": p.get("prenom_decideur"), "nom": p.get("nom_decideur"), "marque": p.get("nom"),
                "domaine": label.lower(), "ville": p.get("ville"), "site": p.get("domaine"), "accroche": hook,
                "handle": f"@{p['instagram_handle']}" if p.get("instagram_handle") else ""}
    first = ((p.get("nom") or "").split() or [""])[0]
    prenom = first.title() if first.isalpha() and 2 <= len(first) <= 15 else ""
    return {"prenom": prenom, "nom": p.get("nom"), "marque": "", "domaine": label.lower(), "accroche": hook,
            "ville": p.get("ville"), "site": p.get("website"), "handle": f"@{p['instagram_handle']}",
            "abonnes": f"{p['followers']:,}".replace(",", " ") if p.get("followers") else ""}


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
        "SELECT COUNT(*) AS n FROM messages WHERE direction = 'outbound' AND type = %s AND status = 'sent' "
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
        else:
            channel = "p.instagram_pk IS NOT NULL"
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

def _fail(ps: dict, error: str, final: bool = False):
    attempts = ps["attempts"] + 1
    if final or attempts >= 3:
        execute("UPDATE prospect_sequences SET status = 'failed', attempts = %s, last_error = %s WHERE id = %s",
                [attempts, error[:300], ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET attempts = %s, last_error = %s, next_send_at = NOW() + interval '1 day' "
                "WHERE id = %s", [attempts, error[:300], ps["id"]])


def _advance(ps: dict, steps: list, idx: int):
    nxt = idx + 1
    if nxt < len(steps):
        delay = max(1, int(steps[nxt].get("delay_days") or 3))
        execute("UPDATE prospect_sequences SET current_step = %s, attempts = 0, last_error = NULL, next_send_at = %s "
                "WHERE id = %s", [nxt, datetime.now(timezone.utc) + timedelta(days=delay), ps["id"]])
    else:
        execute("UPDATE prospect_sequences SET status = 'completed', current_step = %s WHERE id = %s", [nxt, ps["id"]])


def _mark_contacted(kind: str, p: dict):
    table = "brands" if kind == "brand" else "creators"
    execute(f"UPDATE {table} SET status = 'contacted' WHERE id = %s AND status IN ('discovered', 'qualified')", [p["id"]])


def send_step_email(mailer, cfg: dict, ps: dict, kind: str, p: dict, step: dict, idx: int) -> None:
    to = prospect_email(kind, p)
    if not to:
        raise MailError("Pas d'adresse email")
    col = "brand_id" if kind == "brand" else "creator_id"
    v = variables(kind, p)
    previous = fetchone(
        f"SELECT external_id, thread_ref, subject FROM messages WHERE {col} = %s AND sequence_id = %s "
        "AND direction = 'outbound' AND status = 'sent' ORDER BY created_at DESC LIMIT 1", [p["id"], ps["sequence_id"]])
    subject = render(step.get("subject") or "", v)
    if not subject:
        base = (previous or {}).get("subject") or "Fitted"
        subject = base if base.lower().startswith("re:") else f"Re: {base}"
    body = with_footer(render(step.get("body", ""), v), cfg, opt_out=True)
    to_name = " ".join(x for x in (v.get("prenom"), v.get("nom") if kind == "brand" else None) if x) or p.get("nom") or ""
    msg = compose(cfg, to, to_name, subject, body, reply_to_id=(previous or {}).get("external_id"))
    result = mailer.send(msg, thread_ref=(previous or {}).get("thread_ref") if cfg["mode"] == "google" else None)
    save_message({"type": "email", "direction": "outbound", "status": "sent", col: p["id"],
                  "sequence_id": ps["sequence_id"], "step": idx + 1, "subject": subject, "body": body,
                  "to_email": to, "from_email": cfg["email"], "external_id": result["external_id"],
                  "thread_ref": (previous or {}).get("thread_ref") or result["thread_ref"],
                  "sent_at": datetime.now(timezone.utc)})


def pending(canal: str, limit: int) -> list[dict]:
    return fetchall(
        """SELECT ps.*, row_to_json(s) AS seq, row_to_json(b) AS brand, row_to_json(c) AS creator
           FROM prospect_sequences ps
           JOIN sequences s ON s.id = ps.sequence_id AND s.active AND s.canal = %s
           LEFT JOIN brands b ON b.id = ps.brand_id LEFT JOIN creators c ON c.id = ps.creator_id
           WHERE ps.status = 'active' AND ps.next_send_at <= NOW()
           ORDER BY ps.next_send_at LIMIT %s""", [canal, limit])


def process_sequences(max_emails: int = 6, max_dms: int = 2, pause=(20, 45), mailer=None, cfg=None, dm_sender=None) -> dict:
    sent = {"email": 0, "instagram_dm": 0}
    cfg = cfg or load_config()

    # Emails
    if cfg:
        room = min(max_emails, int(cfg.get("daily_limit") or DEFAULT_DAILY_EMAILS) - sent_today("email"))
        rows = pending("email", room) if room > 0 else []
        for i, ps in enumerate(rows):
            kind, p = ("brand", ps["brand"]) if ps["brand"] else ("creator", ps["creator"])
            steps, idx = ps["seq"]["steps"], ps["current_step"]
            if p["status"] in CLOSED or idx >= len(steps):
                execute("UPDATE prospect_sequences SET status = %s WHERE id = %s",
                        ["completed" if idx >= len(steps) else "stopped", ps["id"]])
                continue
            try:
                mailer = mailer or get_mailer(cfg)
                send_step_email(mailer, cfg, ps, kind, p, steps[idx], idx)
            except MailError as e:
                if "Pas d'adresse" in str(e):
                    _fail(ps, str(e), final=True)
                elif "destinataire" in str(e):
                    _fail(ps, str(e))
                else:                           # panne côté boîte mail : le prospect n'y est pour rien
                    execute("UPDATE prospect_sequences SET last_error = %s WHERE id = %s", [str(e)[:300], ps["id"]])
                    logger.error(f"Envoi interrompu : {e}")
                    break
                continue
            sent["email"] += 1
            _advance(ps, steps, idx)
            _mark_contacted(kind, p)
            if i < len(rows) - 1:
                time.sleep(random.uniform(*pause))

    # DMs Instagram (créateurs uniquement)
    room = min(max_dms, MAX_DMS_PER_DAY - sent_today("instagram_dm"))
    for ps in (pending("instagram_dm", room) if room > 0 else []):
        p = ps["creator"]
        steps, idx = ps["seq"]["steps"], ps["current_step"]
        if not p or p["status"] in CLOSED or idx >= len(steps):
            execute("UPDATE prospect_sequences SET status = 'stopped' WHERE id = %s", [ps["id"]])
            continue
        if not p.get("instagram_pk"):
            _fail(ps, "Identifiant Instagram inconnu", final=True)
            continue
        text = render(steps[idx].get("body", ""), variables("creator", p))
        try:
            if dm_sender is None:
                from outreach.instagram_dm import send_dm
                dm_sender = send_dm
            thread_id = dm_sender(p["instagram_pk"], text)
        except Exception as e:
            _fail(ps, f"Instagram : {e}")
            logger.error(f"DM @{p['instagram_handle']} : {e}")
            break
        save_message({"type": "instagram_dm", "direction": "outbound", "status": "sent", "creator_id": p["id"],
                      "sequence_id": ps["sequence_id"], "step": idx + 1, "body": text,
                      "external_id": thread_id, "sent_at": datetime.now(timezone.utc)})
        sent["instagram_dm"] += 1
        _advance(ps, steps, idx)
        _mark_contacted("creator", p)
    if sent["email"] or sent["instagram_dm"]:
        logger.info(f"Séquences : {sent['email']} email(s), {sent['instagram_dm']} DM")
    return sent


# ── Emails écrits à la main depuis une fiche ──────────────────────────────────

def send_queued(mailer=None, cfg=None) -> int:
    rows = fetchall("SELECT * FROM messages WHERE status = 'queued' AND direction = 'outbound' AND type = 'email' "
                    "ORDER BY created_at LIMIT 10")
    if not rows:
        return 0
    cfg = cfg or load_config()
    done = 0
    for m in rows:
        kind, col = ("brand", "brand_id") if m.get("brand_id") else ("creator", "creator_id")
        try:
            if not cfg:
                raise MailError("Aucune boîte mail connectée (Réglages → Email)")
            mailer = mailer or get_mailer(cfg)
            last = fetchone(
                f"SELECT external_id, thread_ref FROM messages WHERE {col} = %s AND id <> %s AND external_id IS NOT NULL "
                "AND type = 'email' AND status IN ('sent', 'received') ORDER BY created_at DESC LIMIT 1", [m[col], m["id"]])
            msg = compose(cfg, m["to_email"], "", m["subject"] or "Fitted", with_footer(m["body"], cfg, opt_out=False),
                          reply_to_id=(last or {}).get("external_id"))
            result = mailer.send(msg, thread_ref=(last or {}).get("thread_ref") if cfg["mode"] == "google" else None)
            execute("UPDATE messages SET status = 'sent', external_id = %s, thread_ref = %s, from_email = %s, "
                    "sent_at = NOW(), error = NULL WHERE id = %s",
                    [result["external_id"], (last or {}).get("thread_ref") or result["thread_ref"], cfg["email"], m["id"]])
            _mark_contacted(kind, {"id": m[col]})
            done += 1
        except MailError as e:
            execute("UPDATE messages SET status = 'failed', error = %s WHERE id = %s", [str(e)[:300], m["id"]])
            log_activity(kind, m[col], "system", f"Email non envoyé : {e}")
    return done
