"""Mode démo : un CRM complet rempli de données fictives, dans le schéma Postgres « demo ».

- Activé par l'en-tête x-demo: 1 (la clé admin reste obligatoire).
- Le schéma est recréé s'il n'existe pas, s'il a plus de 24 h, ou sur demande (« Réinitialiser »).
- Rien ne sort : le robot (worker) ne lit jamais ce schéma. Un « tick » simule son travail :
  emails en attente → envoyés, recherches → terminées avec des prospects fictifs, scores recalculés.
- Sites en .example, comptes en .demo : aucune donnée ne renvoie vers une vraie personne ou entreprise.
"""
import json
import random
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter

from db import cursor

router = APIRouter()

MAX_AGE = 24 * 3600
_lock = threading.Lock()
_checked_at = 0.0
_ticked_at = 0.0

SETTINGS = {
    "secrets_ready": True,
    "mail": {"mode": "google", "email": "equipe@fitted.example", "smtp_host": None, "smtp_port": None,
             "imap_host": None, "imap_port": None, "connected_at": None, "from_name": "Fitted",
             "signature": "L'équipe Fitted\nfitted.fr", "daily_limit": 40, "connected": True},
    "google": {"client_id": "demo.apps.googleusercontent.com", "has_secret": True, "redirect_uri": ""},
    "integrations": {**{k: True for k in ("hiker_api_key", "apify_api_token", "outscraper_api_key", "meta_access_token",
                                          "instagram_username", "instagram_password", "openrouter_api_key",
                                          "groq_api_key", "gemini_api_key", "cloudflare_api_token", "cloudflare_account_id")},
                     **{k: False for k in ("sambanova_api_key", "nvidia_api_key", "zai_api_key")}},
    "worker": {"online": True, "seen_at": None, "mail": True},
    # Chiffres fictifs : 4 fournisseurs branchés, l'un en pause pour la journée.
    "llm": {
        "providers": [
            {"id": "groq", "configured": True, "partial": False, "keyless": False, "trains": False, "excluded": False,
             "budget": 240, "models": ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"], "models_count": 3,
             "requests_today": 96, "calls_today": 91, "cooling": ["openai/gpt-oss-120b"], "paused_until": None,
             "last_model": "qwen/qwen3.8-27b", "last_ok_at": None, "last_error": "openai/gpt-oss-120b : quota du jour atteint"},
            {"id": "gemini", "configured": True, "partial": False, "keyless": False, "trains": False, "excluded": False,
             "budget": 250, "models": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemma-4-31b-it"],
             "models_count": 4, "requests_today": 58, "calls_today": 57, "cooling": [], "paused_until": None,
             "last_model": "gemini-3.5-flash-lite", "last_ok_at": None, "last_error": None},
            {"id": "cloudflare", "configured": True, "partial": False, "keyless": False, "trains": False, "excluded": False,
             "budget": 150, "models": ["@cf/google/gemma-4-26b-a4b-it", "@cf/openai/gpt-oss-120b"], "models_count": 4,
             "requests_today": 150, "calls_today": 148, "cooling": [], "paused_until": "2099-01-01T00:05:00+00:00",
             "last_model": "@cf/google/gemma-4-26b-a4b-it", "last_ok_at": None, "last_error": "Quota gratuit du jour atteint"},
            {"id": "ovhcloud", "configured": False, "partial": False, "keyless": True, "trains": False, "excluded": False,
             "budget": 200, "models": [], "models_count": 0, "requests_today": 0, "calls_today": 0, "cooling": [],
             "paused_until": None, "last_model": None, "last_ok_at": None, "last_error": None},
            {"id": "sambanova", "configured": False, "partial": False, "keyless": False, "trains": False, "excluded": False,
             "budget": 40, "models": [], "models_count": 0, "requests_today": 0, "calls_today": 0, "cooling": [],
             "paused_until": None, "last_model": None, "last_ok_at": None, "last_error": None},
            {"id": "nvidia", "configured": False, "partial": False, "keyless": False, "trains": True, "excluded": False,
             "budget": 300, "models": [], "models_count": 0, "requests_today": 0, "calls_today": 0, "cooling": [],
             "paused_until": None, "last_model": None, "last_ok_at": None, "last_error": None},
            {"id": "zai", "configured": False, "partial": False, "keyless": False, "trains": True, "excluded": False,
             "budget": 200, "models": [], "models_count": 0, "requests_today": 0, "calls_today": 0, "cooling": [],
             "paused_until": None, "last_model": None, "last_ok_at": None, "last_error": None},
            {"id": "openrouter", "configured": True, "partial": False, "keyless": False, "trains": True, "excluded": False,
             "budget": 45, "models": ["google/gemma-4-31b-it:free", "nvidia/nemotron-3.5-lightning:free"], "models_count": 12,
             "requests_today": 3, "calls_today": 3, "cooling": [], "paused_until": None,
             "last_model": "nvidia/nemotron-3.5-lightning:free", "last_ok_at": None, "last_error": None},
        ],
        "order": ["groq", "gemini", "cloudflare", "ovhcloud", "sambanova", "nvidia", "zai", "openrouter"],
        "exclude_training": False, "keyless": [], "active": 4, "budget": 685, "models": 23,
        "requests_today": 307, "calls_today": 299, "cooling": ["groq:openai/gpt-oss-120b"], "paused_until": None,
        "last_model": "qwen/qwen3.8-27b", "last_provider": "groq", "last_ok_at": None,
        "last_error": "Groq · openai/gpt-oss-120b : quota du jour atteint"},
    "tiktok": {"daily_budget_usd": 5.0, "spent_today_usd": 1.37, "results_today": 296, "remaining_usd": 3.63},
    "demo": True,
}


def settings() -> dict:
    now = datetime.now(timezone.utc).isoformat()
    s = json.loads(json.dumps(SETTINGS))
    s["worker"]["seen_at"] = s["mail"]["connected_at"] = s["llm"]["last_ok_at"] = now
    s["integrations"].update(unipile=True, unipile_linkedin=True)          # comptes Unipile fictifs (.demo)
    try:
        from routers.unipile import alerts
        s["pauses"] = {"mail": None, "dm": None, "unipile": alerts()}
    except Exception:
        s["pauses"] = {"mail": None, "dm": None, "unipile": []}
    return s


# ── Cycle de vie ──────────────────────────────────────────────────────────────

def _seeded_at() -> float | None:
    try:
        with cursor("public") as cur:
            # Une démo créée avant l'ajout des contrats est recréée (tables manquantes)
            cur.execute("SELECT value FROM demo.settings WHERE key = 'demo_seeded_at' "
                        "AND to_regclass('demo.contract_mails') IS NOT NULL AND to_regclass('demo.form_hits') IS NOT NULL "
                        "AND to_regclass('demo.conversation_state') IS NOT NULL AND to_regclass('demo.unipile_accounts') IS NOT NULL "
                        "AND to_regclass('demo.apify_usage') IS NOT NULL AND to_regclass('demo.mailbox') IS NOT NULL "
                        "AND to_regclass('demo.error_log') IS NOT NULL AND to_regclass('demo.error_log_days') IS NOT NULL")
            row = cur.fetchone()
            return float(row["value"]["ts"]) if row else None
    except Exception:
        return None


def prepare():
    """Avant chaque requête démo : crée les données si besoin, puis simule le travail du robot."""
    global _checked_at, _ticked_at
    now = time.time()
    if now - _checked_at > 60:
        with _lock:
            if now - _checked_at > 60:
                seeded = _seeded_at()
                if seeded is None or now - seeded > MAX_AGE:
                    reset()
                _checked_at = time.time()
    if now - _ticked_at > 4:
        _ticked_at = now
        try:
            tick()
        except Exception:
            pass


def reset():
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with cursor("public") as cur:
        cur.execute("DROP SCHEMA IF EXISTS demo CASCADE; CREATE SCHEMA demo")
    with cursor("demo") as cur:
        cur.execute(sql)
        seed(cur)
        cur.execute("INSERT INTO settings (key, value) VALUES ('demo_seeded_at', %s) "
                    "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value", [json.dumps({"ts": time.time()})])


@router.post("/reset")
def reset_endpoint():
    global _checked_at
    with _lock:
        reset()
        _checked_at = time.time()
    return {"ok": True}


# ── Simulation du robot ───────────────────────────────────────────────────────

PREFIX = ["Maison", "Atelier", "Studio", "Collectif", "Les Ateliers", "Comptoir"]
WORDS = ["Alba", "Brise", "Céleste", "Dune", "Écume", "Flore", "Givre", "Iris", "Jade", "Lys", "Mauve", "Opaline",
         "Perle", "Sable", "Vanille", "Zéphyr", "Ombre", "Corail", "Nuage", "Sorbet"]
FIRST = ["lea", "ines", "camille", "chloe", "manon", "jade", "louise", "alice", "nina", "zoe", "romane", "hugo",
         "theo", "lucas", "emma", "clara", "anna", "lina", "mila", "rose"]
VILLES = ["Paris", "Lyon", "Marseille", "Bordeaux", "Lille", "Nantes", "Toulouse", "Nice", "Rennes", "Montpellier"]


def _slug(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return "".join(ch for ch in t if ch.isalnum())


def _fake_brand(rng, domaine, ville, search_id):
    nom = f"{rng.choice(PREFIX)} {rng.choice(WORDS)}"
    slug = f"{_slug(nom)}{rng.randint(10, 999)}"
    has_mail = rng.random() < 0.7
    return dict(nom=nom, domaine=f"{slug}.example", secteur=domaine, ville=ville or rng.choice(VILLES),
                instagram_handle=f"{slug}.demo", instagram_followers=rng.choice([2400, 8600, 15200, 41000, 120000]),
                email_contact=f"contact@{slug}.example" if has_mail else None,
                prenom_decideur=rng.choice(["Camille", "Inès", "Hugo", None]),
                est_ecommerce=rng.random() < 0.75, a_pub_meta=rng.random() < 0.4, nb_pubs_meta=rng.choice([None, 2, 6, 11]),
                plateforme=rng.choice(["Shopify", "WooCommerce", "PrestaShop", None]), source="instagram",
                description="Marque française indépendante (données fictives).", search_id=search_id)


def _fake_creator(rng, domaine, ville, search_id, fmin, fmax):
    first = rng.choice(FIRST)
    handle = f"{first}.{_slug(domaine)[:8]}{rng.randint(1, 99)}.demo"
    followers = rng.randint(max(fmin or 5000, 1000), max(fmax or 100000, 2000))
    return dict(instagram_handle=handle, instagram_pk=str(rng.randint(10**8, 10**9)), nom=f"{first.title()} (fictif)",
                niche=domaine, followers=followers, engagement_rate=round(rng.uniform(0.8, 5.5), 2),
                avg_views=int(followers * rng.uniform(0.2, 1.2)), ville=ville or rng.choice(VILLES), pays="FR",
                email=f"{first}.{rng.randint(1, 99)}@mail.example" if rng.random() < 0.6 else None,
                partenariats_count=rng.choice([0, 0, 1, 2, 4]), posts_par_semaine=round(rng.uniform(0.5, 5), 1),
                dernier_post_at=datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 30)),
                bio="Créatrice de contenu (profil fictif de démonstration)", source_tag=f"#{_slug(domaine)}",
                search_id=search_id)


def _fake_tiktok(rng, domaine, search_id, fmin, fmax):
    """Créateur TikTok fictif (pseudo en .demo, aucun appel réseau)."""
    first = rng.choice(FIRST)
    handle = f"{first}.{_slug(domaine)[:8]}{rng.randint(1, 99)}.tt.demo"
    followers = rng.randint(max(fmin or 5000, 1000), max(fmax or 100000, 2000))
    return dict(tiktok_handle=handle, tiktok_url=f"https://www.tiktok.com/@{handle}", source="tiktok",
                nom=f"{first.title()} (fictif)", niche=domaine, tiktok_followers=followers,
                tiktok_videos=rng.randint(60, 400), tiktok_engagement=round(rng.uniform(3, 14), 2),
                tiktok_avg_views=int(followers * rng.uniform(0.3, 2.5)), tiktok_posts_semaine=round(rng.uniform(1, 6), 1),
                tiktok_last_post_at=datetime.now(timezone.utc) - timedelta(days=rng.randint(0, 40)),
                tiktok_checked_at=datetime.now(timezone.utc), ville=rng.choice(VILLES), pays="FR",
                email=f"{first}.tt{rng.randint(1, 99)}@mail.example" if rng.random() < 0.4 else None,
                bio="Créatrice TikTok (profil fictif de démonstration)", source_tag=f"#{_slug(domaine)}",
                search_id=search_id)


def _insert(cur, table, row):
    cols = list(row)
    cur.execute(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                f"ON CONFLICT DO NOTHING RETURNING id", list(row.values()))
    r = cur.fetchone()
    return r["id"] if r else None


def tick():
    with cursor("demo") as cur:
        # Emails mis en file → envoyés
        cur.execute("UPDATE messages SET status = 'sent', sent_at = NOW(), from_email = 'equipe@fitted.example' "
                    "WHERE status = 'queued' AND direction = 'outbound' RETURNING brand_id, creator_id")
        for m in cur.fetchall():
            if m["brand_id"]:
                cur.execute("UPDATE brands SET status = 'contacted' WHERE id = %s AND status IN ('discovered', 'qualified')", [m["brand_id"]])
            if m["creator_id"]:
                cur.execute("UPDATE creators SET status = 'contacted' WHERE id = %s AND status IN ('discovered', 'qualified')", [m["creator_id"]])
        # Lien personnel de formulaire dans un email « envoyé » : jeton masqué, comme le fait le robot
        cur.execute(r"UPDATE messages SET body = regexp_replace(body, '(/f/)(?!public/)[A-Za-z0-9_-]{32}', '\1[lien personnel]', 'g') "
                    "WHERE direction = 'outbound' AND status = 'sent' AND body ~ '/f/[A-Za-z0-9_-]{32}'")
        # Emails de contrat (invitation, code, confirmation) → « envoyés », code et lien effacés du corps
        cur.execute("SELECT id, body, redact FROM contract_mails WHERE status = 'queued'")
        for m in cur.fetchall():
            body = m["body"]
            for secret in m["redact"] or []:
                body = body.replace(secret, "[masqué]")
            cur.execute("UPDATE contract_mails SET status = 'sent', sent_at = NOW(), body = %s, redact = NULL WHERE id = %s",
                        [body, m["id"]])
        # Recherches : en attente → en cours → terminées avec des prospects fictifs
        cur.execute("UPDATE searches SET status = 'done', finished_at = NOW() WHERE status = 'running' "
                    "AND started_at < NOW() - interval '6 seconds' RETURNING *")
        for s in cur.fetchall():
            rng = random.Random(str(s["id"]))
            n = min(s["max_results"], rng.randint(6, 12))
            new = 0
            srcs = s["sources"] or ["instagram"]
            for j in range(n):
                tiktok = s["target"] == "creator" and "tiktok" in srcs and ("instagram" not in srcs or j % 2 == 1)
                row = (_fake_brand(rng, s["domaine"], s["ville"], s["id"]) if s["target"] == "brand"
                       else _fake_tiktok(rng, s["domaine"], s["id"], s["followers_min"], s["followers_max"]) if tiktok
                       else _fake_creator(rng, s["domaine"], s["ville"], s["id"], s["followers_min"], s["followers_max"]))
                if s["target"] == "brand" and "linkedin" in (s["sources"] or []):
                    slug = row["domaine"].split(".")[0]
                    row.update(source="linkedin", linkedin_url=f"https://www.linkedin.com/company/{slug}-demo/",
                               effectif=rng.choice(["11 à 50 salariés", "2 à 10 salariés", "51 à 200 salariés"]))
                bid = _insert(cur, "brands" if s["target"] == "brand" else "creators", row)
                new += bool(bid)
                if bid and s["target"] == "brand" and (s.get("options") or {}).get("decideurs"):
                    first = rng.choice(["Camille", "Inès", "Hugo", "Léa", "Nina"])
                    _insert(cur, "contacts", {"brand_id": bid, "nom": f"{first} Exemple", "role": rng.choice(
                        ["Fondatrice", "Directeur marketing", "Responsable partenariats"]), "principal": True,
                        "linkedin": f"https://www.linkedin.com/in/{_slug(first)}-{slug}-demo/", "source": "linkedin"})
            details = {src: {"found": n // len(srcs), "new": new // len(srcs)} for src in srcs}
            if "tiktok" in details:                 # coût simulé, comme le rapporte la vraie recherche
                details["tiktok"].update(resultats_apify=60 + n * 8, cout_usd=round(0.4 + n * 0.03, 2), fusionnes=0)
            cur.execute("UPDATE searches SET checked_count = %s, found_count = %s, new_count = %s, details = %s WHERE id = %s",
                        [n * 4, n, new, json.dumps(details), s["id"]])
        cur.execute("UPDATE searches SET status = 'running', started_at = NOW() WHERE status = 'pending'")
        # Scores et qualification, comme le robot
        cur.execute("UPDATE brands b SET score = brand_score(b), scored_at = NOW() WHERE b.score IS DISTINCT FROM brand_score(b)")
        cur.execute("UPDATE creators c SET score = creator_score(c), scored_at = NOW() WHERE c.score IS DISTINCT FROM creator_score(c)")
        cur.execute("UPDATE brands SET status = 'qualified' WHERE status = 'discovered' AND score >= 40 "
                    "AND (COALESCE(email_decideur, email_contact) IS NOT NULL OR instagram_handle IS NOT NULL)")
        cur.execute("UPDATE creators SET status = 'qualified' WHERE status = 'discovered' AND score >= 40")


# ── Données de départ ─────────────────────────────────────────────────────────

BRANDS = [("Maison Sélène", "mode"), ("Atelier Brume", "mode"), ("Lune & Lin", "mode"), ("Pétale Studio", "beaute"),
          ("Côte Opale Bijoux", "bijoux"), ("Verveine Studio", "bienetre"), ("Octave Denim", "mode"),
          ("Les Petits Fours", "food"), ("Nacre Cosmétiques", "beaute"), ("Olympe Sport", "sport"), ("Hélianthe", "bijoux"),
          ("Cèdre Maison", "maison"), ("Mira Skincare", "beaute"), ("Joaillerie Azur", "bijoux"),
          ("Sauge Bien-être", "bienetre"), ("Fleur de Sel Traiteur", "food"), ("Indigo Atelier", "mode"),
          ("Ambre Bougies", "maison"), ("Rive Vintage", "mode"), ("Paloma Swim", "mode"), ("Tilleul & Co", "lifestyle"),
          ("Orée Parfums", "beaute"), ("Saison Lingerie", "mode"), ("Bleu Minuit", "lifestyle"), ("Capucine Kids", "lifestyle"),
          ("Granit Outdoor", "sport"), ("Maison Ortie", "maison"), ("Pampa Céramique", "maison"),
          ("Aube Maroquinerie", "mode"), ("Mistral Running", "sport"), ("Clémentine Kids", "lifestyle"),
          ("Oseille Épicerie", "food")]
CATEGORIE = {"mode": "Boutique de vêtements", "beaute": "Institut de beauté", "bijoux": "Bijouterie", "food": "Épicerie fine",
             "sport": "Magasin de sport", "maison": "Magasin de décoration", "bienetre": "Centre de bien-être",
             "lifestyle": "Concept store"}
CREATORS = ["lea.dressing", "camille.glow", "ines.bijoux", "hugo.runs", "chloe.homedeco", "sarah.foodie",
            "emma.slowlife", "louise.makeup", "jade.vintage", "nina.yogaflow", "manon.petitsplats", "clara.minimal",
            "zoe.skincare", "lucie.outfit", "alice.maison", "romane.sport", "juliette.bijoux", "margaux.style",
            "elise.green", "anais.beauty", "pauline.mode", "oceane.fit", "lola.cuisine", "eva.lifestyle",
            "maelle.deco", "salome.style"]
DOM = ["mode", "beaute", "bijoux", "lifestyle", "food", "sport", "maison", "bienetre"]
LABEL = {"mode": "mode", "beaute": "beauté", "bijoux": "bijoux", "lifestyle": "lifestyle", "food": "food",
         "sport": "sport", "maison": "maison & déco", "bienetre": "bien-être"}
SRC = ["instagram", "google_maps", "meta_ads", "registre", "manuel"]

BRAND_STEPS = [
    dict(subject="Des créateurs {domaine} pour {marque}", delay_days=0,
         body="Bonjour {prenom},\n\n{accroche}.\n\nFitted sélectionne pour les marques françaises des micro-influenceurs "
              "vérifiés (5 000 à 100 000 abonnés), avec une audience réelle et engagée. Pour {marque}, je peux vous "
              "proposer trois profils {domaine} dès cette semaine.\n\nAuriez-vous 15 minutes jeudi ou vendredi ?"),
    dict(subject="", delay_days=4,
         body="Bonjour {prenom},\n\nJe me permets de revenir vers vous : voulez-vous que je vous envoie les trois profils, "
              "sans engagement ?"),
    dict(subject="", delay_days=7,
         body="Bonjour {prenom},\n\nDernier message de ma part. Si le sujet n'est pas d'actualité, dites-le-moi simplement "
              "et je n'insisterai pas."),
]
CREATOR_STEPS = [
    dict(subject="Des collaborations rémunérées avec des marques {domaine}", delay_days=0,
         body="Bonjour {prenom},\n\n{accroche}.\n\nFitted propose aux créateurs vérifiés des collaborations rémunérées avec "
              "des marques françaises de ton univers. L'inscription est gratuite et tu choisis tes collaborations.\n\n"
              "Je t'envoie le lien ?"),
    dict(subject="", delay_days=5,
         body="Bonjour {prenom}, tu as pu regarder ? Je reste disponible si tu as une question."),
]

HOOKS_B = ["J'ai vu que {nom} lance régulièrement de nouvelles pièces sur sa boutique en ligne",
           "Votre univers {dom} à {ville} colle parfaitement avec les créatrices de notre réseau",
           "J'ai remarqué vos publicités Instagram récentes autour de votre nouvelle collection"]
HOOKS_C = ["Tes formats courts sur le {dom} sont très bien construits",
           "J'ai vu ta collaboration récente et la qualité de tes photos m'a marqué",
           "Ta communauté {dom} réagit vraiment à tes conseils"]


NICHE = [(("glow", "makeup", "skincare", "beauty"), "beaute"), (("bijoux",), "bijoux"), (("runs", "sport", "fit"), "sport"),
         (("deco", "maison"), "maison"), (("foodie", "petitsplats", "cuisine"), "food"), (("yoga",), "bienetre"),
         (("slowlife", "lifestyle", "green"), "lifestyle")]


def _niche(handle: str) -> str:
    return next((dom for words, dom in NICHE if any(w in handle for w in words)), "mode")


def seed(cur):
    rng = random.Random(7)
    now = datetime.now(timezone.utc)
    ago = lambda d, h=0: now - timedelta(days=d, hours=h)

    def ins(table, row):
        vals = [json.dumps(v) if isinstance(v, dict) or (isinstance(v, list) and v and isinstance(v[0], dict)) else v
                for v in row.values()]
        cur.execute(f"INSERT INTO {table} ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))}) RETURNING id", vals)
        return cur.fetchone()["id"]

    searches = []
    for i, (t, d, st) in enumerate([("brand", "mode", "done"), ("creator", "beaute", "done"), ("brand", "bijoux", "done"),
                                    ("creator", "mode", "done"), ("brand", "food", "failed"), ("creator", "sport", "done"),
                                    ("creator", "lifestyle", "done")]):
        tiktok = i == 6
        searches.append(ins("searches", dict(
            target=t, domaine=d, keywords=["fabriqué en France"] if i == 0 else [], ville="Paris" if i % 2 == 0 else None,
            sources=["instagram", "google_maps", "registre"] if t == "brand" else ["tiktok"] if tiktok else ["instagram"],
            followers_min=5000 if t == "creator" else None, followers_max=100000 if t == "creator" else None,
            max_results=30, recurrente=(i == 1), status=st,
            checked_count=[120, 210, 64, 135, 0, 88, 34][i], found_count=[28, 30, 17, 22, 0, 14, 12][i],
            new_count=[22, 26, 15, 18, 0, 11, 9][i],
            details={"instagram": {"found": 12, "new": 9}, "google_maps": {"found": 10, "new": 8},
                     "registre": {"found": 6, "new": 5}} if t == "brand" and st == "done" else
                    {"tiktok": {"checked": 34, "found": 12, "new": 9, "fusionnes": 3, "candidats": 61, "resultats_apify": 347,
                                "cout_usd": 1.37, "hashtags": ["slowliving", "routinedumatin", "viedemaman"]}} if tiktok else {},
            options={"pays": "FR", "actif_jours": 60} if tiktok else {},
            error="Quota Outscraper atteint pour aujourd'hui (simulation)." if st == "failed" else None,
            created_at=ago(max(0, 13 - i * 2)), started_at=ago(max(0, 13 - i * 2)),
            finished_at=ago(max(0, 13 - i * 2)) + timedelta(minutes=4))))

    # Recherches sur les autres outils : LinkedIn (décideurs), Meta Ad Library, Instagram marques, TikTok
    for t, d, srcs, opts, det, found, new, days in [
        ("brand", "mode", ["linkedin"], {"effectif": ["11-50", "51-200"], "decideurs": True},
         {"linkedin": {"checked": 46, "found": 18, "new": 15, "excluded": 1, "decideurs": 21}}, 18, 15, 3),
        ("brand", "beaute", ["meta_ads"], {}, {"meta_ads": {"found": 16, "new": 12}}, 16, 12, 5),
        ("brand", "maison", ["instagram", "linkedin"], {"effectif": ["1-10", "11-50"], "decideurs": True},
         {"instagram": {"found": 11, "new": 8}, "linkedin": {"checked": 30, "found": 9, "new": 7, "excluded": 0,
                                                             "decideurs": 8}}, 20, 15, 8),
        ("creator", "beaute", ["tiktok", "instagram"], {"pays": "FR", "actif_jours": 30},
         {"instagram": {"found": 10, "new": 8}, "tiktok": {"checked": 41, "found": 14, "new": 11, "fusionnes": 2,
                                                         "candidats": 70, "resultats_apify": 290, "cout_usd": 1.12,
                                                         "hashtags": ["skincareroutine", "makeupfrance"]}}, 24, 19, 1),
    ]:
        searches.append(ins("searches", dict(
            target=t, domaine=d, keywords=[], ville="Paris" if t == "brand" else None, sources=srcs,
            followers_min=5000 if t == "creator" else None, followers_max=100000 if t == "creator" else None,
            max_results=30, recurrente=srcs == ["linkedin"], status="done", checked_count=found * 3, found_count=found,
            new_count=new, details=det, options=opts, created_at=ago(days), started_at=ago(days),
            finished_at=ago(days) + timedelta(minutes=6))))

    bst = ["discovered"] * 7 + ["qualified"] * 9 + ["contacted"] * 8 + ["replied"] * 3 + ["meeting"] * 2 + ["signed"] * 2 + ["lost"]
    brands = []
    for i, (nom, dom) in enumerate(BRANDS):
        slug = _slug(nom)
        st, src = bst[i % len(bst)], SRC[i % 5]
        site = src != "registre"
        brands.append(dict(id=ins("brands", dict(
            nom=nom, domaine=f"{slug}.example" if site else None, instagram_handle=f"{slug}.demo" if i % 4 != 3 else None,
            email_contact=f"contact@{slug}.example" if site and i % 6 != 5 else None,
            email_decideur=f"direction@{slug}.example" if i % 5 == 0 and site else None,
            prenom_decideur=["Camille", "Inès", "Hugo", "Léa", None][i % 5], nom_decideur=["Roux", "Morel", "Garnier", "Faure", None][i % 5],
            secteur=dom, code_naf="47.71Z" if src == "registre" else None, ville=VILLES[i % 7],
            siren="0000000%02d" % (i + 1) if src == "registre" else None,
            date_creation=date(2015 + i % 9, 1 + i % 12, 10) if src == "registre" else None,
            est_ecommerce=site and i % 3 != 0, a_pub_meta=src == "meta_ads" or i % 7 == 0, source=src, status=st,
            notes="Rencontrée au salon (fictif)." if i == 3 else None,
            instagram_followers=[4200, 18500, 61000, None][i % 4],
            telephone="01 00 00 00 %02d" % i if src == "google_maps" else None,
            categorie=CATEGORIE[dom] if src in ("google_maps", "instagram") else None,
            description="Marque française indépendante, fabrication en petites séries (données fictives)." if i % 2 == 0 else None,
            adresse=f"{10 + i} rue Imaginaire, {VILLES[i % 7]}" if src == "google_maps" else None,
            note_google=4.6 if src == "google_maps" else None, avis_google=120 + i * 3 if src == "google_maps" else None,
            plateforme=["Shopify", "WooCommerce", "PrestaShop", "Wix"][i % 4] if site else None,
            nb_pubs_meta=3 + i if src == "meta_ads" else None, meta_page_id=str(5000 + i) if src == "meta_ads" else None,
            effectif=["1 à 2 salariés", "6 à 9 salariés", "10 à 19 salariés"][i % 3] if src == "registre" else None,
            chiffre_affaires=[420000, 1250000, 3800000][i % 3] if src == "registre" else None,
            annee_ca=2025 if src == "registre" else None,
            score_ia=[82, 64, 47, None][i % 4],
            analyse_ia=["Marque e-commerce active en publicité, cible naturelle des micro-influenceurs.",
                        "Boutique en ligne soignée mais peu visible sur Instagram : besoin de notoriété.",
                        "Commerce local sans boutique en ligne : potentiel plus faible.", None][i % 4],
            accroche_ia=HOOKS_B[i % 3].format(nom=nom, dom=LABEL[dom], ville=VILLES[i % 7]) if i % 4 != 3 else None,
            analysed_at=ago(1) if i % 4 != 3 else None,
            search_id=searches[8] if src == "meta_ads" else searches[0] if i % 3 == 0 else (searches[2] if i % 3 == 1 else None),
            montant_estime=[2400, 4500, 8000, 12000][i % 4] if st in ("replied", "meeting", "signed") else None,
            commission_pct=20 if st in ("replied", "meeting", "signed") else None,
            signature_prevue=date.today() + timedelta(days=10 + i) if st in ("replied", "meeting") else None,
            motif_perte="Budget influence déjà engagé cette année" if st == "lost" else None,
            enriched_at=ago(2) if site else None, created_at=ago(i % 16, i))), nom=nom, st=st))

    cst = ["discovered"] * 6 + ["qualified"] * 8 + ["contacted"] * 6 + ["replied"] * 3 + ["registered"] * 2 + ["lost"]
    creators = []
    for i, h in enumerate(CREATORS):
        st, fol, dom = cst[i % len(cst)], [6200, 12400, 28000, 47500, 83000, 9800][i % 6], _niche(h)
        handle = f"{h}.demo"
        creators.append(dict(id=ins("creators", dict(
            instagram_handle=handle, instagram_pk=str(10_000_000 + i),
            nom=h.split(".")[0].capitalize() + " " + ["Martin", "Petit", "Durand", "Leroy"][i % 4],
            email=f"{h.replace('.', '')}@mail.example" if i % 3 != 2 else None,
            bio=f"Créatrice de contenu {LABEL[dom]} · profil fictif de démonstration · collabs en DM",
            website=f"https://liens.example/{h}" if i % 2 == 0 else None, followers=fol, following=800 + i * 11,
            media_count=240 + i * 9, engagement_rate=round(1.4 + (i % 7) * 0.7, 2), avg_likes=int(fol * 0.03),
            avg_comments=int(fol * 0.002), avg_views=int(fol * 0.6), niche=dom, ville=VILLES[i % 7],
            pays="FR" if i % 5 else None, est_business=i % 2 == 0, partenariats_count=i % 4,
            marques_partenaires=[_slug(BRANDS[(i + 3) % len(BRANDS)][0])][: i % 2] or None, status=st,
            source_tag=f"#{dom}", categorie="Créateur digital" if i % 2 == 0 else None, est_verifie=i == 4,
            tiktok_handle=handle if i % 3 == 0 else None,
            liens=[f"https://liens.example/{h}"] if i % 2 == 0 else None,
            hashtags=[f"#{dom}", "#faitmain", "#madeinfrance"], dernier_post_at=ago(100 if i == 5 else i % 6),
            posts_par_semaine=round(1.5 + (i % 5) * 0.8, 1), part_reels=40 + (i % 5) * 10,
            score_ia=[76, 58, 88, None][i % 4],
            analyse_ia=["Contenu soigné et audience française engagée : profil idéal pour des collaborations.",
                        "Bonne régularité, engagement moyen : à proposer sur des campagnes locales.",
                        "Créatrice déjà rodée aux partenariats, très bon taux d'engagement.", None][i % 4],
            accroche_ia=HOOKS_C[i % 3].format(dom=LABEL[dom]) if i % 4 != 3 else None,
            analysed_at=ago(1) if i % 4 != 3 else None,
            search_id=searches[1] if i % 2 == 0 else searches[3], last_scraped_at=ago(1), created_at=ago(i % 14, i))),
            nom=h, st=st))

    _seed_tiktok(cur, creators, searches[6], ago)
    cur.execute("UPDATE brands b SET score = brand_score(b), scored_at = NOW()")
    cur.execute("UPDATE creators c SET score = creator_score(c), scored_at = NOW()")

    seq_b = ins("sequences", dict(nom="Marques mode · premier contact", target_type="brand", canal="email", active=True,
                                  auto_enroll=True, auto_domaine="mode", auto_score_min=50, steps=BRAND_STEPS))
    seq_c = ins("sequences", dict(nom="Créateurs beauté · invitation", target_type="creator", canal="email", active=True,
                                  auto_enroll=False, auto_domaine=None, auto_score_min=50, steps=CREATOR_STEPS))
    seq_dm = ins("sequences", dict(nom="Créateurs · DM Instagram", target_type="creator", canal="instagram_dm", active=True,
                          auto_enroll=False, auto_domaine=None, auto_score_min=60,
                          steps=[dict(subject="", delay_days=0, body="Bonjour {prenom} ! {accroche}. On aimerait te proposer des collabs via Fitted."),
                                 dict(subject="", delay_days=4, body="Je me permets de te relancer {prenom} : l'inscription est gratuite, je t'envoie le lien ?")]))

    replies = [("positive", "Bonjour, merci pour votre message. Le sujet nous intéresse, pouvez-vous m'appeler jeudi matin ?"),
               ("negative", "Bonjour, nous ne sommes pas intéressés pour le moment. Merci de ne plus nous relancer."),
               ("neutral", "Bonjour, pouvez-vous m'en dire plus sur vos tarifs ?"),
               ("auto", "Je suis absente jusqu'au 12. Je répondrai à mon retour.")]

    dm_replies = {"positive": "Coucou ! Oui ça m'intéresse, tu peux m'envoyer le lien ?",
                  "negative": "Merci mais je ne fais pas de collab en ce moment.",
                  "neutral": "Hello, c'est rémunéré comment ?", "auto": "Merci pour ton message, je reviens vers toi vite !"}

    def msg(key, pid, seq, step, days, direction="outbound", status="sent", sentiment=None, subject=None, body=None, error=None,
            typ="email"):
        email = typ == "email"
        if not email and body is None:
            body = dm_replies.get(sentiment) if direction == "inbound" else (
                "Bonjour ! Ton contenu est top. On aimerait te proposer des collabs rémunérées via Fitted." if step == 1
                else "Je me permets de te relancer : l'inscription est gratuite, je t'envoie le lien ?")
        ins("messages", {key: pid, "type": typ, "direction": direction, "sequence_id": seq, "step": step,
                         "subject": (subject or "Des créateurs vérifiés pour vous") if email else None,
                         "body": body or "Bonjour,\n\nFitted met en relation les marques avec des micro-influenceurs vérifiés…",
                         "status": status, "sentiment": sentiment, "error": error, "sent_at": ago(days, 2),
                         "created_at": ago(days, 2), "to_email": "contact@exemple.example" if email else None,
                         "from_email": "equipe@fitted.example" if email else None,
                         "account_id": "demo-instagram" if typ == "instagram_dm" else None})

    k = 0
    for kind, plist, seq in (("brand", brands, seq_b), ("creator", creators, seq_c)):
        key = "brand_id" if kind == "brand" else "creator_id"
        for i, p in enumerate(plist):
            # un créateur sur trois est contacté par DM Instagram plutôt que par email
            dm = kind == "creator" and i % 3 == 1
            sq, typ = (seq_dm, "instagram_dm") if dm else (seq, "email")
            if p["st"] in ("discovered", "qualified"):
                if p["st"] == "qualified" and i % 3 == 0:
                    ins("prospect_sequences", {"sequence_id": sq, key: p["id"], "current_step": 0, "status": "active",
                                               "next_send_at": now + timedelta(hours=3)})
                continue
            d = 1 + i % 12
            msg(key, p["id"], sq, 1, d, typ=typ)
            ps_status = "active" if p["st"] == "contacted" else "replied"
            ins("prospect_sequences", {"sequence_id": sq, key: p["id"], "current_step": 1, "status": ps_status,
                                       "next_send_at": now + timedelta(days=2) if ps_status == "active" else None})
            if p["st"] == "contacted" and i % 2:
                msg(key, p["id"], sq, 2, max(0, d - 4), subject="Re: Des créateurs vérifiés pour vous", typ=typ)
            if p["st"] != "contacted":
                sent, body = replies[k % 4] if p["st"] == "replied" else (("negative", replies[1][1]) if p["st"] == "lost" else replies[0])
                k += 1
                msg(key, p["id"], sq, None, max(0, d - 1), direction="inbound", status="received", sentiment=sent,
                    subject="Re: Des créateurs vérifiés pour vous", body=None if dm else body, typ=typ)
                ins("activities", {key: p["id"], "type": "status", "body": "Statut : contacté → " + p["st"],
                                   "created_at": ago(max(0, d - 1))})
                if sent in ("positive", "neutral") and p["st"] == "replied":
                    ins("tasks", {key: p["id"], "title": "Répondre à " + p["nom"], "due_date": date.today() - timedelta(days=k % 3 - 1)})
    msg("brand_id", brands[9]["id"], seq_b, 1, 3, status="bounced", error="Adresse inconnue")
    msg("brand_id", brands[11]["id"], seq_b, 1, 2, status="failed", error="Boîte mail déconnectée (simulation)")
    ins("activities", {"brand_id": brands[3]["id"], "type": "note",
                       "body": "Appel avec la fondatrice : budget 2 000 € par mois, veut tester 3 créatrices à Paris."})
    ins("tasks", {"brand_id": brands[3]["id"], "title": "Envoyer la sélection de créatrices", "due_date": date.today()})
    ins("tasks", {"creator_id": creators[2]["id"], "title": "Relancer par DM", "due_date": date.today() + timedelta(days=3)})
    ins("tasks", {"brand_id": brands[5]["id"], "title": "Préparer le devis", "due_date": date.today() - timedelta(days=4), "done_at": ago(3)})
    for b, c, st, sc in [(3, 0, "proposed", 86), (3, 13, "accepted", 78), (0, 20, "live", 91), (4, 2, "declined", 64), (8, 1, "done", 88)]:
        ins("matches", dict(brand_id=brands[b]["id"], creator_id=creators[c]["id"], status=st, score=sc,
                            note="Bon style éditorial." if st == "accepted" else None))
    for j, (job, st) in enumerate([("score_all", "done"), ("enrich_websites", "done"), ("analyse_ia", "done")]):
        ins("job_requests", dict(job=job, status=st, requested_at=ago(0, j + 1), started_at=ago(0, j + 1), finished_at=ago(0, j + 1)))
    _seed_contracts(cur, brands, creators, ago)
    _seed_fiches(cur, brands, creators, ago)
    _seed_forms(cur, brands, creators, ago)
    _seed_conversations(cur, seq_b, seq_c, ago)
    _seed_unipile(cur, ago)
    cur.execute("UPDATE brands SET search_id = %s WHERE source = 'linkedin' AND search_id IS NULL "
                "AND created_at > NOW() - interval '15 days'", [searches[7]])      # trouvées par la recherche LinkedIn
    _seed_logs(cur, brands, creators, seq_b, ago)
    import demo_mailbox; demo_mailbox.seed(cur, now)      # boîte mail : deux boîtes, une trentaine d'emails
    import demo_history                      # un an d'historique pour les vues par mois et par année
    demo_history.seed_history(cur, now)
    rng.random()


# ── TikTok : créateurs fictifs trouvés par la source TikTok (Apify simulé, aucun appel réseau) ─────────────
TIKTOK_ONLY = ["mila.routine", "rose.cuisinefacile", "lina.thrift", "theo.gymtok", "anna.diy", "zoe.makeuptok",
               "lucas.streetfood", "camille.plantes", "jade.slowmorning", "ines.bijouxtok", "emma.travelfr", "clara.cozy"]
TT_NICHE = {"routine": "lifestyle", "cuisine": "food", "thrift": "mode", "gym": "sport", "diy": "maison",
            "makeup": "beaute", "streetfood": "food", "plantes": "maison", "slow": "lifestyle", "bijoux": "bijoux",
            "travel": "lifestyle", "cozy": "maison"}


def _seed_tiktok(cur, creators, search_id, ago):
    """Une douzaine de créateurs TikTok seuls, des chiffres TikTok sur les fiches Instagram qui citent leur TikTok
    (comptes liés), et un message TikTok envoyé à la main."""
    for i, c in enumerate(creators):
        if i % 3:
            continue                                  # fiches seedées avec un tiktok_handle (i % 3 == 0)
        fol = [8400, 21500, 64000, 15800, 37200, 5600, 92000, 12900, 46800][(i // 3) % 9]
        cur.execute(
            "UPDATE creators SET tiktok_url = 'https://www.tiktok.com/@' || tiktok_handle, tiktok_followers = %s, "
            "tiktok_videos = %s, tiktok_engagement = %s, tiktok_avg_views = %s, tiktok_posts_semaine = %s, "
            "tiktok_last_post_at = %s, tiktok_checked_at = %s WHERE id = %s",
            [fol, 80 + i * 7, round(4.2 + (i % 5) * 1.9, 2), int(fol * (0.4 + (i % 4) * 0.35)), round(1.5 + (i % 4), 1),
             ago(i % 9), ago(1), c["id"]])
    sts = ["discovered", "qualified", "qualified", "contacted", "discovered", "qualified", "replied", "discovered",
           "qualified", "qualified", "discovered", "contacted"]
    ids = []
    for i, h in enumerate(TIKTOK_ONLY):
        handle = f"{h}.demo"
        dom = next((d for w, d in TT_NICHE.items() if w in h), "lifestyle")
        fol = [7200, 18400, 33100, 52800, 9600, 71500, 14200, 26900, 6100, 41300, 88000, 11700][i]
        ids.append(_insert(cur, "creators", dict(
            tiktok_handle=handle, tiktok_url=f"https://www.tiktok.com/@{handle}", source="tiktok",
            nom=h.split(".")[0].capitalize() + " " + ["Bernard", "Moreau", "Laurent", "Simon"][i % 4],
            email=f"{h.replace('.', '')}@mail.example" if i % 3 == 0 else None,
            bio=f"Vidéos {LABEL.get(dom, dom)} chaque semaine · profil fictif de démonstration",
            website=f"https://liens.example/{h}" if i % 2 == 0 else None,
            liens=[f"https://liens.example/{h}"] if i % 2 == 0 else None,
            tiktok_followers=fol, tiktok_videos=90 + i * 23, tiktok_engagement=round(3.1 + (i % 6) * 2.2, 2),
            tiktok_avg_views=int(fol * (0.35 + (i % 5) * 0.4)), tiktok_posts_semaine=round(1 + (i % 5) * 1.2, 1),
            tiktok_last_post_at=ago([1, 3, 6, 12, 2, 20, 4, 9, 33, 5, 2, 15][i]), tiktok_checked_at=ago(1),
            niche=dom, ville=VILLES[(i + 2) % len(VILLES)], pays="FR", status=sts[i],
            hashtags=[f"#{dom}", "#pourtoi", "#tiktokfrance"], source_tag=f"#{dom}", source_keyword=dom,
            search_id=search_id, last_scraped_at=ago(1), created_at=ago(i % 6, i))))
    # Message TikTok envoyé à la main depuis l'appli, puis noté dans le CRM (bouton « Message TikTok envoyé »)
    for j, d in ((3, 4), (6, 7)):                 # deux autres créateurs TikTok contactés (l'un a répondu dans l'appli)
        cur.execute("INSERT INTO messages (type, direction, status, creator_id, body, sent_at, created_at) "
                    "VALUES ('tiktok_dm', 'outbound', 'sent', %s, %s, %s, %s)",
                    [ids[j], "Salut ! J'adore tes vidéos. On lance des collaborations rémunérées avec des marques françaises "
                             "via Fitted, ça te dit que je t'en dise plus ?", ago(d, 2), ago(d, 2)])
    cur.execute("INSERT INTO messages (type, direction, status, creator_id, body, sent_at, created_at) "
                "VALUES ('tiktok_dm', 'outbound', 'sent', %s, %s, %s, %s)",
                [ids[11], "Salut Clara ! J'adore tes vidéos cosy. On lance des collaborations rémunérées avec des marques "
                          "maison françaises via Fitted, ça te dit que je t'en dise plus ?", ago(1, 3), ago(1, 3)])
    cur.execute("INSERT INTO activities (creator_id, type, body, created_at) VALUES (%s, 'tiktok', 'Message TikTok copié', %s)",
                [ids[11], ago(1, 3)])
    # Dépense Apify du jour (simulée) pour le plafond affiché dans Réglages
    cur.execute("INSERT INTO apify_usage (day, actor, runs, results, cost_usd) VALUES "
                "((NOW() AT TIME ZONE 'Europe/Paris')::date, 'clockworks~tiktok-scraper', 1, 75, 0.38), "
                "((NOW() AT TIME ZONE 'Europe/Paris')::date, 'clockworks~tiktok-profile-scraper', 1, 221, 0.66)")
    return ids


# ── Identité des fiches : infos légales, réseaux, contacts, WhatsApp (tout est fictif) ──────────────────
# SIREN « 0000000xx » et numéros « +33 6 00 00 00 xx » : réservés à la démo, n'appartiennent à personne.
ROLES = ["Fondatrice", "Directrice marketing", "Fondateur", "Responsable communication"]


def _seed_fiches(cur, brands, creators, ago):
    from urllib.parse import quote
    mobile = lambda n: "+336000000%02d" % n
    cur.execute("SELECT id, nom, domaine, instagram_handle, source, ville, prenom_decideur, nom_decideur, email_decideur "
                "FROM brands")
    rows = {r["id"]: r for r in cur.fetchall()}
    for i, ref in enumerate(brands):
        b, sets = rows[ref["id"]], {}
        slug = _slug(b["nom"])
        if b["source"] == "registre" or i % 3 == 0:          # registre, ou mentions légales du site
            sets.update(siren="0000000%02d" % (i + 1), siret="0000000%02d00012" % (i + 1),
                        raison_sociale=f"{b['nom'].upper()} SAS (fictive)",
                        adresse_siege=f"{10 + i} rue Imaginaire, 750{10 + i % 10} {b['ville'] or 'Paris'}",
                        dirigeant=f"{b['prenom_decideur'] or 'Alex'} {b['nom_decideur'] or 'Martin'}, Président",
                        legal_checked_at=ago(2))
        if b["instagram_handle"] and i % 3 != 2:
            sets.update(instagram_engagement=round(1.6 + (i % 6) * 0.55, 3), instagram_dernier_post_at=ago(1 + i % 9),
                        instagram_checked_at=ago(1))
        if b["domaine"]:
            if i % 2 == 0:
                sets["contact_url"] = f"https://{b['domaine']}/pages/contact"
            if i % 4 == 0:
                sets.update(linkedin_url=f"https://www.linkedin.com/company/{slug}-demo",
                            pinterest_url=f"https://www.pinterest.fr/{slug}demo/")
            if i % 6 == 0:
                sets["youtube_url"] = f"https://www.youtube.com/@{slug}demo"
        if i in (0, 7, 12, 16):
            sets.update(whatsapp=mobile(i), whatsapp_source="site (page contact)" if i % 2 == 0 else "site")
        if sets:
            cur.execute(f"UPDATE brands SET {', '.join(f'{k} = %s' for k in sets)} WHERE id = %s",
                        list(sets.values()) + [ref["id"]])
        if b["prenom_decideur"] or b["email_decideur"]:     # le décideur de la fiche est son contact principal
            cur.execute("INSERT INTO contacts (brand_id, nom, role, email, linkedin, source, principal) "
                        "VALUES (%s, %s, %s, %s, %s, 'fiche', TRUE)",
                        [ref["id"], " ".join(x for x in (b["prenom_decideur"], b["nom_decideur"]) if x) or None,
                         ROLES[i % 4], b["email_decideur"],
                         f"https://www.linkedin.com/in/{_slug(b['prenom_decideur'] or 'contact')}-demo-{i}" if i % 3 == 1 else None])
    extra = [(0, "Léa Faure", "Attachée de presse", "presse@{d}", None, None),
             (1, "Sacha Blanc", "Responsable boutique", None, "06 00 00 00 21", None),
             (3, "Hugo Garnier", "Responsable marketing", "marketing@{d}", None, mobile(13)),
             (9, "Nina Leroy", "Chargée de partenariats", "partenariats@{d}", "06 00 00 00 29", None)]
    for i, nom, role, email, tel, wa in extra:
        d = rows[brands[i]["id"]]["domaine"] or f"{_slug(brands[i]['nom'])}.example"
        cur.execute("INSERT INTO contacts (brand_id, nom, role, email, telephone, whatsapp, source, principal) "
                    "VALUES (%s, %s, %s, %s, %s, %s, 'manuel', NOT EXISTS (SELECT 1 FROM contacts WHERE brand_id = %s))",
                    [brands[i]["id"], nom, role, email.format(d=d) if email else None, tel, wa, brands[i]["id"]])
    cur.execute("UPDATE brands b SET prenom_decideur = split_part(c.nom, ' ', 1), nom_decideur = NULLIF(substr(c.nom, "
                "length(split_part(c.nom, ' ', 1)) + 2), ''), email_decideur = c.email "
                "FROM contacts c WHERE c.brand_id = b.id AND c.principal AND c.source = 'manuel'")

    for i, src in ((0, "lien en bio Instagram"), (4, "bio Instagram"), (9, "bouton WhatsApp du profil Instagram"), (13, "lien en bio")):
        cur.execute("UPDATE creators SET whatsapp = %s, whatsapp_source = %s WHERE id = %s", [mobile(40 + i), src, creators[i]["id"]])
    cur.execute("UPDATE creators SET telephone = '06 00 00 00 66' WHERE id = %s", [creators[6]["id"]])
    cur.execute("INSERT INTO contacts (creator_id, nom, role, email, telephone, source, principal) VALUES "
                "(%s, 'Agence Lumière (fictive)', 'Agent', 'talents@agence-lumiere.example', '06 00 00 00 77', 'manuel', TRUE)",
                [creators[2]["id"]])

    # une marque qui a demandé à ne plus être contactée : le bouton WhatsApp reste bloqué
    cur.execute("SELECT domaine FROM brands WHERE id = %s", [brands[7]["id"]])
    dom = cur.fetchone()["domaine"]
    if dom:
        cur.execute("INSERT INTO suppressions (kind, value, reason) VALUES ('domain', %s, 'stop') ON CONFLICT DO NOTHING", [dom])

    b = brands[0]
    text = (f"Bonjour Camille, j'ai vu que {b['nom']} lance régulièrement de nouvelles pièces sur sa boutique en ligne. "
            "Chez Fitted, nous sélectionnons des créateurs et créatrices mode vérifiés. Puis-je vous envoyer trois profils ?")
    cur.execute("INSERT INTO tasks (brand_id, title, due_date, link) VALUES (%s, %s, %s, %s)",
                [b["id"], f"WhatsApp : écrire à {b['nom']}", date.today(),
                 f"https://wa.me/{mobile(0)[1:]}?text={quote(text, safe=chr(39) + '!()*-._~')}"])
    p = brands[16]
    cur.execute("INSERT INTO activities (brand_id, type, body, created_at) VALUES (%s, 'whatsapp', %s, %s)",
                [p["id"], f"WhatsApp ouvert au {mobile(16)}", ago(1, 3)])
    cur.execute("INSERT INTO messages (brand_id, type, direction, status, body, sent_at, created_at) "
                "VALUES (%s, 'whatsapp', 'outbound', 'sent', %s, %s, %s)",
                [p["id"], f"Bonjour, j'ai vu que {p['nom']} prépare une nouvelle collection. Puis-je vous envoyer trois profils ?",
                 ago(1, 3), ago(1, 3)])
    # … et sa réponse sur WhatsApp, à traiter dans Messages
    cur.execute("INSERT INTO messages (brand_id, type, direction, status, body, sentiment, sent_at, created_at) "
                "VALUES (%s, 'whatsapp', 'inbound', 'received', %s, 'positive', %s, %s)",
                [p["id"], "Bonjour ! Oui volontiers, envoyez-moi les profils ici, je regarde ce soir.", ago(0, 5), ago(0, 5)])


# ── Contrats fictifs ──────────────────────────────────────────────────────────
# Liens connus pour tester la page publique : /signer/<token>?demo=1
DEMO_TOKENS = {"a_signer": "demo-a-signer", "signe": "demo-signe", "document": "demo-document"}
DEMO_IDENTITY = {"raison_sociale": "Fitted (société fictive)", "forme": "SAS au capital de 1 000 €", "siren": "000 000 000",
                 "adresse": "1 rue de l'Exemple, 75000 Paris", "representant": "Alex Martin", "qualite": "Président",
                 "email": "contrats@fitted.example"}


def _demo_signature(phase: float) -> str:
    """Petite signature dessinée (PNG transparent) générée sans dépendance."""
    import base64, math, struct, zlib
    w, h = 300, 90
    px = bytearray(w * h * 4)
    for x in range(20, 280):
        t = (x - 20) / 260
        y = int(45 + 22 * math.sin(t * 9 + phase) * (1 - t * 0.6) - 10 * math.cos(t * 23 + phase))
        for dy in range(-1, 2):
            if 0 <= y + dy < h:
                i = ((y + dy) * w + x) * 4
                px[i:i + 4] = bytes((20, 24, 60, 255))
    raw = b"".join(b"\x00" + bytes(px[r * w * 4:(r + 1) * w * 4]) for r in range(h))
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _seed_contracts(cur, brands, creators, ago):
    import hashlib
    import contract_lib as cl
    import contract_templates as tpl
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    cur.execute("INSERT INTO settings (key, value) VALUES ('contracts_identity', %s) ON CONFLICT (key) DO NOTHING",
                [json.dumps({"public": DEMO_IDENTITY, "secret": None})])
    tid = {}
    for t in tpl.DEFAULTS:
        cur.execute("INSERT INTO contract_templates (slug, kind, titre, description, body, signers) VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (slug) DO UPDATE SET slug = EXCLUDED.slug RETURNING id",
                    [t["slug"], t["kind"], t["titre"], t["description"], t["body"], t["signers"]])
        tid[t["slug"]] = (cur.fetchone()["id"], t)
    ident = {f"fitted.{k}": v for k, v in DEMO_IDENTITY.items()}
    ua = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (démo)"

    def brand_row(b):
        cur.execute("SELECT * FROM brands WHERE id = %s", [b["id"]])
        return cur.fetchone()

    def values_for(slug, b, extra):
        body = tid[slug][1]["body"]
        vals = cl.proposed_values(cl.variables_in(body), b, None, {k[7:]: v for k, v in ident.items()})
        vals.update({k: v for k, v in extra.items()})
        return body, vals

    def contract(slug, b, status, sent_days, extra, signers, titre_suffix, creator=None, match_id=None):
        body, vals = values_for(slug, b, extra)
        tmpl_id, t = tid[slug]
        final = cl.fill(body, vals) if status != "draft" else body
        cur.execute(
            "INSERT INTO contracts (template_id, kind, brand_id, creator_id, match_id, titre, body, variables, parties, sha256, status, "
            "created_at, sent_at, signed_at, expires_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            [tmpl_id, t["kind"], b["id"] if b else None, creator["id"] if creator else None, match_id,
             f"{t['titre']} · {titre_suffix}", final, json.dumps(vals),
             json.dumps([{"role": s["role"], "nom": s["nom"], "email": s["email"]} for s in signers]),
             cl.sha256(final) if status != "draft" else None, status, ago(sent_days + 1),
             ago(sent_days) if status != "draft" else None,
             ago(sent_days - 2) if status == "signed" else None,
             ago(sent_days) + timedelta(days=30) if status != "draft" else None])
        cid = cur.fetchone()["id"]
        cl.event(cur, cid, "created", f"Depuis le modèle « {t['titre']} »")
        cur.execute("UPDATE contract_events SET created_at = %s WHERE contract_id = %s", [ago(sent_days + 1), cid])
        if status == "draft":
            return cid
        evs = [(ago(sent_days), "sent", f"Texte figé · empreinte SHA-256 {cl.sha256(final)}", None, None)]
        for i, s in enumerate(signers):
            cur.execute("INSERT INTO contract_signers (contract_id, role, ordre, nom, email, token_hash, doc_token_hash, status, "
                        "signed_at, ip, user_agent, signature_png, nom_saisi, consent_text, method, viewed_at, otp_verified_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        [cid, s["role"], i, s["nom"], s["email"], h(s["token"]) if s.get("token") else h(f"demo-{cid}-{i}"),
                         h(s["doc"]) if s.get("doc") else None, "signed" if s.get("signed") is not None else "pending",
                         ago(s["signed"]) if s.get("signed") is not None else None,
                         "203.0.113.%d" % (10 + i) if s.get("signed") is not None else None,
                         ua if s.get("signed") is not None else None,
                         _demo_signature(i * 1.7) if s.get("signed") is not None else None,
                         s["nom"] if s.get("signed") is not None else None,
                         cl.CONSENT if s.get("signed") is not None else None,
                         ("crm" if s["role"] == "fitted" else "email_otp") if s.get("signed") is not None else None,
                         ago(s["signed"], 1) if s.get("signed") is not None else None,
                         ago(s["signed"]) if s.get("signed") is not None and s["role"] != "fitted" else None])
            sid = cur.fetchone()["id"]
            if s["role"] != "fitted":
                cur.execute("INSERT INTO contract_mails (contract_id, signer_id, kind, to_email, to_name, subject, body, status, sent_at, created_at) "
                            "VALUES (%s, %s, 'invite', %s, %s, %s, %s, 'sent', %s, %s)",
                            [cid, sid, s["email"], s["nom"], f"document à signer : {t['titre']}",
                             "Bonjour,\n\nFitted t'invite à signer ce document : [lien masqué]", ago(sent_days), ago(sent_days)])
            if s.get("signed") is not None:
                ip = "203.0.113.%d" % (10 + i)
                if s["role"] != "fitted":
                    evs += [(ago(s["signed"], 1), "viewed", cl.ROLE_FR[s["role"]], sid, ip),
                            (ago(s["signed"], 0) - timedelta(minutes=3), "otp_sent", f"{cl.ROLE_FR[s['role']]} · à {cl.mask_email(s['email'])}", sid, ip),
                            (ago(s["signed"], 0) - timedelta(minutes=2), "otp_verified", f"{cl.ROLE_FR[s['role']]} · adresse vérifiée", sid, ip)]
                how = "depuis le CRM Fitted (administrateur connecté)" if s["role"] == "fitted" else "après vérification du code envoyé par email"
                evs.append((ago(s["signed"]), "signed", f"{cl.ROLE_FR[s['role']]} · {s['nom']} · {how}", sid, ip))
        if status == "signed":
            evs.append((ago(sent_days - 2), "completed", f"Empreinte SHA-256 : {cl.sha256(final)}", None, None))
        for at, type_, detail, sid, ip in evs:
            cur.execute("INSERT INTO contract_events (contract_id, signer_id, type, detail, ip, user_agent, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s)", [cid, sid, type_, detail, ip, ua if ip else None, at])
        return cid

    fitted = {"role": "fitted", "nom": DEMO_IDENTITY["representant"], "email": DEMO_IDENTITY["email"]}
    signed_b = brand_row(next(b for b in brands if b["st"] == "signed"))
    meeting_b = brand_row(next(b for b in brands if b["st"] == "meeting"))
    deal = lambda b, rep: {"marque.siren": "000 000 0%02d" % (sum(map(ord, b["nom"])) % 90), "marque.adresse": f"12 rue Imaginaire, {b['ville']}",
                      "marque.representant": rep, "formule": "abonnement mensuel", "montant": "4 500",
                      "commission": "20", "marque.site": b["domaine"] or "marque.example"}
    contract("partenariat-marque", signed_b, "signed", 9, deal(signed_b, "Camille Roux"),
             [{**fitted, "signed": 8}, {"role": "marque", "nom": "Camille Roux", "email": f"direction@{_slug(signed_b['nom'])}.example",
                                       "token": DEMO_TOKENS["signe"], "doc": DEMO_TOKENS["document"], "signed": 7}],
             signed_b["nom"])
    contract("partenariat-marque", meeting_b, "sent", 2, deal(meeting_b, "Inès Morel"),
             [{**fitted, "signed": 1}, {"role": "marque", "nom": "Inès Morel", "email": f"direction@{_slug(meeting_b['nom'])}.example",
                                       "token": DEMO_TOKENS["a_signer"]}],
             meeting_b["nom"])
    # Brouillon tripartite sur un match accepté : quelques informations restent à compléter
    b, cr = brands[3], creators[13]
    cur.execute("SELECT id FROM matches WHERE brand_id = %s AND creator_id = %s", [b["id"], cr["id"]])
    m = cur.fetchone()
    cur.execute("SELECT * FROM creators WHERE id = %s", [cr["id"]])
    crow = cur.fetchone()
    body = tid["collaboration-createur"][1]["body"]
    vals = cl.proposed_values(cl.variables_in(body), brand_row(b), crow, {k[7:]: v for k, v in ident.items()})
    vals.update({"campagne.description": "présentation de la nouvelle gamme de soins en conditions réelles", "livrables.posts": "2",
                 "livrables.stories": "4", "montant": "900"})
    tmpl_id, t = tid["collaboration-createur"]
    parties = [{"role": "marque", "nom": vals.get("marque.representant") or "", "email": vals.get("marque.email") or ""},
               {"role": "createur", "nom": crow["nom"], "email": crow["email"] or ""}, fitted]
    cur.execute("INSERT INTO contracts (template_id, kind, brand_id, creator_id, match_id, titre, body, variables, parties, status, created_at) "
                "VALUES (%s, 'tripartite', %s, %s, %s, %s, %s, %s, %s, 'draft', %s) RETURNING id",
                [tmpl_id, b["id"], cr["id"], m["id"] if m else None, f"{t['titre']} · {b['nom']} × @{crow['instagram_handle']}",
                 body, json.dumps(vals), json.dumps(parties), ago(0, 3)])
    cid = cur.fetchone()["id"]
    cur.execute("INSERT INTO contract_events (contract_id, type, detail, created_at) VALUES (%s, 'created', %s, %s)",
                [cid, f"Depuis le modèle « {t['titre']} »", ago(0, 3)])


# ── Formulaires fictifs ───────────────────────────────────────────────────────
# Liens connus pour tester la page publique : /f/<jeton>?demo=1 et /f/public/marques?demo=1
DEMO_FORM_TOKENS = {"marque": "demo-formulaire", "createur": "demo-createur", "repondu": "demo-repondu",
                    "expire": "demo-expire", "brief": "demo-brief"}


def _seed_forms(cur, brands, creators, ago):
    import hashlib
    import form_templates as ftpl
    import forms_lib as fl
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    forms = {}
    for f in ftpl.DEFAULTS:
        settings = {**f["settings"], **({"rendez_vous": "https://rendez-vous.example/fitted"} if f["target"] == "brand" else {})}
        cur.execute("INSERT INTO forms (slug, public_slug, target, titre, intro, questions, settings, is_default, created_at) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
                    [f["slug"], f["public_slug"], f["target"], f["titre"], f["intro"], json.dumps(f["questions"]),
                     json.dumps(settings), f["is_default"], ago(20)])
        forms[f["slug"]] = cur.fetchone()
    fq, fc, fb = forms["qualification-marque"], forms["inscription-createur"], forms["brief-campagne"]

    def row(table, pid):
        cur.execute(f"SELECT * FROM {table} WHERE id = %s", [pid])
        return cur.fetchone()

    def link(form, kind, pid, token, status, days, channel="email", expired=False):
        col = "brand_id" if kind == "brand" else "creator_id"
        at = ago(days)
        cur.execute(f"INSERT INTO form_links (form_id, {col}, token_hash, channel, status, sent_at, opened_at, started_at, "
                    "completed_at, expires_at, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    [form["id"], pid, h(token), channel, status, at,
                     at + timedelta(hours=2) if status in ("opened", "started", "completed") else None,
                     at + timedelta(hours=2, minutes=1) if status in ("started", "completed") else None,
                     at + timedelta(hours=2, minutes=3) if status == "completed" else None,
                     at - timedelta(days=1) if expired else at + timedelta(days=60), at])
        return cur.fetchone()["id"]

    def answer(form, kind, pid, token, days, answers, seen=True, source="lien", created_new=False):
        lid = link(form, kind, pid, token, "completed", days) if source == "lien" else None
        table = "brands" if kind == "brand" else "creators"
        sub = fl.after_submit(cur, form, kind, row(table, pid), fl.clean_answers(form["questions"], answers), source,
                              link_id=lid, created_new=created_new, consent=True, iph="demo", duration=95 + days * 7)
        at = ago(days) + timedelta(hours=2, minutes=3)
        cur.execute("UPDATE form_submissions SET created_at = %s, seen_at = %s WHERE id = %s",
                    [at, at + timedelta(hours=1) if seen else None, sub["id"]])
        return sub

    by = lambda plist, st: [p for p in plist if p["st"] == st]
    contacted, signed, qualified = by(brands, "contacted"), by(brands, "signed"), by(brands, "qualified")
    c_contacted = by(creators, "contacted")

    # À remplir (pour essayer la page), expiré, brief à remplir par un client
    link(fq, "brand", contacted[0]["id"], DEMO_FORM_TOKENS["marque"], "sent", 1)
    link(fq, "brand", qualified[0]["id"], DEMO_FORM_TOKENS["expire"], "opened", 75, expired=True)
    link(fb, "brand", signed[0]["id"], DEMO_FORM_TOKENS["brief"], "sent", 2)
    link(fc, "creator", c_contacted[0]["id"], DEMO_FORM_TOKENS["createur"], "opened", 1)
    # Quelques envois sans réponse, pour l'entonnoir
    for i, b in enumerate(contacted[3:7]):
        link(fq, "brand", b["id"], f"demo-envoi-{i}", ["sent", "opened", "started", "opened"][i], 2 + i,
             channel="sequence" if i % 2 else "email")
    for i, c in enumerate(c_contacted[2:5]):
        link(fc, "creator", c["id"], f"demo-envoi-c{i}", ["sent", "opened", "sent"][i], 3 + i, channel="sequence")

    # Réponses : une marque chaude (alerte non vue), une marque tiède, un créateur, un brief, un lead entrant
    answer(fq, "brand", contacted[1]["id"], DEMO_FORM_TOKENS["repondu"], 0, {
        "objectif": "lancement", "produit": "Une nouvelle collection de lin lavé", "budget": "3-8k", "delai": "mois",
        "nb_createurs": "3-5", "experience": "une_fois", "plateformes": ["instagram", "tiktok"], "role": "dirigeant",
        "marque": contacted[1]["nom"], "contact_nom": "Inès Morel", "email": f"ines@{_slug(contacted[1]['nom'])}.example",
        "telephone": "01 00 00 00 42", "contact_pref": "visio", "creneau": "mardi matin", "consentement": True}, seen=False)
    answer(fq, "brand", contacted[2]["id"], "demo-tiede", 3, {
        "objectif": "notoriete", "budget": "lt1k", "delai": "plus_tard", "nb_createurs": "1-2", "experience": "jamais",
        "plateformes": ["instagram"], "role": "autre", "marque": contacted[2]["nom"], "contact_nom": "Hugo Garnier",
        "email": f"hugo@{_slug(contacted[2]['nom'])}.example", "contact_pref": "email", "consentement": True})
    answer(fc, "creator", c_contacted[1]["id"], "demo-createur-repondu", 2, {
        "instagram": f"@{c_contacted[1]['nom']}.demo", "abonnes": 28000, "niche": "beaute", "ville": "Lyon",
        "contenus": ["reels", "tutos", "ugc"], "tarif": "150-400", "dispo": "maintenant", "nom": "Camille Durand",
        "email": "camille.durand@mail.example", "kit_media": "https://liens.example/camille-kit", "consentement": True})
    answer(fb, "brand", signed[1]["id"], "demo-brief-repondu", 1, {
        "produit": "Coffret de bougies parfumées en édition limitée (39 €)", "messages": "Fabriqué à la main en France ; cire végétale ; parfums de saison",
        "lancement": (date.today() + timedelta(days=21)).isoformat(), "livrables": ["reels", "stories"], "nb_createurs": 4,
        "budget": "3-8k", "eviter": "Pas de comparaison avec les grandes enseignes"})
    lead = {"objectif": "ventes", "produit": "Nos maillots de bain recyclés", "budget": "8-20k", "delai": "3mois",
            "nb_createurs": "6-10", "experience": "regulier", "plateformes": ["instagram", "tiktok", "youtube"],
            "role": "marketing", "marque": "Maison Ondine", "contact_nom": "Léa Faure", "email": "lea@maisonondine.example",
            "telephone": "01 00 00 00 77", "site": "maisonondine.example", "contact_pref": "appel",
            "creneau": "jeudi après 14 h", "consentement": True}
    ident = fl.identity(fq, fl.clean_answers(fq["questions"], lead))
    new = fl.create_prospect(cur, fq, ident)
    cur.execute("UPDATE brands SET secteur = 'mode', ville = 'Biarritz' WHERE id = %s", [new["id"]])
    fl._log(cur, "brand", new["id"], "system", f"Lead entrant : fiche créée par le formulaire public « {fq['titre']} »")
    answer(fq, "brand", new["id"], None, 0, lead, seen=False, source="public", created_new=True)


# ── Messagerie : conversations fictives complètes (fil de 2 à 6 messages, relances adaptées à la réponse) ─
# Marques et créatrice inventées (domaines .example), aucune donnée réelle.
def _seed_conversations(cur, seq_b, seq_c, ago):
    today = date.today()

    def bday(d):                                   # prochain jour ouvré (week-end sauté), 9 h à Paris ≈ 8 h UTC
        while d.weekday() >= 5:
            d += timedelta(days=1)
        return d

    def at9(d):
        return datetime.combine(d, datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=8)

    def brand(nom, dom, ville, prenom, nom_dec, status, **extra):
        slug = _slug(nom)
        row = dict(nom=nom, domaine=f"{slug}.example", email_contact=f"contact@{slug}.example", prenom_decideur=prenom,
                   nom_decideur=nom_dec, secteur=dom, ville=ville, source="instagram", status=status,
                   instagram_handle=f"{slug}.demo", created_at=ago(20), **extra)
        pid = _insert(cur, "brands", row)
        assert pid, nom
        return dict(id=pid, nom=nom, email=f"contact@{slug}.example", prenom=prenom)

    def mail(p, direction, days, hours=0, body="", subject=None, step=None, seq=None, sentiment=None, status=None,
             channel="email", reply_to=None, key="brand_id", handled=False):
        out = direction == "outbound"
        row = {key: p["id"], "type": channel, "direction": direction, "sequence_id": seq if out else None, "step": step,
               "subject": subject if channel == "email" else None, "body": body,
               "status": status or ("sent" if out else "received"), "sentiment": sentiment,
               "sent_at": ago(days, hours), "created_at": ago(days, hours),
               "external_id": f"<demo-{len(body)}-{days}-{hours}@fitted.example>" if channel == "email" else None,
               "to_email": (p.get("email") if out else "equipe@fitted.example") if channel == "email" else None,
               "from_email": ("equipe@fitted.example" if out else p.get("email")) if channel == "email" else None,
               "reply_to": reply_to, "handled_at": ago(days, hours) if handled else None}
        return _insert(cur, "messages", row)

    def act(p, typ, body, days, hours=0, key="brand_id"):
        _insert(cur, "activities", {key: p["id"], "type": typ, "body": body, "created_at": ago(days, hours)})

    def task(p, title, due, key="brand_id"):
        _insert(cur, "tasks", {key: p["id"], "title": title, "due_date": due})

    def enrol(p, seq, step, status, nxt=None, key="brand_id"):
        _insert(cur, "prospect_sequences", {"sequence_id": seq, key: p["id"], "current_step": step, "status": status,
                                            "next_send_at": nxt})

    first = ("Bonjour {p},\n\nVotre univers {d} colle parfaitement avec les créatrices de notre réseau.\n\nFitted sélectionne "
             "pour les marques françaises des micro-influenceurs vérifiés (5 000 à 100 000 abonnés). Pour {m}, je peux "
             "vous proposer trois profils dès cette semaine.\n\nAuriez-vous 15 minutes jeudi ou vendredi ?")
    relance = "Bonjour {p},\n\nJe me permets de revenir vers vous : voulez-vous que je vous envoie les trois profils, sans engagement ?"
    subj = "Des créateurs {d} pour {m}"

    def opening(p, d, days, hours=0, step2=None):
        s = subj.format(d=d, m=p["nom"])
        mid = mail(p, "outbound", days, hours, first.format(p=p["prenom"], d=d, m=p["nom"]), s, 1, seq_b)
        if step2 is not None:
            mid = mail(p, "outbound", step2, 1, relance.format(p=p["prenom"]), "Re: " + s, 2, seq_b, reply_to=mid)
        return "Re: " + s, mid

    def quote(p, days):
        return (f"\n\nLe {(today - timedelta(days=days)).strftime('%d/%m/%Y')} à 10:02, Équipe Fitted "
                f"<equipe@fitted.example> a écrit :\n> Bonjour {p['prenom']},\n>\n> Je me permets de revenir vers vous : "
                "voulez-vous que je vous envoie les trois profils, sans engagement ?\n")

    # 1. Réponse positive, message cité replié, à traiter
    p = brand("Grésille Couture", "mode", "Lyon", "Margaux", "Fictif", "replied", montant_estime=4500, commission_pct=20)
    s, last = opening(p, "mode", 6, 2, step2=2)
    mail(p, "inbound", 0, 3, "Bonjour,\n\nOui, envoyez-moi les trois profils, ça m'intéresse. Nous lançons une capsule "
         "printemps en mars, ce serait le bon moment.\n\nMargaux" + quote(p, 2), s, sentiment="positive", reply_to=last)
    enrol(p, seq_b, 2, "replied")
    act(p, "status", "Statut : contacté → a répondu", 0, 3)
    task(p, "Répondre à Grésille Couture", today)

    # 2. « Pas maintenant, recontactez-moi en mars » : séquence arrêtée, tâche et conversation reportées au 1er jour ouvré de mars
    p = brand("Sorbier Déco", "maison", "Nantes", "Julien", "Fictif", "replied")
    s, last = opening(p, "maison & déco", 13, 0, step2=9)
    mail(p, "inbound", 7, 4, "Bonjour,\n\nMerci pour votre relance. Ce n'est pas le bon moment, nos budgets sont bouclés "
         "pour cette fin d'année. Recontactez-moi en mars, nous préparerons alors la saison d'été.\n\nBien à vous,\nJulien",
         s, sentiment="neutral", reply_to=last)
    enrol(p, seq_b, 2, "replied")
    march = bday(date(today.year + (1 if today.month >= 3 else 0), 3, 1))
    cur.execute("INSERT INTO conversation_state (brand_id, snoozed_until) VALUES (%s, %s)", [p["id"], at9(march)])
    task(p, f"Relancer Sorbier Déco : a demandé à être recontacté en mars {march.year}", march)
    act(p, "sequence", f"Réponse « plus tard » : séquence arrêtée, relance prévue le {march.strftime('%d/%m/%Y')}", 7, 4)

    # 3. Absence : relance reprogrammée le jour ouvré qui suit le retour
    p = brand("Opalis Bijoux", "bijoux", "Bordeaux", "Sarah", "Fictif", "contacted")
    s, last = opening(p, "bijoux", 2, 5)
    back = today + timedelta(days=6)
    mail(p, "inbound", 2, 4, f"Bonjour,\n\nJe suis absente du bureau jusqu'au {back.strftime('%d/%m/%Y')} inclus, avec un "
         "accès limité à mes e-mails. Je vous répondrai dès mon retour.\n\nSarah", "Réponse automatique : " + s,
         sentiment="auto", reply_to=last, handled=True)
    resume = bday(back + timedelta(days=1))
    enrol(p, seq_b, 1, "active", at9(resume))
    act(p, "sequence", f"Réponse automatique (absente jusqu'au {back.strftime('%d/%m')}) : Relance 1 reprogrammée le "
        f"{resume.strftime('%d/%m/%Y')}", 2, 4)

    # 4. Demande de tarifs : à traiter, la réponse rapide « Tarifs » est mise en avant
    p = brand("Céramiques Lune", "maison", "Marseille", "Nadia", "Fictif", "replied")
    s, last = opening(p, "maison & déco", 4, 6)
    mail(p, "inbound", 0, 20, "Bonjour,\n\nVotre approche m'intéresse. Avant d'aller plus loin : quels sont vos tarifs, "
         "et comment se passe la rémunération des créatrices ?\n\nMerci,\nNadia", s, sentiment="neutral", reply_to=last)
    enrol(p, seq_b, 1, "replied")
    task(p, "Répondre à Céramiques Lune", today)

    # 5. Refus : perdue avec motif, séquence arrêtée
    p = brand("Bougies Orme", "lifestyle", "Lille", "Thomas", "Fictif", "lost",
              motif_perte="Travaille déjà avec une agence d'influence")
    s, last = opening(p, "lifestyle", 10, 0, step2=6)
    mail(p, "inbound", 5, 2, "Bonjour,\n\nMerci, mais nous travaillons déjà avec une agence d'influence et ne cherchons "
         "pas d'autre partenaire.\n\nCordialement,\nThomas", s, sentiment="negative", reply_to=last, handled=True)
    enrol(p, seq_b, 2, "stopped")
    act(p, "status", "Statut : contacté → perdu (Travaille déjà avec une agence d'influence)", 5, 2)

    # 6. Lead entrant : jamais contactée, elle écrit la première
    p = brand("Linge Nacre", "mode", "Rennes", "Élise", "Fictif", "discovered")
    mail(p, "inbound", 0, 5, "Bonjour,\n\nUne amie m'a parlé de Fitted. Nous sommes une petite marque de linge de maison "
         "et aimerions travailler avec des créatrices. Comment ça marche concrètement ?\n\nÉlise",
         "Collaboration avec des créatrices", sentiment="neutral")
    act(p, "system", "Lead entrant : premier message reçu sans prise de contact préalable", 0, 5)

    # 7. Conversation suivie : réponse envoyée dans le même fil, appel noté, WhatsApp, en attente
    p = brand("Pivoine Beauté", "beaute", "Paris", "Chloé", "Fictif", "meeting", montant_estime=8000, commission_pct=20)
    s, last = opening(p, "beauté", 9, 3)
    got = mail(p, "inbound", 5, 6, "Bonjour,\n\nAvec plaisir. Jeudi 11 h me convient.\n\nChloé", s, sentiment="positive",
               reply_to=last)
    mail(p, "outbound", 5, 2, "Bonjour Chloé,\n\nParfait, je vous appelle jeudi à 11 h. Je vous envoie d'ici là "
         "trois profils beauté.\n\nBelle journée", s, reply_to=got)
    act(p, "call", "Appel de 20 minutes : budget 2 500 € par mois, souhaite 4 créatrices skincare à Paris.", 3, 4)
    mail(p, "outbound", 2, 1, "Bonjour Chloé, comme convenu voici le récapitulatif de notre appel. Je vous envoie "
         "la sélection lundi.", channel="whatsapp")
    enrol(p, seq_b, 1, "replied")
    task(p, "Envoyer la sélection à Pivoine Beauté", today + timedelta(days=3))

    # 8. Créatrice intéressée par DM Instagram : à traiter, réponse rapide « Lien d'inscription »
    cur.execute("INSERT INTO creators (instagram_handle, nom, niche, ville, followers, engagement_rate, status, created_at, "
                "bio, email) VALUES ('clara.atelier.demo', 'Clara Fictif', 'mode', 'Toulouse', 18400, 4.2, 'replied', %s, "
                "'Créatrice mode · profil fictif de démonstration', 'clara.atelier@mail.example') "
                "ON CONFLICT DO NOTHING RETURNING id", [ago(15)])
    row = cur.fetchone()
    if row:
        c = dict(id=row["id"], nom="Clara", prenom="Clara")
        mail(c, "outbound", 3, 2, "Bonjour Clara ! Tes looks de saison sont très bien construits. Fitted propose des "
             "collaborations rémunérées avec des marques mode françaises, l'inscription est gratuite. Je t'envoie le lien ?",
             channel="instagram_dm", step=1, seq=seq_c, key="creator_id")
        mail(c, "inbound", 0, 2, "Coucou ! Oui carrément, envoie-moi le lien, je suis curieuse de voir les marques.",
             channel="instagram_dm", sentiment="positive", key="creator_id")
        act(c, "status", "Statut : contacté → a répondu", 0, 2, key="creator_id")


# ── Journal d'erreurs : entrées fictives (regroupées, résolues), une pause en cours ──────────────────────

TRACE = ('Traceback (most recent call last):\n  File "/app/{file}", line {line}, in {fn}\n    {code}\n{exc}\n')


def _seed_logs(cur, brands, creators, seq_b, ago):
    """Une quinzaine d'erreurs et d'avertissements fictifs, et le compte Instagram (Unipile) en pause."""
    import errorlog
    cur.execute("UPDATE unipile_accounts SET paused_until = NOW() + interval '5 hours', pause_reason = %s "
                "WHERE account_id = 'demo-instagram'",
                ["Instagram demande une vérification du compte : DM en pause 6 h (simulation)."])
    b, c = brands[4]["id"], creators[3]["id"]
    rows = [
        # source, niveau, catégorie, message, détail, contexte, occurrences, première fois (h), dernière fois (h), résolue
        ("robot", "error", "email", "Envois d'emails suspendus (auth) : Identifiants refusés par le serveur d'envoi. "
         "Avec Gmail, il faut un « mot de passe d'application ».", None,
         {"mail_account": "equipe@fitted.example", "state": "auth", "logger": "outreach.mailer"}, 3, 30, 2, False),
        ("robot", "warning", "email", "Envois d'emails en pause (equipe@fitted.example) : Identifiants refusés par le "
         "serveur d'envoi.", None, {"mail_account": "equipe@fitted.example", "logger": "outreach.sequences"}, 9, 29, 1, False),
        ("robot", "error", "dm", "Unipile : compte Instagram fitted.demo en pause 6 h : Instagram demande une vérification "
         "du compte (simulation).", None, {"unipile_account": "demo-instagram", "provider": "INSTAGRAM",
                                          "account_name": "fitted.demo", "logger": "outreach.unipile_send"}, 1, 1, 1, False),
        ("api", "warning", "webhook", "Webhook Unipile refusé : en-tête secret absent ou invalide", None,
         {"route": "/api/unipile/webhook"}, 27, 96, 0.3, False),
        ("robot", "warning", "recherche", "HikerAPI /v2/user/by/username → 429", None,
         {"logger": "sources.hiker", "where": "hiker._get:50", "job": "tick", "search_id": "demo-recherche-mode",
          "target": "creator", "domaine": "mode"}, 12, 20, 3, False),
        ("robot", "warning", "ia", "IA : clé Groq refusée", None, {"logger": "llm"}, 4, 26, 5, False),
        ("robot", "error", "email", f"Envoi séquence 5f0c2a1e-0000-4000-8000-000000000042 en échec : 'ascii' codec can't "
         "encode character '\\xe9' in position 7",
         TRACE.format(file="outreach/mailer.py", line=212, fn="compose", code="msg['To'] = formataddr((to_name, to_email))",
                      exc="UnicodeEncodeError: 'ascii' codec can't encode character '\\xe9' in position 7 (simulation)"),
         {"prospect_kind": "brand", "prospect_id": str(b), "sequence_id": str(seq_b), "mail_account": "equipe@fitted.example",
          "logger": "outreach.sequences"}, 4, 30, 6, False),
        ("robot", "warning", "email", "Lecture IMAP interrompue après 12 message(s) : timed out", None,
         {"logger": "outreach.mailer"}, 5, 40, 8, False),
        ("robot", "warning", "enrichissement", "Audience Instagram des marques interrompue : HikerAPI → 404", None,
         {"logger": "enrichment.profiles"}, 6, 50, 10, False),
        ("robot", "warning", "recherche", "Apify clockworks~tiktok-scraper → 402 Not enough usage credit (simulation)", None,
         {"logger": "sources.apify"}, 1, 26, 26, False),
        ("robot", "warning", "formulaires", "Lien de formulaire non créé : formulaire introuvable ou archivé", None,
         {"logger": "outreach.form_links"}, 1, 50, 50, False),
        ("robot", "error", "base", "La tâche « Lecture des réponses » a planté : could not connect to server: Connection refused",
         TRACE.format(file="database.py", line=16, fn="cursor", code="conn = psycopg2.connect(DATABASE_URL)",
                      exc="psycopg2.OperationalError: could not connect to server: Connection refused (simulation)"),
         {"logger": "apscheduler.executors.default"}, 2, 60, 58, True),
        ("api", "error", "api", "Erreur serveur sur GET /api/brands/{prospect_id} : KeyError ('score')",
         TRACE.format(file="routers/prospects.py", line=120, fn="get_prospect", code="row['score']",
                      exc="KeyError: 'score' (simulation)"), {"route": "/api/brands/{prospect_id}", "method": "GET"}, 2, 30, 28, True),
        ("robot", "warning", "contrats", "Email de contrat non envoyé (otp) : Aucune boîte mail connectée", None,
         {"logger": "outreach.contract_mail"}, 1, 75, 75, True),
        ("robot", "error", "dm", f"DM @{CREATORS[3]}.demo : Instagram : challenge_required", None,
         {"prospect_kind": "creator", "prospect_id": str(c), "logger": "outreach.sequences"}, 2, 130, 120, True),
        ("robot", "error", "systeme", "Job manuel analyse_ia en échec : Interrompu par un redémarrage du worker", None,
         {"job": "analyse_ia", "logger": "scheduler"}, 1, 290, 290, True),
    ]
    # Détails des occurrences : ce que faisait le robot juste avant, réponse du service, emplacement dans le code
    crumbs = {
        "Envoi séquence": [("outreach.sequences", "info", "Envois : 4 email(s) à partir de equipe@fitted.example"),
                           ("outreach.sequences", "info", "Étape 2 « Relance douce » pour Maison Écume"),
                           ("outreach.mailer", "info", "Email envoyé à contact@maison-ecume.example"),
                           ("outreach.sequences", "info", "Étape 1 « Premier contact » pour Atelier Iris")],
        "HikerAPI": [("searches", "info", "Recherche creator / mode (simulation)"),
                     ("sources.hiker", "info", "Hashtag #modeethique : 48 comptes"),
                     ("httpx", "info", "HTTP Request: GET https://api.hikerapi.com/v2/user/by/username?username=lea.mode \"HTTP/1.1 200 OK\""),
                     ("httpx", "info", "HTTP Request: GET https://api.hikerapi.com/v2/user/by/username?username=ines.style \"HTTP/1.1 429 Too Many Requests\"")],
        "Envois d'emails suspendus": [("outreach.sequences", "info", "Envois : 6 email(s) à partir de equipe@fitted.example"),
                                      ("outreach.mailer", "warning", "Connexion SMTP smtp.gmail.com:587")],
        "Lecture IMAP": [("outreach.replies", "info", "Relevé de equipe@fitted.example"),
                         ("outreach.mailer", "info", "IMAP : 12 message(s) lu(s) sur 40")],
        "La tâche « Lecture des réponses »": [("outreach.replies", "info", "Relevé de equipe@fitted.example")],
    }
    http = {
        "HikerAPI": {"status": 429, "reason": "Too Many Requests", "method": "GET",
                     "url": "https://api.hikerapi.com/v2/user/by/username?username=ines.style",
                     "body": '{"detail": "Rate limit exceeded: 20 per 1 second (simulation)"}'},
        "Apify": {"status": 402, "reason": "Payment Required", "method": "POST",
                  "url": "https://api.apify.com/v2/acts/clockworks~tiktok-scraper/run-sync-get-dataset-items",
                  "body": '{"error": {"type": "not-enough-usage-to-run-paid-actor", "message": "Not enough usage credit (simulation)"}}'},
        "Audience Instagram": {"status": 404, "reason": "Not Found", "method": "GET",
                               "url": "https://api.hikerapi.com/v2/user/by/username?username=maison.alba",
                               "body": '{"detail": "User not found (simulation)"}'},
        "Envois d'emails suspendus": {"smtp_code": 534, "body": "5.7.9 Application-specific password required (simulation)"},
    }
    where = {"Envoi séquence": "outreach/mailer.py:212 · compose", "HikerAPI": "sources/hiker.py:50 · _get",
             "La tâche « Lecture des réponses »": "database.py:16 · cursor",
             "Erreur serveur": "routers/prospects.py:120 · get_prospect",
             "Envois d'emails suspendus": "outreach/mailer.py:152 · set_mail_health",
             "Lecture IMAP": "outreach/mailer.py:420 · fetch_inbound", "Apify": "sources/apify.py:88 · run_actor",
             "Audience Instagram": "enrichment/profiles.py:51 · enrich_brand_instagram"}
    others = [x["id"] for x in brands[5:12]]
    rnd = __import__("random").Random(7)

    def pick(table, msg):
        return next((v for k, v in table.items() if msg.startswith(k) or k in msg[:40]), None)

    for source, level, cat, msg, detail, ctx, n, first, last, resolved in rows:
        lid = errorlog.write(cur, errorlog.make_entry(source, level, cat, msg, detail, ctx, location=pick(where, msg),
                                                      exc_type=(detail or "").strip().splitlines()[-1].split(":")[0] if detail else ""))
        cur.execute("UPDATE error_log SET count = %s, first_seen = NOW() - %s * interval '1 hour', "
                    "last_seen = NOW() - %s * interval '1 hour', resolved_at = CASE WHEN %s THEN NOW() - %s * interval '1 hour' END, "
                    "version = %s, first_version = %s WHERE id = %s",
                    [n, first, last, resolved, max(0, last - 1), "d3m0f1t", "d3m0f1t" if first < 100 else "9a7c2e1", lid])
        cur.execute("DELETE FROM error_log_events WHERE log_id = %s", [lid])
        cur.execute("DELETE FROM error_log_days WHERE log_id = %s", [lid])
        hours = sorted([last] + [rnd.uniform(last, first) for _ in range(n - 2)] + ([first] if n > 1 else []), reverse=True)
        bc = pick(crumbs, msg) or []
        for i, h in enumerate(hours):
            at_s = f"(NOW() - {h:.3f} * interval '1 hour')"
            ev_ctx = dict(ctx)
            if ctx.get("prospect_id") and i < len(hours) - 1 and cat == "email":      # le même souci sur d'autres fiches
                ev_ctx["prospect_id"] = str(others[i % len(others)])
            ev_crumbs = [{"at": None, "level": lvl, "logger": lg, "message": m} for lg, lvl, m in bc]
            cur.execute(f"INSERT INTO error_log_days (log_id, day, n) VALUES (%s, ({at_s} AT TIME ZONE 'Europe/Paris')::date, 1) "
                        "ON CONFLICT (log_id, day) DO UPDATE SET n = error_log_days.n + 1", [lid])
            if i >= len(hours) - errorlog.MAX_EVENTS:
                cur.execute(f"INSERT INTO error_log_events (log_id, at, message, context, breadcrumbs, http, env, detail) "
                            f"VALUES (%s, {at_s}, %s, %s, %s, %s, %s, %s)",
                            [lid, msg, json.dumps(ev_ctx), json.dumps(ev_crumbs),
                             json.dumps(pick(http, msg)) if pick(http, msg) else None,
                             json.dumps({"service": "worker" if source == "robot" else "api", "version": "d3m0f1t",
                                         "region": "europe-west4", "python": "3.12.7", "host": "demo-7f9c",
                                         "uptime_s": int(3600 * (5 + i))}), detail])
        # horodatage du fil d'Ariane : quelques secondes avant chaque occurrence
        cur.execute("""UPDATE error_log_events e SET breadcrumbs = (
                         SELECT COALESCE(jsonb_agg(b || jsonb_build_object('at', to_char((e.at - (cnt - ord) * interval '7 seconds')
                                AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"+00:00"')) ORDER BY ord), '[]'::jsonb)
                         FROM jsonb_array_elements(e.breadcrumbs) WITH ORDINALITY AS t(b, ord),
                              LATERAL (SELECT jsonb_array_length(e.breadcrumbs) + 1 AS cnt) c)
                       WHERE log_id = %s""", [lid])


# ── Messageries Unipile (comptes et échanges fictifs, aucun appel réseau) ──────

def _seed_unipile(cur, ago):
    from routers.unipile import DEMO_ACCOUNTS
    now_plus = lambda d: datetime.now(timezone.utc) + timedelta(days=d, hours=3)
    for a in DEMO_ACCOUNTS:
        cur.execute("INSERT INTO unipile_accounts (account_id, provider, name, username, own_id, status, premium, connected_at) "
                    "VALUES (%s, %s, %s, %s, %s, 'OK', %s, %s) ON CONFLICT DO NOTHING",
                    [a["account_id"], a["provider"], a["name"], a["username"], a["own_id"], a["premium"], ago(a["days"])])
    today = datetime.now(timezone.utc).astimezone().date()
    for acc, action, n in (("demo-linkedin", "linkedin_invite", 7), ("demo-linkedin", "linkedin_message", 12),
                           ("demo-linkedin", "linkedin_profile", 19), ("demo-linkedin", "search_rows", 140),
                           ("demo-instagram", "instagram_dm", 6), ("demo-whatsapp", "whatsapp_chat", 1)):
        cur.execute("INSERT INTO unipile_usage (day, account_id, action, n) VALUES ((NOW() AT TIME ZONE 'Europe/Paris')::date, "
                    "%s, %s, %s) ON CONFLICT DO NOTHING", [acc, action, n])
    steps = [dict(canal="linkedin", subject="", delay_days=0, accept_days=14,
                  body="Bonjour {prenom}, je travaille avec des marques {domaine} françaises et leurs créatrices. "
                       "Ravie d'échanger avec vous ici."),
             dict(canal="linkedin", subject="", delay_days=2,
                  body="Merci pour la mise en relation, {prenom}. Fitted sélectionne des micro-influenceuses vérifiées pour "
                       "les marques comme {marque}. Voulez-vous que je vous envoie trois profils ?"),
             dict(subject="Trois créatrices pour {marque}", delay_days=5,
                  body="Bonjour {prenom},\n\nJe vous ai écrit sur LinkedIn : je peux vous envoyer trois profils {domaine} "
                       "cette semaine. Intéressée ?")]
    cur.execute("INSERT INTO sequences (nom, target_type, canal, active, auto_enroll, auto_score_min, steps) "
                "VALUES ('Décideurs · LinkedIn puis email', 'brand', 'email', TRUE, FALSE, 50, %s) RETURNING id",
                [json.dumps(steps)])
    seq = cur.fetchone()["id"]

    def brand(nom, prenom, status):
        slug = _slug(nom)
        cur.execute("INSERT INTO brands (nom, domaine, secteur, ville, source, status, prenom_decideur, nom_decideur, "
                    "linkedin_url, effectif, created_at) VALUES (%s, %s, 'mode', 'Paris', 'linkedin', %s, %s, 'Fictif', %s, "
                    "'11 à 50 salariés', %s) ON CONFLICT DO NOTHING RETURNING id",
                    [nom, f"{slug}.example", status, prenom, f"https://www.linkedin.com/company/{slug}-demo/", ago(12)])
        row = cur.fetchone()
        if not row:
            return None
        cur.execute("INSERT INTO contacts (brand_id, nom, role, linkedin, linkedin_id, source, principal) "
                    "VALUES (%s, %s, 'Fondatrice', %s, %s, 'linkedin', TRUE)",
                    [row["id"], f"{prenom} Fictif", f"https://www.linkedin.com/in/{_slug(prenom)}-{slug}-demo/",
                     f"ACoDEMO{slug[:6]}"])
        return row["id"]

    def msg(bid, direction, days, hours, body, step=None, variant="message", sentiment=None, chat="demo-chat-1"):
        cur.execute("INSERT INTO messages (brand_id, type, direction, status, sequence_id, step, body, sentiment, chat_id, "
                    "account_id, variant, external_id, sent_at, created_at) VALUES (%s, 'linkedin', %s, %s, %s, %s, %s, %s, "
                    "%s, 'demo-linkedin', %s, %s, %s, %s)",
                    [bid, direction, "sent" if direction == "outbound" else "received", seq, step, body, sentiment,
                     chat if variant == "message" else None, variant, f"demo-li-{days}-{hours}-{direction}",
                     ago(days, hours), ago(days, hours)])

    # 1. Invitation acceptée, message envoyé, réponse positive : à traiter, « Répondre » passe par LinkedIn
    b = brand("Maison Albâtre", "Hélène", "replied")
    if b:
        msg(b, "outbound", 6, 3, "Bonjour Hélène, je travaille avec des marques mode françaises et leurs créatrices. "
            "Ravie d'échanger avec vous ici.", step=1, variant="invitation")
        cur.execute("INSERT INTO linkedin_invites (account_id, brand_id, provider_id, public_identifier, note, status, "
                    "invited_at, accepted_at) VALUES ('demo-linkedin', %s, 'ACoDEMOmaison', 'helene-maisonalbatre-demo', %s, "
                    "'accepted', %s, %s)", [b, "Bonjour Hélène, je travaille avec des marques mode françaises et leurs "
                                               "créatrices. Ravie d'échanger avec vous ici.", ago(6, 3), ago(4, 1)])
        cur.execute("INSERT INTO activities (brand_id, type, body, created_at) VALUES (%s, 'sequence', %s, %s)",
                    [b, "Invitation LinkedIn acceptée : le message LinkedIn suivant peut partir", ago(4, 1)])
        msg(b, "outbound", 2, 5, "Merci pour la mise en relation, Hélène. Fitted sélectionne des micro-influenceuses "
            "vérifiées pour les marques comme Maison Albâtre. Voulez-vous que je vous envoie trois profils ?\n\n"
            "Si ce n'est pas le bon moment, dites-le-moi simplement.", step=2)
        msg(b, "inbound", 0, 4, "Bonjour, oui avec plaisir ! Nous préparons justement la collection d'été. "
            "Envoyez-moi les profils ici.", sentiment="positive")
        cur.execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status) VALUES (%s, %s, 2, 'replied')",
                    [seq, b])
        cur.execute("INSERT INTO tasks (brand_id, title, due_date) VALUES (%s, 'Répondre à Hélène Fictif (LinkedIn)', %s)",
                    [b, today])
    # 2. Invitation envoyée, en attente d'acceptation : l'étape message attend
    b = brand("Atelier Ondine", "Romane", "contacted")
    if b:
        msg(b, "outbound", 2, 2, "Bonjour Romane, je travaille avec des marques mode françaises et leurs créatrices. "
            "Ravie d'échanger avec vous ici.", step=1, variant="invitation")
        cur.execute("INSERT INTO linkedin_invites (account_id, brand_id, provider_id, public_identifier, note, invited_at) "
                    "VALUES ('demo-linkedin', %s, 'ACoDEMOatelie', 'romane-atelierondine-demo', 'Bonjour Romane…', %s)",
                    [b, ago(2, 2)])
        cur.execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status, next_send_at, last_error) "
                    "VALUES (%s, %s, 1, 'active', NOW() + interval '3 hours', "
                    "'En attente de l''acceptation de l''invitation LinkedIn')", [seq, b])
        cur.execute("INSERT INTO activities (brand_id, type, body, created_at) VALUES (%s, 'sequence', %s, %s)",
                    [b, "Invitation LinkedIn envoyée à Romane Fictif : l'étape LinkedIn suivante attend son acceptation",
                     ago(2, 2)])
    # 3. D'autres décideurs trouvés par la recherche LinkedIn, à chaque étape de la séquence
    for n, (nom, prenom, status, stage, days) in enumerate([
            ("Studio Garance", "Margaux", "contacted", "invited", 1), ("Maison Ébène", "Clémence", "contacted", "invited", 3),
            ("Atelier Nacre", "Juliette", "contacted", "accepted", 6), ("Comptoir Sienne", "Anaïs", "contacted", "accepted", 8),
            ("Lin & Laine", "Pauline", "replied", "neutral", 9), ("Maison Corail", "Élodie", "lost", "negative", 11),
            ("Studio Ocre", "Bastien", "qualified", None, 2), ("Atelier Velours", "Mathilde", "qualified", None, 4)]):
        b = brand(nom, prenom, status)
        if not b:
            continue
        cur.execute("UPDATE brands SET created_at = %s, effectif = %s WHERE id = %s",
                    [ago(days + 2), ["1 à 10 salariés", "11 à 50 salariés", "51 à 200 salariés"][n % 3], b])
        if not stage:
            continue
        chat = f"demo-chat-{n + 2}"
        invite = f"Bonjour {prenom}, je travaille avec des marques mode françaises et leurs créatrices. Ravie d'échanger avec vous ici."
        msg(b, "outbound", days, 2, invite, step=1, variant="invitation", chat=chat)
        accepted = stage != "invited"
        cur.execute("INSERT INTO linkedin_invites (account_id, brand_id, provider_id, public_identifier, note, status, "
                    "invited_at, accepted_at) VALUES ('demo-linkedin', %s, %s, %s, %s, %s, %s, %s)",
                    [b, f"ACoDEMO{n}{_slug(nom)[:5]}", f"{_slug(prenom)}-{_slug(nom)}-demo", invite,
                     "accepted" if accepted else "pending", ago(days, 2), ago(days - 1, 1) if accepted else None])
        if accepted:
            msg(b, "outbound", days - 2, 3, f"Merci pour la mise en relation, {prenom}. Fitted sélectionne des "
                f"micro-influenceuses vérifiées pour les marques comme {nom}. Voulez-vous que je vous envoie trois profils ?",
                step=2, chat=chat)
        if stage in ("neutral", "negative"):
            text = ("Bonjour, pourquoi pas. Comment fixez-vous vos tarifs ?" if stage == "neutral"
                    else "Merci, mais nous travaillons déjà avec une agence.")
            msg(b, "inbound", days - 4, 1, text, sentiment=stage, chat=chat)
            cur.execute("UPDATE messages SET handled_at = %s WHERE brand_id = %s AND direction = 'inbound'", [ago(days - 4), b])
        cur.execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status, next_send_at, last_error) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    [seq, b, 2 if accepted else 1, "active" if stage in ("invited", "accepted") else "replied" if stage == "neutral" else "stopped",
                     now_plus(1 if stage == "accepted" else 0) if stage in ("invited", "accepted") else None,
                     "En attente de l'acceptation de l'invitation LinkedIn" if stage == "invited" else None])
