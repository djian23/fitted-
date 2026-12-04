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
    "integrations": {**{k: True for k in ("hiker_api_key", "outscraper_api_key", "meta_access_token",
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
    "demo": True,
}


def settings() -> dict:
    now = datetime.now(timezone.utc).isoformat()
    s = json.loads(json.dumps(SETTINGS))
    s["worker"]["seen_at"] = s["mail"]["connected_at"] = s["llm"]["last_ok_at"] = now
    return s


# ── Cycle de vie ──────────────────────────────────────────────────────────────

def _seeded_at() -> float | None:
    try:
        with cursor("public") as cur:
            # Une démo créée avant l'ajout des contrats est recréée (tables manquantes)
            cur.execute("SELECT value FROM demo.settings WHERE key = 'demo_seeded_at' "
                        "AND to_regclass('demo.contract_mails') IS NOT NULL")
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
            for _ in range(n):
                row = (_fake_brand(rng, s["domaine"], s["ville"], s["id"]) if s["target"] == "brand"
                       else _fake_creator(rng, s["domaine"], s["ville"], s["id"], s["followers_min"], s["followers_max"]))
                new += bool(_insert(cur, "brands" if s["target"] == "brand" else "creators", row))
            details = {src: {"found": n // len(s["sources"]), "new": new // len(s["sources"])} for src in s["sources"]}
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
                                    ("creator", "mode", "done"), ("brand", "food", "failed"), ("creator", "sport", "done")]):
        searches.append(ins("searches", dict(
            target=t, domaine=d, keywords=["fabriqué en France"] if i == 0 else [], ville="Paris" if i % 2 == 0 else None,
            sources=["instagram", "google_maps", "registre"] if t == "brand" else ["instagram"],
            followers_min=5000 if t == "creator" else None, followers_max=100000 if t == "creator" else None,
            max_results=30, recurrente=(i == 1), status=st,
            checked_count=[120, 210, 64, 135, 0, 88][i], found_count=[28, 30, 17, 22, 0, 14][i], new_count=[22, 26, 15, 18, 0, 11][i],
            details={"instagram": {"found": 12, "new": 9}, "google_maps": {"found": 10, "new": 8},
                     "registre": {"found": 6, "new": 5}} if t == "brand" and st == "done" else {},
            error="Quota Outscraper atteint pour aujourd'hui (simulation)." if st == "failed" else None,
            created_at=ago(13 - i * 2), started_at=ago(13 - i * 2),
            finished_at=ago(13 - i * 2) + timedelta(minutes=4))))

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
            siren=f"{900000000 + i}" if src == "registre" else None,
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
            search_id=searches[0] if i % 3 == 0 else (searches[2] if i % 3 == 1 else None),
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

    cur.execute("UPDATE brands b SET score = brand_score(b), scored_at = NOW()")
    cur.execute("UPDATE creators c SET score = creator_score(c), scored_at = NOW()")

    seq_b = ins("sequences", dict(nom="Marques mode · premier contact", target_type="brand", canal="email", active=True,
                                  auto_enroll=True, auto_domaine="mode", auto_score_min=50, steps=BRAND_STEPS))
    seq_c = ins("sequences", dict(nom="Créateurs beauté · invitation", target_type="creator", canal="email", active=True,
                                  auto_enroll=False, auto_domaine=None, auto_score_min=50, steps=CREATOR_STEPS))
    ins("sequences", dict(nom="Créateurs · DM Instagram", target_type="creator", canal="instagram_dm", active=False,
                          auto_enroll=False, auto_domaine=None, auto_score_min=60,
                          steps=[dict(subject="", delay_days=0, body="Bonjour {prenom} ! {accroche}. On aimerait te proposer des collabs via Fitted.")]))

    replies = [("positive", "Bonjour, merci pour votre message. Le sujet nous intéresse, pouvez-vous m'appeler jeudi matin ?"),
               ("negative", "Bonjour, nous ne sommes pas intéressés pour le moment. Merci de ne plus nous relancer."),
               ("neutral", "Bonjour, pouvez-vous m'en dire plus sur vos tarifs ?"),
               ("auto", "Je suis absente jusqu'au 12. Je répondrai à mon retour.")]

    def msg(key, pid, seq, step, days, direction="outbound", status="sent", sentiment=None, subject=None, body=None, error=None):
        ins("messages", {key: pid, "type": "email", "direction": direction, "sequence_id": seq, "step": step,
                         "subject": subject or "Des créateurs vérifiés pour vous",
                         "body": body or "Bonjour,\n\nFitted met en relation les marques avec des micro-influenceurs vérifiés…",
                         "status": status, "sentiment": sentiment, "error": error, "sent_at": ago(days, 2),
                         "created_at": ago(days, 2), "to_email": "contact@exemple.example", "from_email": "equipe@fitted.example"})

    k = 0
    for kind, plist, seq in (("brand", brands, seq_b), ("creator", creators, seq_c)):
        key = "brand_id" if kind == "brand" else "creator_id"
        for i, p in enumerate(plist):
            if p["st"] in ("discovered", "qualified"):
                if p["st"] == "qualified" and i % 3 == 0:
                    ins("prospect_sequences", {"sequence_id": seq, key: p["id"], "current_step": 0, "status": "active",
                                               "next_send_at": now + timedelta(hours=3)})
                continue
            d = 1 + i % 12
            msg(key, p["id"], seq, 1, d)
            ps_status = "active" if p["st"] == "contacted" else "replied"
            ins("prospect_sequences", {"sequence_id": seq, key: p["id"], "current_step": 1, "status": ps_status,
                                       "next_send_at": now + timedelta(days=2) if ps_status == "active" else None})
            if p["st"] == "contacted" and i % 2:
                msg(key, p["id"], seq, 2, max(0, d - 4), subject="Re: Des créateurs vérifiés pour vous")
            if p["st"] != "contacted":
                sent, body = replies[k % 4] if p["st"] == "replied" else (("negative", replies[1][1]) if p["st"] == "lost" else replies[0])
                k += 1
                msg(key, p["id"], seq, None, max(0, d - 1), direction="inbound", status="received", sentiment=sent,
                    subject="Re: Des créateurs vérifiés pour vous", body=body)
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
    import demo_history                      # un an d'historique pour les vues par mois et par année
    demo_history.seed_history(cur, now)
    rng.random()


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
    deal = lambda b, rep: {"marque.siren": "900 000 0%02d" % (sum(map(ord, b["nom"])) % 90), "marque.adresse": f"12 rue Imaginaire, {b['ville']}",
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
