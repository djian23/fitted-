"""
Envoi d'emails via SMTP Gmail (domaine secondaire).
Personnalisation via OpenRouter (modèle gratuit).
"""
import smtplib
import logging
import json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, make_msgid
from openai import OpenAI
from config import SMTP_EMAIL, SMTP_PASSWORD, SMTP_HOST, SMTP_PORT, OPENROUTER_API_KEY
from database import save_message, get_db

logger = logging.getLogger(__name__)

llm = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={"HTTP-Referer": "https://fitted.fr"},
)
FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"

BRAND_EMAIL_SYSTEM = """Tu es Fitted, une plateforme qui connecte des marques avec des micro-influenceurs français.
Rédige un email de prospection court (5-7 lignes max), direct, sans jargon.
Mentionne 1 détail spécifique de la marque. Termine par une question ouverte simple.
Réponds UNIQUEMENT avec un JSON : {{"subject": "...", "body": "..."}}
Langue : français."""

def personalize_email(brand: dict, template_body: str) -> dict:
    prompt = f"""Marque : {brand.get('nom')}
Secteur : {brand.get('secteur')}
Ville : {brand.get('ville')}
Décideur : {brand.get('prenom_decideur', '')} {brand.get('nom_decideur', '')}
E-commerce : {brand.get('est_ecommerce')}
Pub Meta active : {brand.get('a_pub_meta')}

Template de base : {template_body}

Personnalise cet email pour cette marque spécifique."""

    try:
        resp = llm.chat.completions.create(
            model=FREE_MODEL,
            messages=[
                {"role": "system", "content": BRAND_EMAIL_SYSTEM},
                {"role": "user", "content": prompt},
            ],
            max_tokens=400,
            temperature=0.7,
        )
        return json.loads(resp.choices[0].message.content.strip())
    except Exception as e:
        logger.debug(f"Personnalisation email échouée: {e}")
        prenom = brand.get("prenom_decideur", "")
        return {
            "subject": f"Des créateurs dans votre univers — Fitted",
            "body": f"Bonjour{' ' + prenom if prenom else ''},\n\n{template_body}",
        }

def send_email(to_email: str, to_name: str, subject: str, body: str) -> str | None:
    """Envoie un email et retourne le message-id."""
    msg = MIMEMultipart("alternative")
    msg["From"]    = formataddr(("Fitted", SMTP_EMAIL))
    msg["To"]      = formataddr((to_name, to_email))
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain=SMTP_EMAIL.split("@")[-1])

    # Version texte + HTML simple
    text_part = MIMEText(body, "plain", "utf-8")
    html_body = body.replace("\n", "<br>")
    html_part = MIMEText(
        f"<div style='font-family:sans-serif;max-width:600px'>{html_body}"
        f"<br><br><small style='color:#999'>Pour ne plus recevoir nos emails, "
        f"répondez avec STOP.</small></div>",
        "html",
        "utf-8",
    )
    msg.attach(text_part)
    msg.attach(html_part)

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.starttls()
            server.login(SMTP_EMAIL, SMTP_PASSWORD)
            server.sendmail(SMTP_EMAIL, to_email, msg.as_string())
        return msg["Message-ID"]
    except Exception as e:
        logger.error(f"SMTP error -> {to_email}: {e}")
        return None

def send_brand_email(brand: dict, template_body: str, sequence_id: str = None, step: int = 1) -> bool:
    email = brand.get("email_decideur") or brand.get("email_contact")
    if not email:
        return False

    to_name = f"{brand.get('prenom_decideur', '')} {brand.get('nom_decideur', '')}".strip() or brand.get("nom", "")
    personalized = personalize_email(brand, template_body)

    msg_id = send_email(email, to_name, personalized["subject"], personalized["body"])
    if not msg_id:
        return False

    from datetime import datetime, timezone
    save_message({
        "type": "email",
        "direction": "outbound",
        "brand_id": brand["id"],
        "sequence_id": sequence_id,
        "step": step,
        "subject": personalized["subject"],
        "body": personalized["body"],
        "external_id": msg_id,
        "sent_at": datetime.now(timezone.utc).isoformat(),
    })

    get_db().table("brands").update({"status": "contacted"}).eq("id", brand["id"]).execute()
    return True
