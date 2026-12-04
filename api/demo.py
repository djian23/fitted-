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
    "integrations": {k: True for k in ("hiker_api_key", "outscraper_api_key", "meta_access_token",
                                       "instagram_username", "instagram_password", "openrouter_api_key")},
    "worker": {"online": True, "seen_at": None, "mail": True},
    "llm": {"models": 14, "calls_today": 37, "requests_today": 41, "budget": 45, "cooling": ["google/gemma-4-31b-it:free"], "paused_until": None,
            "last_model": "nvidia/nemotron-3.5-lightning:free", "last_ok_at": None,
            "last_error": "google/gemma-4-31b-it:free : limite atteinte"},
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
            cur.execute("SELECT value FROM demo.settings WHERE key = 'demo_seeded_at'")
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
    rng.random()
