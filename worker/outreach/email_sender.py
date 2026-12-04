import smtplib
import json
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.utils import formataddr, make_msgid
from datetime import datetime, timezone
from openai import OpenAI
from config import SMTP_EMAIL, SMTP_PASSWORD, SMTP_HOST, SMTP_PORT, OPENROUTER_API_KEY
from database import save_message, update_brand

logger   = logging.getLogger(__name__)
FREE_MODEL = "meta-llama/llama-3.3-70b-instruct:free"
llm = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
    default_headers={"HTTP-Referer": "https://fitted.fr"},
)

SYSTEM = ("Tu es Fitted. Rédige un email de prospection court (5-7 lignes), direct, sans jargon. "
          "Mentionne 1 détail spécifique de la marque. Termine par une question ouverte. "
          "Réponds UNIQUEMENT avec JSON : {\"subject\": \"...\", \"body\": \"...\"}. Langue : français.")

def personalize(brand: dict, template: str) -> dict:
    prompt = (f"Marque: {brand.get('nom')}, secteur: {brand.get('secteur')}, "
              f"ville: {brand.get('ville')}, e-commerce: {brand.get('est_ecommerce')}, "
              f"pub Meta: {brand.get('a_pub_meta')}.\nTemplate: {template}")
    try:
        resp = llm.chat.completions.create(
            model=FREE_MODEL,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            max_tokens=400, temperature=0.7,
        )
        return json.loads(resp.choices[0].message.content.strip())
    except Exception:
        prenom = brand.get("prenom_decideur", "")
        return {
            "subject": "Des créateurs dans votre univers — Fitted",
            "body": f"Bonjour{' ' + prenom if prenom else ''},\n\n{template}",
        }

def send_email(to_email: str, to_name: str, subject: str, body: str) -> str | None:
    msg = MIMEMultipart("alternative")
    msg["From"]    = formataddr(("Fitted", SMTP_EMAIL))
    msg["To"]      = formataddr((to_name, to_email))
    msg["Subject"] = subject
    msg_id = make_msgid(domain=SMTP_EMAIL.split("@")[-1])
    msg["Message-ID"] = msg_id
    msg.attach(MIMEText(body, "plain", "utf-8"))
    msg.attach(MIMEText(
        f"<div style='font-family:sans-serif;max-width:600px'>{body.replace(chr(10),'<br>')}"
        f"<br><br><small style='color:#999'>Pour ne plus recevoir nos emails, répondez STOP.</small></div>",
        "html", "utf-8",
    ))
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as s:
            s.starttls()
            s.login(SMTP_EMAIL, SMTP_PASSWORD)
            s.sendmail(SMTP_EMAIL, to_email, msg.as_string())
        return msg_id
    except Exception as e:
        logger.error(f"SMTP -> {to_email}: {e}")
        return None

def send_brand_email(brand: dict, template_body: str, sequence_id: str = None, step: int = 1) -> bool:
    email = brand.get("email_decideur") or brand.get("email_contact")
    if not email:
        return False
    to_name = f"{brand.get('prenom_decideur','')} {brand.get('nom_decideur','')}".strip() or brand.get("nom", "")
    p = personalize(brand, template_body)
    msg_id = send_email(email, to_name, p["subject"], p["body"])
    if not msg_id:
        return False
    save_message({
        "type": "email", "direction": "outbound", "brand_id": brand["id"],
        "sequence_id": sequence_id, "step": step,
        "subject": p["subject"], "body": p["body"],
        "external_id": msg_id, "sent_at": datetime.now(timezone.utc).isoformat(),
    })
    update_brand(brand["id"], {"status": "contacted"})
    return True
