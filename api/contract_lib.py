"""Contrats : variables, rendu du texte, dossier de preuve, emails et fin de signature.
Partagé par routers/contracts.py (CRM) et routers/sign.py (page publique de signature)."""
import base64
import binascii
import hashlib
import hmac
import html
import json
import os
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import HTTPException, Request

import contract_templates as tpl
from crm import log, set_status
from db import cursor, execute, fetchall, fetchone, get_setting, is_demo, set_setting
from routers.settings import dashboard_url

CONSENT = ("J'ai lu le contrat et je le signe électroniquement ; je reconnais que cette signature "
           "m'engage comme une signature manuscrite.")
ROLE_FR = {"fitted": "Fitted", "marque": "Marque", "createur": "Créateur"}
STATUS_FR = {"draft": "Brouillon", "sent": "En attente de signature", "signed": "Signé", "declined": "Refusé",
             "cancelled": "Annulé", "expired": "Expiré"}
EVENT_FR = {"created": "Contrat créé", "sent": "Envoyé pour signature", "viewed": "Contrat consulté",
            "otp_sent": "Code envoyé par email", "otp_verified": "Code validé", "otp_failed": "Code incorrect",
            "locked": "Signature bloquée après 5 codes incorrects", "signed": "Signé", "declined": "Refusé",
            "cancelled": "Annulé", "completed": "Terminé : toutes les parties ont signé", "expired": "Expiré",
            "reminded": "Relance envoyée", "link": "Nouveau lien créé"}
KIND_SIGNERS = {"marque": ["fitted", "marque"], "tripartite": ["marque", "createur", "fitted"], "createur": ["createur"]}
VALID_DAYS = 30                     # durée de validité d'un envoi
READ_DAYS = 365                     # le lien reste lisible un an après la signature
OTP_TTL, OTP_WINDOW, OTP_MAX_SENDS, OTP_MAX_FAILS = 10, 10, 3, 5    # minutes, minutes, envois, essais
SIGNATURE_MAX = 200_000
INVALID = "Ce lien de signature n'est pas valide ou n'est plus disponible."

VAR_RE = re.compile(r"\{\{\s*([a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*)\s*\}\}")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, sha256(token)


def sign_url(token: str) -> str:
    return f"{dashboard_url()}/signer/{token}"


def client_ip(request: Request) -> str:
    # Même règle que main.py : derrière Railway, X-Real-IP, sinon la dernière adresse ajoutée par le proxy.
    real = request.headers.get("x-real-ip", "").strip()
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
    return (real or forwarded or (request.client.host if request.client else "?"))[:64]


def user_agent(request: Request) -> str:
    return request.headers.get("user-agent", "")[:400]


def now() -> datetime:
    return datetime.now(timezone.utc)


# ── Variables ─────────────────────────────────────────────────────────────────

def variables_in(text: str) -> list[str]:
    seen = []
    for key in VAR_RE.findall(text or ""):
        if key not in seen:
            seen.append(key)
    return seen


def clean_values(values: dict) -> dict:
    out = {}
    for k, v in (values or {}).items():
        if not isinstance(k, str) or not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*", k):
            continue
        v = "" if v is None else str(v)
        out[k] = v.replace("{{", "").replace("}}", "").replace("\r", "").strip()[:2000]
    return out


def missing(text: str, values: dict) -> list[str]:
    return [k for k in variables_in(text) if not str(values.get(k) or "").strip()]


def fill(text: str, values: dict) -> str:
    return VAR_RE.sub(lambda m: str(values.get(m.group(1)) or "").strip(), text)


def catalog() -> list[dict]:
    return [{"key": k, "label": label, "hint": hint} for k, (label, hint, _) in tpl.CATALOG.items()]


def _fmt_date(d) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def _fmt_num(n) -> str:
    if n is None or n == "":
        return ""
    n = float(n)
    s = f"{n:,.2f}".rstrip("0").rstrip(".") if n % 1 else f"{int(n):,}"
    return s.replace(",", " ").replace(".", ",")


IDENTITY_KEYS = ["raison_sociale", "forme", "siren", "adresse", "representant", "qualite", "email"]


def identity() -> dict:
    public, _ = get_setting("contracts_identity")
    data = {k: str(public.get(k) or "") for k in IDENTITY_KEYS}
    data["raison_sociale"] = data["raison_sociale"] or "Fitted"
    return data


def save_identity(data: dict):
    set_setting("contracts_identity", {k: str(data.get(k) or "").strip()[:300] for k in IDENTITY_KEYS}, {})


def proposed_values(keys: list[str], brand: dict | None, creator: dict | None, ident: dict) -> dict:
    """Valeurs pré-remplies depuis les fiches ; vide quand on ne sait pas (l'éditeur le signalera)."""
    b, c = brand or {}, creator or {}
    rep = " ".join(x for x in [b.get("prenom_decideur"), b.get("nom_decideur")] if x)
    adresse_b = (b.get("adresse") or "").strip()
    cp_ville = " ".join(y for y in [b.get("code_postal"), b.get("ville")] if y)
    if adresse_b and cp_ville and (b.get("ville") or "").lower() not in adresse_b.lower():
        adresse_b = f"{adresse_b}, {cp_ville}"
    known = {
        "date": _fmt_date(date.today()),
        "marque.nom": b.get("nom"), "marque.siren": b.get("siren"), "marque.adresse": adresse_b,
        "marque.site": b.get("domaine"), "marque.representant": rep,
        "marque.email": b.get("email_decideur") or b.get("email_contact"),
        "createur.nom": c.get("nom"),
        # créateur TikTok sans compte Instagram : son compte TikTok
        "createur.handle": c.get("instagram_handle") or c.get("tiktok_handle"),
        "createur.reseau": ("Instagram" if c.get("instagram_handle") else "TikTok" if c.get("tiktok_handle") else None),
        "createur.email": c.get("email"),
        "montant": _fmt_num(b.get("montant_estime")), "commission": _fmt_num(b.get("commission_pct")),
        "date_debut": _fmt_date(b.get("signature_prevue")) if b.get("signature_prevue") else _fmt_date(date.today()),
        **{f"fitted.{k}": v for k, v in ident.items()},
    }
    out = {}
    for k in keys:
        v = known.get(k)
        if not v and k in tpl.CATALOG:
            v = tpl.CATALOG[k][2]
        out[k] = str(v or "")
    return out


# ── Rendu du texte (markdown simple, HTML échappé d'abord) ────────────────────
# Copie exacte dans dashboard/src/components/contracts/markdown.js : toute modification se fait dans les deux.

def render(text: str, values: dict | None = None) -> str:
    esc = html.escape(text or "", quote=True)
    if values is not None:
        def sub(m):
            v = str(values.get(m.group(1)) or "").strip()
            return html.escape(v, quote=True) if v else f'<mark class="var">{m.group(1)}</mark>'
        esc = VAR_RE.sub(sub, esc)
    inline = lambda s: re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    out, para, items = [], [], []

    def flush():
        if para:
            out.append("<p>" + "<br>".join(inline(x) for x in para) + "</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            items.clear()

    for line in esc.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if not s:
            flush()
        elif m:
            flush()
            n = len(m.group(1))
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif re.match(r"^[-*]\s+", s):
            if para:
                flush()
            items.append(re.sub(r"^[-*]\s+", "", s))
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return "\n".join(out)


# ── Modèles par défaut ────────────────────────────────────────────────────────

def ensure_templates():
    """Insère les trois modèles fournis s'ils n'existent pas encore (un modèle archivé reste archivé)."""
    with cursor() as cur:
        for t in tpl.DEFAULTS:
            cur.execute("INSERT INTO contract_templates (slug, kind, titre, description, body, signers) "
                        "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (slug) DO NOTHING",
                        [t["slug"], t["kind"], t["titre"], t["description"], t["body"], t["signers"]])
        # Modèles fournis avant la source TikTok : « compte Instagram @{{createur.handle}} » devient
        # « compte {{createur.reseau}} @{{createur.handle}} » (seule cette phrase change, le reste est conservé)
        cur.execute("UPDATE contract_templates SET body = replace(body, 'compte Instagram @{{createur.handle}}', "
                    "'compte {{createur.reseau}} @{{createur.handle}}') "
                    "WHERE body LIKE '%%compte Instagram @{{createur.handle}}%%'")


# ── Journal et emails ─────────────────────────────────────────────────────────

def event(cur, contract_id, type_: str, detail: str | None = None, signer_id=None, ip=None, ua=None):
    cur.execute("INSERT INTO contract_events (contract_id, signer_id, type, detail, ip, user_agent) "
                "VALUES (%s, %s, %s, %s, %s, %s)",
                [str(contract_id), str(signer_id) if signer_id else None, type_, detail, ip, ua])


def queue_mail(cur, contract_id, signer: dict, kind: str, subject: str, body: str, redact: list[str]):
    cur.execute("INSERT INTO contract_mails (contract_id, signer_id, kind, to_email, to_name, subject, body, redact) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [str(contract_id), str(signer["id"]), kind, signer["email"], signer["nom"], subject, body, redact])


def fmt_dt(dt: datetime | None, seconds: bool = False) -> str:
    if not dt:
        return ""
    try:
        from zoneinfo import ZoneInfo
        local, zone = dt.astimezone(ZoneInfo("Europe/Paris")), "heure de Paris"
    except Exception:
        local, zone = dt.astimezone(timezone.utc), "UTC"
    return local.strftime("%d/%m/%Y à %H:%M" + (":%S" if seconds else "")) + (f" ({zone})" if seconds else "")


def invite_mail(contract: dict, signer: dict, url: str, reminder: bool = False) -> tuple[str, str]:
    subject = ("Rappel : " if reminder else "") + f"document à signer : {contract['titre']}"
    body = (f"Bonjour {signer['nom']},\n\n"
            + ("Petit rappel : " if reminder else "")
            + f"Fitted vous invite à lire et à signer électroniquement le document « {contract['titre']} ».\n\n"
            f"Pour le lire et le signer : {url}\n\n"
            "Ce lien est personnel, merci de ne pas le transférer. Au moment de signer, un code à usage unique sera envoyé "
            f"à cette adresse pour vérifier qu'il s'agit bien de vous.\n"
            f"Le lien est valable jusqu'au {fmt_dt(contract['expires_at'])[:10]}.\n\n"
            "L'équipe Fitted")
    return subject, body


def otp_mail(contract: dict, signer: dict, code: str) -> tuple[str, str]:
    return ("Votre code de signature Fitted",
            f"Bonjour {signer['nom']},\n\nVoici votre code pour signer « {contract['titre']} » : {code}\n\n"
            f"Il est valable {OTP_TTL} minutes et ne sert qu'une fois. Si vous n'avez pas demandé ce code, ignorez cet "
            "email et prévenez l'équipe Fitted.\n\nL'équipe Fitted")


def completed_mail(contract: dict, signer: dict, url: str) -> tuple[str, str]:
    return (f"Document signé : {contract['titre']}",
            f"Bonjour {signer['nom']},\n\nToutes les parties ont signé « {contract['titre']} ».\n\n"
            f"Vous pouvez consulter et enregistrer le document signé, avec son certificat de signature : {url}\n\n"
            f"Empreinte SHA-256 du document : {contract['sha256']}\n"
            "Ce lien reste valable un an. Pensez à enregistrer le document (bouton « Enregistrer en PDF »).\n\n"
            "L'équipe Fitted")


def mask_email(email: str) -> str:
    user, _, domain = (email or "").partition("@")
    if not domain:
        return ""
    return (user[:2] + "•" * max(1, min(6, len(user) - 2))) + "@" + domain


def otp_hash(signer_id, code: str) -> str:
    key = (os.environ.get("API_SECRET_KEY", "") or "fitted").encode()
    return hmac.new(key, f"{signer_id}:{code}".encode(), hashlib.sha256).hexdigest()


# ── Signature ─────────────────────────────────────────────────────────────────

def check_signature_input(nom: str, signature: str, consent: bool) -> tuple[str, str]:
    nom = re.sub(r"\s+", " ", nom or "").strip()
    if len(nom) < 2 or len(nom) > 120:
        raise HTTPException(400, "Écrivez votre prénom et votre nom.")
    if not consent:
        raise HTTPException(400, "Cochez la case de consentement pour signer.")
    prefix = "data:image/png;base64,"
    if not signature or not signature.startswith(prefix):
        raise HTTPException(400, "Dessinez votre signature dans le cadre.")
    if len(signature) > SIGNATURE_MAX:
        raise HTTPException(413, "Signature trop lourde : effacez-la et recommencez avec un tracé plus simple.")
    try:
        raw = base64.b64decode(signature[len(prefix):], validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(400, "Signature illisible : effacez-la et recommencez.")
    if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) < 60:
        raise HTTPException(400, "Signature illisible : effacez-la et recommencez.")
    return nom, signature


def record_signature(cur, contract: dict, signer: dict, nom: str, signature: str, ip: str, ua: str, method: str) -> bool:
    """Enregistre la signature ; termine le contrat si c'était la dernière. Renvoie True si le contrat est terminé.
    À appeler dans une transaction où la ligne du contrat est verrouillée (FOR UPDATE)."""
    cur.execute("UPDATE contract_signers SET status = 'signed', signed_at = clock_timestamp(), ip = %s, user_agent = %s, "
                "signature_png = %s, nom_saisi = %s, consent_text = %s, method = %s, otp_hash = NULL, otp_expires = NULL "
                "WHERE id = %s AND status NOT IN ('signed', 'declined')",
                [ip, ua, signature, nom, CONSENT, method, str(signer["id"])])
    how = "depuis le CRM Fitted (administrateur connecté)" if method == "crm" else "après vérification du code envoyé par email"
    event(cur, contract["id"], "signed", f"{ROLE_FR[signer['role']]} · {nom} · {how}", signer["id"], ip, ua)
    cur.execute("SELECT COUNT(*) AS n FROM contract_signers WHERE contract_id = %s AND status <> 'signed'", [str(contract["id"])])
    if cur.fetchone()["n"]:
        return False
    cur.execute("UPDATE contracts SET status = 'signed', signed_at = clock_timestamp() WHERE id = %s AND status = 'sent' "
                "RETURNING *", [str(contract["id"])])
    done = cur.fetchone()
    if not done:
        return False
    event(cur, contract["id"], "completed", f"Empreinte SHA-256 : {done['sha256']}")
    cur.execute("SELECT * FROM contract_signers WHERE contract_id = %s ORDER BY ordre", [str(contract["id"])])
    for s in cur.fetchall():
        token, h = new_token()
        cur.execute("UPDATE contract_signers SET doc_token_hash = %s WHERE id = %s", [h, str(s["id"])])
        url = sign_url(token)
        subject, body = completed_mail(done, s, url)
        queue_mail(cur, contract["id"], s, "completed", subject, body, [token])
    return True


def after_completed(contract_id):
    """Effets sur le CRM quand toutes les parties ont signé : journal des fiches, statuts, match."""
    c = fetchone("SELECT * FROM contracts WHERE id = %s", [str(contract_id)])
    if not c:
        return
    text = f"Contrat « {c['titre']} » signé par toutes les parties"
    if c["brand_id"]:
        log("brand", c["brand_id"], "contract", text)
    if c["creator_id"]:
        log("creator", c["creator_id"], "contract", text)
    if c["kind"] == "marque" and c["brand_id"]:
        b = fetchone("SELECT status FROM brands WHERE id = %s", [str(c["brand_id"])])
        if b and b["status"] != "signed":
            set_status("brand", c["brand_id"], b["status"], "signed")
    if c["kind"] == "createur" and c["creator_id"]:
        cr = fetchone("SELECT status FROM creators WHERE id = %s", [str(c["creator_id"])])
        if cr and cr["status"] != "registered":
            set_status("creator", c["creator_id"], cr["status"], "registered")
    if c["kind"] == "tripartite" and c["match_id"]:
        m = execute("UPDATE matches SET status = 'live' WHERE id = %s AND status IN ('proposed', 'accepted') RETURNING *",
                    [str(c["match_id"])])
        if m:
            log("brand", m["brand_id"], "match", "Match passé « En cours » : contrat de collaboration signé")
            log("creator", m["creator_id"], "match", "Match passé « En cours » : contrat de collaboration signé")


def expire_overdue():
    with cursor() as cur:
        cur.execute("UPDATE contracts SET status = 'expired' WHERE status = 'sent' AND expires_at < NOW() RETURNING id")
        for r in cur.fetchall():
            event(cur, r["id"], "expired", "Délai de signature dépassé")


def log_prospects(contract: dict, text: str):
    if contract.get("brand_id"):
        log("brand", contract["brand_id"], "contract", text)
    if contract.get("creator_id"):
        log("creator", contract["creator_id"], "contract", text)


# ── Document final et certificat ──────────────────────────────────────────────

LOGO = ('<svg viewBox="0 0 100 100" width="26" height="26" aria-hidden="true"><path d="M14 14 H60 V34 H34 V86 H14 Z" '
        'fill="#0E0E11"/><path d="M66 40 H86 V86 H40 V66 H66 Z" fill="#2E44FF"/></svg>')

DOC_CSS = """
*{box-sizing:border-box}
body{margin:0;background:#E9EAEE;color:#15161A;font:15px/1.6 "Plus Jakarta Sans",system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-font-smoothing:antialiased}
.bar{position:sticky;top:0;z-index:2;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:10px 16px;background:#0E0E11;color:#F4F5F8}
.bar span{font-size:13px;color:#A3A7B4}
.bar button{font:700 14px "Plus Jakarta Sans",system-ui,sans-serif;background:#2E44FF;color:#fff;border:0;border-radius:12px;padding:10px 16px;cursor:pointer}
.paper{max-width:820px;margin:24px auto;background:#fff;padding:48px 56px;border-radius:6px;box-shadow:0 8px 30px rgba(0,0,0,.08)}
.head{display:flex;align-items:center;justify-content:space-between;gap:16px;border-bottom:2px solid #15161A;padding-bottom:14px;margin-bottom:28px}
.brand{display:flex;align-items:center;gap:10px;font-weight:800;font-size:22px;letter-spacing:-.02em}
.ref{font:12px/1.4 "JetBrains Mono",ui-monospace,monospace;color:#5B5F6B;text-align:right}
.notice{border:1px solid #F59E0B;background:#FFF7E8;color:#7A4B00;border-radius:8px;padding:10px 14px;font-size:13px;margin-bottom:24px}
.doc h1{font-size:24px;line-height:1.25;letter-spacing:-.02em;margin:0 0 18px}
.doc h2{font-size:16px;margin:26px 0 8px}
.doc h3{font-size:15px;margin:20px 0 6px}
.doc p{margin:0 0 12px}
.doc ul{margin:0 0 12px;padding-left:22px}
.doc li{margin:3px 0}
.sigs{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:16px;margin-top:36px}
.sig{border:1px solid #D9DBE1;border-radius:8px;padding:12px 14px;break-inside:avoid}
.sig b{display:block}
.sig img{display:block;max-width:100%;height:70px;object-fit:contain;margin:8px 0}
.muted{color:#5B5F6B;font-size:12px}
.mono{font-family:"JetBrains Mono",ui-monospace,monospace;font-size:12px;word-break:break-all}
.cert{margin-top:40px;border-top:2px solid #15161A;padding-top:22px;break-before:page;page-break-before:always}
.cert h2{font-size:20px;letter-spacing:-.01em;margin:0 0 6px}
.cert h3{font-size:14px;margin:22px 0 8px;text-transform:uppercase;letter-spacing:.06em;color:#5B5F6B}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th,td{text-align:left;vertical-align:top;padding:6px 8px;border-bottom:1px solid #E3E5EA}
th{width:34%;color:#5B5F6B;font-weight:600}
.log th{width:auto}
.signer{border:1px solid #D9DBE1;border-radius:8px;margin-bottom:12px;overflow:hidden;break-inside:avoid}
.signer table th{width:30%}
.legal{font-size:12px;color:#5B5F6B;margin-top:20px}
@media (max-width:640px){.paper{margin:0;border-radius:0;padding:24px 18px}.head{flex-direction:column;align-items:flex-start}.ref{text-align:left}th{width:40%}}
@media print{body{background:#fff}.bar{display:none}.paper{margin:0;max-width:none;box-shadow:none;padding:0}@page{margin:18mm 16mm}}
"""


def document_html(contract_id) -> str:
    c = fetchone("SELECT * FROM contracts WHERE id = %s", [str(contract_id)])
    if not c:
        raise HTTPException(404, "Contrat introuvable")
    signers = fetchall("SELECT * FROM contract_signers WHERE contract_id = %s ORDER BY ordre", [str(contract_id)])
    events = fetchall("SELECT e.*, s.nom AS signer_nom, s.role AS signer_role FROM contract_events e "
                      "LEFT JOIN contract_signers s ON s.id = e.signer_id WHERE e.contract_id = %s "
                      "ORDER BY e.created_at, e.id", [str(contract_id)])
    e = lambda v: html.escape(str(v or ""), quote=True)
    if c["status"] == "draft":
        body_html = render(c["body"], c["variables"] or {})
    else:
        body_html = render(c["body"])
    notice = ""
    if c["status"] != "signed":
        notice = (f'<div class="notice">Document non finalisé : {e(STATUS_FR.get(c["status"], c["status"]))}. '
                  "Seule la version signée par toutes les parties fait foi.</div>")
    sigs = []
    for s in signers:
        img = f'<img src="{e(s["signature_png"])}" alt="Signature de {e(s["nom_saisi"])}">' if s["signature_png"] else ""
        state = (f"Signé le {e(fmt_dt(s['signed_at']))}" if s["status"] == "signed"
                 else "Refusé" if s["status"] == "declined" else "En attente de signature")
        sigs.append(f'<div class="sig"><span class="muted">{e(ROLE_FR[s["role"]])}</span><b>{e(s["nom_saisi"] or s["nom"])}</b>'
                    f'{img}<span class="muted">{state}</span></div>')
    signer_blocks = []
    for s in signers:
        method = {"email_otp": "Code à usage unique envoyé par email à l'adresse ci-dessus, puis saisi",
                  "crm": "Accès administrateur authentifié au CRM Fitted"}.get(s["method"], "—")
        rows = [("Rôle", ROLE_FR[s["role"]]), ("Nom", s["nom"]), ("Email", s["email"]),
                ("Statut", {"signed": "Signé", "declined": "Refusé", "viewed": "Consulté"}.get(s["status"], "En attente")),
                ("Nom saisi", s["nom_saisi"] or "—"), ("Vérification", method),
                ("Consentement", s["consent_text"] or "—"),
                ("Signé le", fmt_dt(s["signed_at"], True) + (f" · {s['signed_at'].astimezone(timezone.utc).isoformat()}" if s["signed_at"] else "") or "—"),
                ("Navigateur", s["user_agent"] or "—")]   # l'adresse IP reste dans le journal interne, pas dans le document
        if s["status"] == "declined":
            rows.append(("Motif du refus", s["decline_reason"] or "—"))
        signer_blocks.append('<div class="signer"><table>' + "".join(
            f"<tr><th>{e(k)}</th><td>{e(v) if k != 'Navigateur' else '<span class=mono>' + e(v) + '</span>'}</td></tr>"
            for k, v in rows) + "</table></div>")
    log_rows = "".join(
        f"<tr><td class='mono'>{e(fmt_dt(ev['created_at'], True))}</td><td>{e(EVENT_FR.get(ev['type'], ev['type']))}"
        f"{' · ' + e(ev['detail']) if ev['detail'] else ''}</td>"
        f"<td>{e((ROLE_FR.get(ev['signer_role'], '') + ' · ' + ev['signer_nom']) if ev['signer_nom'] else '—')}</td></tr>"
        for ev in events)
    info = [("Document", c["titre"]), ("Référence", str(c["id"])),
            ("Empreinte SHA-256 du texte", c["sha256"] or "Calculée à l'envoi"),
            ("Statut", STATUS_FR.get(c["status"], c["status"])), ("Envoyé le", fmt_dt(c["sent_at"], True) or "—"),
            ("Terminé le", fmt_dt(c["signed_at"], True) or "—")]
    info_html = "".join(f"<tr><th>{e(k)}</th><td{' class=mono' if k.startswith('Empreinte') or k == 'Référence' else ''}>{e(v)}</td></tr>"
                        for k, v in info)
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(c['titre'])}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>{DOC_CSS}</style></head>
<body>
<div class="bar"><span>Pour garder une copie : « Enregistrer en PDF », puis choisis « Enregistrer au format PDF ».</span>
<button type="button" onclick="window.print()">Enregistrer en PDF</button></div>
<main class="paper">
<div class="head"><div class="brand">{LOGO}<span>fitted</span></div>
<div class="ref">Réf. {e(str(c['id'])[:8].upper())}<br>{e(STATUS_FR.get(c['status'], c['status']))}</div></div>
{notice}
<article class="doc">{body_html}</article>
<section class="sigs">{''.join(sigs)}</section>
<section class="cert">
<h2>Certificat de signature électronique</h2>
<p class="muted">Dossier de preuve établi par Fitted pour ce document.</p>
<table>{info_html}</table>
<h3>Signataires</h3>
{''.join(signer_blocks)}
<h3>Journal des événements</h3>
<table class="log"><tr><th>Date</th><th>Événement</th><th>Signataire</th></tr>{log_rows}</table>
<p class="legal">Signature électronique simple au sens du règlement (UE) n° 910/2014 (eIDAS) et des articles 1366 et 1367
du Code civil. Le texte a été figé lors de l'envoi : son empreinte SHA-256 permet de vérifier qu'il n'a pas été modifié
depuis. Les horodatages proviennent de l'horloge du serveur Fitted. Chaque signataire a été identifié par un lien
personnel et, sauf signature depuis le CRM par un administrateur connecté, par un code à usage unique envoyé à son
adresse email.</p>
</section>
</main>
</body></html>"""
