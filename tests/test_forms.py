"""Formulaires de qualification : modèles fournis, pré-remplissage, réponses (fiche, score, statut, tâche, séquences),
liens invalides ou déjà utilisés, leads entrants (dédoublonnage, exclusion, anti-spam), {lien_formulaire}, mode démo."""
import hashlib
import hmac
import json
import os
import time
from datetime import date, timedelta

import psycopg2
import pytest
from fastapi.testclient import TestClient

import main
import forms_lib as fl
from db import execute, fetchall, fetchone

H = {"x-api-key": "test-key"}
CFG = {"mode": "smtp", "email": "equipe@fitted.example", "from_name": "Fitted", "signature": "L'équipe Fitted", "daily_limit": 40}


@pytest.fixture(autouse=True)
def clean_forms():
    conn = psycopg2.connect(os.environ["DATABASE_URL"]); conn.autocommit = True
    conn.cursor().execute("TRUNCATE forms, form_links, form_submissions, form_hits, suppressions CASCADE")
    conn.close()


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


@pytest.fixture
def pub():
    with TestClient(main.app) as client:      # sans clé admin
        yield client


def brand(**kw):
    data = {**dict(nom="Maison Lune", domaine="maisonlune.example", email_contact="contact@maisonlune.example",
                   prenom_decideur="Camille", telephone="01 00 00 00 01", secteur="mode", status="contacted"), **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def creator(**kw):
    data = {**dict(instagram_handle="lea.test", nom="Léa Test", email="lea@mail.example", status="contacted"), **kw}
    cols = list(data)
    return execute(f"INSERT INTO creators ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def form_of(c, slug):
    return next(f for f in c.get("/api/forms").json()["data"] if f["slug"] == slug)


def token_of(url):
    return url.rsplit("/", 1)[-1]


def old_ticket(slug, seconds=10):
    ts = str(int(time.time()) - seconds)
    return f"{ts}.{hmac.new(fl._secret(), f'form:{slug}:{ts}'.encode(), hashlib.sha256).hexdigest()[:24]}"


HOT = {"objectif": "lancement", "produit": "Collection de lin", "budget": "3-8k", "delai": "mois", "nb_createurs": "3-5",
       "experience": "une_fois", "plateformes": ["instagram", "tiktok"], "role": "dirigeant", "marque": "Maison Lune",
       "contact_nom": "Camille Roux", "email": "camille@maisonlune.example", "telephone": "01 00 00 00 01",
       "site": "https://www.maisonlune.example/", "contact_pref": "visio", "creneau": "mardi matin", "consentement": True}
COLD = {**HOT, "objectif": "notoriete", "produit": "", "budget": "lt1k", "delai": "aucune", "nb_createurs": "1-2",
        "experience": "jamais", "plateformes": ["instagram"], "role": "autre"}


# ───────── Modèles fournis ─────────

def test_seed_idempotent_and_editable(c):
    forms = c.get("/api/forms").json()["data"]
    assert {f["slug"] for f in forms} == {"qualification-marque", "inscription-createur", "brief-campagne"}
    assert len(c.get("/api/forms").json()["data"]) == 3                           # rejouable
    q = form_of(c, "qualification-marque")
    assert q["is_default"] and q["target"] == "brand" and q["public_url"].endswith("/f/public/marques")
    screens = len({x.get("groupe") or x["id"] for x in q["questions"]})
    assert 6 <= screens <= 9                                                       # 9 écrans au plus
    assert form_of(c, "inscription-createur")["is_default"] and not form_of(c, "brief-campagne")["is_default"]
    # Modifiable : la modification reste, le modèle n'est pas réinséré
    questions = q["questions"][:3] + [{"label": "Votre ville ?", "type": "text", "map": "ville"}]
    r = c.patch(f"/api/forms/{q['id']}", json={"questions": questions, "settings": {"seuil": 70, "rendez_vous": "https://rdv.example/x"}})
    assert r.status_code == 200 and r.json()["questions"][-1]["id"] == "votre_ville"
    assert form_of(c, "qualification-marque")["count"] == 4 and form_of(c, "qualification-marque")["settings"]["seuil"] == 70
    # Contrôles de l'éditeur
    assert c.patch(f"/api/forms/{q['id']}", json={"questions": [{"label": "Budget", "type": "email", "map": "montant_estime"}]}).status_code == 400
    assert c.patch(f"/api/forms/{q['id']}", json={"settings": {"rendez_vous": "javascript:alert(1)"}}).status_code == 400
    # Archivé : pas recréé
    assert c.delete(f"/api/forms/{q['id']}").status_code == 204
    assert "qualification-marque" not in {f["slug"] for f in c.get("/api/forms").json()["data"]}
    assert c.get("/api/forms?archived=true").json()["data"][0]["slug"] == "qualification-marque"


# ───────── Lien personnel : pré-remplissage et réponse ─────────

def test_prefill_and_tracking(c, pub):
    b = brand(montant_estime=4500)
    q = form_of(c, "qualification-marque")
    r = c.post(f"/api/forms/{q['id']}/link", json={"kind": "brand", "prospect_id": str(b["id"])})
    assert r.status_code == 201
    tok = token_of(r.json()["url"])
    assert fetchone("SELECT COUNT(*) AS n FROM form_links WHERE token_hash = %s", [fl.sha256(tok)])["n"] == 1
    assert not fetchall("SELECT 1 FROM form_links WHERE token_hash = %s", [tok])          # jamais le jeton en clair
    g = pub.get(f"/api/f/{tok}").json()
    assert g["state"] == "form"
    assert g["prefill"] == {"budget": "3-8k", "marque": "Maison Lune", "contact_nom": "Camille",
                            "email": "contact@maisonlune.example", "telephone": "01 00 00 00 01", "site": "maisonlune.example"}
    assert all("points" not in o for x in g["form"]["questions"] for o in x.get("options", []))     # barème caché
    assert "conservées 3 ans" in g["form"]["rgpd"]["text"]
    assert fetchone("SELECT status FROM form_links")["status"] == "opened"
    pub.post(f"/api/f/{tok}/start")
    assert fetchone("SELECT status FROM form_links")["status"] == "started"
    creator_form = form_of(c, "inscription-createur")
    assert c.post(f"/api/forms/{creator_form['id']}/link", json={"kind": "brand", "prospect_id": str(b["id"])}).status_code == 400


def test_submission_updates_fiche_score_status_task_and_sequences(c, pub):
    b = brand(montant_estime=4500)
    seq = execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('S', 'brand', 'email', '[]') RETURNING id")
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [seq["id"], b["id"]])
    q = form_of(c, "qualification-marque")
    tok = token_of(c.post(f"/api/forms/{q['id']}/link", json={"kind": "brand", "prospect_id": str(b["id"])}).json()["url"])
    # Réponse incomplète : erreur claire, rien n'est enregistré
    r = pub.post(f"/api/f/{tok}", json={"answers": {**HOT, "budget": None}})
    assert r.status_code == 400 and r.json()["detail"]["question"] == "budget"
    r = pub.post(f"/api/f/{tok}", json={"answers": {**HOT, "consentement": False}})
    assert r.status_code == 400 and r.json()["detail"]["question"] == "consentement"
    assert not fetchall("SELECT 1 FROM form_submissions")

    assert pub.post(f"/api/f/{tok}", json={"answers": HOT, "duration_s": 80}).json() == {"ok": True, "state": "done"}
    p = fetchone("SELECT * FROM brands WHERE id = %s", [b["id"]])
    assert p["montant_estime"] == 4500                                     # saisi à la main : conservé
    assert p["signature_prevue"] == date.today() + timedelta(days=15)      # vide : rempli (ce mois-ci)
    assert p["email_decideur"] == "camille@maisonlune.example" and p["nom_decideur"] == "Roux"
    assert p["prenom_decideur"] == "Camille" and p["domaine"] == "maisonlune.example"
    assert p["status"] == "replied"
    sub = fetchone("SELECT * FROM form_submissions")
    assert sub["score"] == 92 and sub["hot"] and sub["source"] == "lien" and sub["duration_s"] == 80
    assert any(a["field"] == "montant_estime" and a["status"] == "conservé" for a in sub["applied"])
    assert fetchone("SELECT status FROM prospect_sequences")["status"] == "replied"      # relances arrêtées
    task = fetchone("SELECT * FROM tasks WHERE brand_id = %s", [b["id"]])
    assert task["title"].startswith("Rappeler sous 24 h : Qualification marque, score 92/100")
    assert "visio" in task["title"] and "mardi matin" in task["title"] and task["due_date"] == date.today()
    acts = [a["body"] for a in fetchall("SELECT body FROM activities WHERE brand_id = %s", [b["id"]])]
    assert any("valeur de la fiche conservée (4 500 €)" in a for a in acts)
    assert any("Statut : Contacté → Répondu" in a for a in acts)
    contact = fetchone("SELECT * FROM contacts WHERE brand_id = %s AND role = 'Fondateur ou dirigeant'", [b["id"]])
    assert contact and contact["email"] == "camille@maisonlune.example"
    assert fetchone("SELECT status FROM form_links")["status"] == "completed"
    # Alerte, fiche, taux
    alerts = c.get("/api/forms/alerts").json()
    assert alerts["count"] == 1 and alerts["data"][0]["name"] == "Maison Lune"
    fiche = c.get(f"/api/forms/prospect/brand/{b['id']}").json()
    assert fiche["submissions"][0]["score"] == 92 and any(i["text"] == "3 000 à 8 000 €" for i in fiche["submissions"][0]["items"])
    assert form_of(c, "qualification-marque")["stats"]["completed"] == 1
    c.post(f"/api/forms/submissions/{alerts['data'][0]['id']}/seen")
    assert c.get("/api/forms/alerts").json()["count"] == 0
    # Déjà répondu
    assert pub.get(f"/api/f/{tok}").json()["state"] == "done"
    assert pub.post(f"/api/f/{tok}", json={"answers": HOT}).status_code == 409
    assert fetchone("SELECT COUNT(*) AS n FROM form_submissions")["n"] == 1


def test_cold_answer_no_task_and_client_keeps_status(c, pub):
    b = brand(nom="Atelier Froid", domaine="froid.example", email_contact="a@froid.example", status="signed")
    q = form_of(c, "qualification-marque")
    tok = token_of(c.post(f"/api/forms/{q['id']}/link", json={"kind": "brand", "prospect_id": str(b["id"])}).json()["url"])
    pub.post(f"/api/f/{tok}", json={"answers": {**COLD, "marque": "Atelier Froid", "site": ""}})
    sub = fetchone("SELECT * FROM form_submissions")
    assert sub["score"] < 60 and not sub["hot"]
    assert not fetchall("SELECT 1 FROM tasks") and fetchone("SELECT status FROM brands")["status"] == "signed"


def test_invalid_and_expired_links(c, pub):
    for tok in ["inconnu", "x" * 32, "a.b", "%3Cscript%3E", "public"]:
        assert pub.get(f"/api/f/{tok}").status_code == 404
    assert pub.post("/api/f/" + "y" * 32, json={"answers": {}}).status_code == 404
    b = brand()
    q = form_of(c, "qualification-marque")
    tok = token_of(c.post(f"/api/forms/{q['id']}/link", json={"kind": "brand", "prospect_id": str(b["id"])}).json()["url"])
    execute("UPDATE form_links SET expires_at = NOW() - interval '1 day'")
    g = pub.get(f"/api/f/{tok}").json()
    assert g["state"] == "expired" and "prefill" not in g and g["public_url"].endswith("/f/public/marques")
    assert pub.post(f"/api/f/{tok}", json={"answers": HOT}).status_code == 410
    assert pub.get("/api/forms").status_code == 401                         # le CRM reste protégé


# ───────── Lien public : leads entrants ─────────

def test_inbound_dedup_creation_and_exclusion(c, pub):
    q = form_of(c, "qualification-marque")
    slug = "marques"
    g = pub.get(f"/api/f/public/{slug}").json()
    assert g["mode"] == "public" and g["prefill"] == {} and g["honeypot"] == "website"
    assert pub.get("/api/f/public/brief-campagne").status_code == 404        # pas de lien public pour le brief
    # 1. Dédoublonnage par email
    b = brand(email_contact="camille@maisonlune.example", status="qualified")
    r = pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": old_ticket(slug)})
    assert r.json()["state"] == "done"
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == 1 and fetchone("SELECT status FROM brands")["status"] == "replied"
    assert fetchone("SELECT brand_id, source, created_new FROM form_submissions") == {"brand_id": b["id"], "source": "public", "created_new": False}
    # 2. Dédoublonnage par domaine (adresse différente, même domaine)
    pub.post(f"/api/f/public/{slug}", json={"answers": {**HOT, "email": "hugo@maisonlune.example", "site": ""}, "ticket": old_ticket(slug)})
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == 1
    # 3. Inconnu : fiche créée, source « formulaire »
    new = {**HOT, "marque": "Studio Brise", "email": "ines@studiobrise.example", "site": "studiobrise.example"}
    pub.post(f"/api/f/public/{slug}", json={"answers": new, "ticket": old_ticket(slug)})
    nb = fetchone("SELECT * FROM brands WHERE nom = 'Studio Brise'")
    assert nb["source"] == "formulaire" and nb["domaine"] == "studiobrise.example" and nb["status"] == "replied"
    assert nb["montant_estime"] == 5500 and fetchone("SELECT 1 FROM tasks WHERE brand_id = %s", [nb["id"]])
    # 4. Liste d'exclusion : réponse gardée et signalée, ni fiche ni tâche
    execute("INSERT INTO suppressions (kind, value, reason) VALUES ('domain', 'exclue.example', 'stop')")
    pub.post(f"/api/f/public/{slug}", json={"answers": {**HOT, "marque": "Exclue", "email": "x@shop.exclue.example", "site": ""},
                                            "ticket": old_ticket(slug)})
    assert not fetchone("SELECT 1 FROM brands WHERE nom = 'Exclue'")
    ex = fetchone("SELECT * FROM form_submissions WHERE excluded IS NOT NULL")
    assert ex and ex["brand_id"] is None and "exclue.example" in ex["excluded"] and not ex["hot"]
    listed = c.get("/api/forms/submissions").json()["data"]
    assert any(s["excluded"] and s["name"] == "Exclue" for s in listed)
    # Créateur entrant : créé par son compte Instagram
    cs = "createurs"
    pub.post(f"/api/f/public/{cs}", json={"ticket": old_ticket(cs), "answers": {
        "instagram": "https://instagram.com/Nina.Flow/", "abonnes": "18 400", "niche": "bienetre", "ville": "Rennes",
        "contenus": ["reels"], "dispo": "maintenant", "nom": "Nina Flow", "email": "nina@mail.example", "consentement": True}})
    cr = fetchone("SELECT * FROM creators WHERE instagram_handle = 'nina.flow'")
    assert cr and cr["followers"] == 18400 and cr["niche"] == "bienetre" and cr["source_tag"] == "formulaire"


def test_inbound_antispam(c, pub):
    form_of(c, "qualification-marque")
    slug = "marques"
    before = fetchone("SELECT COUNT(*) AS n FROM brands")["n"]
    # Champ piège rempli : réponse « ok », rien n'est enregistré
    r = pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": old_ticket(slug), "website": "http://spam.example"})
    assert r.status_code == 200 and not fetchall("SELECT 1 FROM form_submissions")
    # Trop rapide, ou sans ticket valide
    fast = pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": pub.get(f"/api/f/public/{slug}").json()["ticket"]})
    assert fast.status_code == 400 and "trop rapide" in fast.json()["detail"]["message"]
    assert pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": "123.abc"}).status_code == 400
    assert fetchone("SELECT COUNT(*) AS n FROM brands")["n"] == before
    # Limite par adresse IP : 5 envois par heure
    for _ in range(2):
        pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": old_ticket(slug)})
    r = pub.post(f"/api/f/public/{slug}", json={"answers": HOT, "ticket": old_ticket(slug)})
    assert r.status_code == 429
    assert not fetchall("SELECT 1 FROM form_hits WHERE ip_hash LIKE '%testclient%'")       # jamais l'adresse en clair


# ───────── Envoi depuis la fiche, exclusion, {lien_formulaire} ─────────

def test_send_from_fiche_queue_and_redaction(c, pub):
    from outreach import sequences as seqs
    b = brand()
    q = form_of(c, "qualification-marque")
    fiche = c.get(f"/api/forms/prospect/brand/{b['id']}").json()
    assert fiche["form_id"] == q["id"] and fiche["draft"]["body"].startswith("Bonjour Camille,")
    assert "{lien_formulaire}" in fiche["draft"]["body"] and "vous" in fiche["draft"]["body"]
    r = c.post(f"/api/forms/{q['id']}/send", json={"kind": "brand", "prospect_id": str(b["id"]), **fiche["draft"]})
    assert r.status_code == 202
    m = fetchone("SELECT * FROM messages WHERE id = %s", [r.json()["message_id"]])
    assert m["status"] == "queued" and "/f/" in m["body"] and "{lien_formulaire}" not in m["body"]
    mailer = type("M", (), {"sent": [], "send": lambda self, msg, thread_ref=None: (self.sent.append(msg) or
                                                                                   {"external_id": msg["Message-ID"], "thread_ref": "t"})})()
    assert seqs.send_queued(mailer=mailer, cfg=CFG) == 1
    sent_body = mailer.sent[0].get_body(("plain",)).get_content()
    tok = sent_body.split("/f/")[1].split()[0]
    assert pub.get(f"/api/f/{tok}").json()["state"] == "form"                  # le lien envoyé marche
    kept = fetchone("SELECT body FROM messages WHERE id = %s", [m["id"]])["body"]
    assert tok not in kept and "/f/[lien personnel]" in kept                   # copie gardée : jeton masqué
    # Créateur : tutoiement ; exclusion : refus
    cr = creator()
    assert "Salut Léa," in c.get(f"/api/forms/prospect/creator/{cr['id']}").json()["draft"]["body"]
    execute("INSERT INTO suppressions (kind, value, reason) VALUES ('email', 'lea@mail.example', 'stop')")
    fc = form_of(c, "inscription-createur")
    assert c.post(f"/api/forms/{fc['id']}/send", json={"kind": "creator", "prospect_id": str(cr["id"]), "subject": "x", "body": "y"}).status_code == 409
    assert c.post(f"/api/forms/{fc['id']}/link", json={"kind": "creator", "prospect_id": str(cr["id"])}).status_code == 409
    assert c.get(f"/api/forms/prospect/creator/{cr['id']}").json()["excluded"]
    # Formulaire de contact du site : un message à copier, jamais d'envoi automatique
    b2 = brand(nom="Site Contact", domaine="sitecontact.example", email_contact=None, contact_url="https://sitecontact.example/contact")
    assert c.get(f"/api/forms/prospect/brand/{b2['id']}").json()["contact_url"] == "https://sitecontact.example/contact"
    msg = c.post(f"/api/forms/{q['id']}/link?purpose=contact", json={"kind": "brand", "prospect_id": str(b2["id"])}).json()
    assert msg["url"] in msg["message"] and "Site Contact" in msg["message"]
    assert fetchone("SELECT channel FROM form_links WHERE brand_id = %s", [b2["id"]])["channel"] == "contact"


def test_lien_formulaire_variable_in_sequences(c, pub):
    from outreach import sequences as seqs
    from outreach.form_links import redact
    from textutils import render
    c.get("/api/forms")                                                        # modèles fournis
    b = brand()
    p = fetchone("SELECT * FROM brands WHERE id = %s", [b["id"]])
    v = seqs.variables("brand", p)
    assert render("Bonjour {prenom}, rien à voir", v) == "Bonjour Camille, rien à voir"
    assert not fetchall("SELECT 1 FROM form_links")                            # pas de variable : pas de lien
    text = render("2 minutes pour nous dire ce que vous cherchez : {lien_formulaire}", v)
    link = fetchone("SELECT * FROM form_links")
    assert link["channel"] == "sequence" and link["brand_id"] == b["id"] and link["expires_at"] > link["sent_at"]
    tok = text.rsplit("/f/", 1)[1]
    assert fl.sha256(tok) == link["token_hash"] and pub.get(f"/api/f/{tok}").json()["state"] == "form"
    assert redact(text).endswith("/f/[lien personnel]") and redact("https://x.example/f/public/marques").endswith("/marques")
    # Une séquence qui contient la variable : lien créé à l'envoi, jeton masqué dans la copie
    steps = [{"subject": "Votre projet", "body": "Bonjour {prenom},\n\n2 minutes pour nous dire ce que vous cherchez : {lien_formulaire}", "delay_days": 0}]
    s = execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('F', 'brand', 'email', %s) RETURNING id", [json.dumps(steps)])
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], b["id"]])
    mailer = type("M", (), {"sent": [], "send": lambda self, msg, thread_ref=None: (self.sent.append(msg) or
                                                                                   {"external_id": msg["Message-ID"], "thread_ref": "t"})})()
    assert seqs.process_sequences(mailer=mailer, cfg=CFG, pause=(0, 0))["email"] == 1
    body = mailer.sent[0].get_body(("plain",)).get_content()
    sent_tok = body.split("/f/")[1].split()[0]
    assert len(sent_tok) == 32 and pub.get(f"/api/f/{sent_tok}").status_code == 200
    saved = fetchone("SELECT body FROM messages WHERE sequence_id = %s", [s["id"]])["body"]
    assert sent_tok not in saved and "[lien personnel]" in saved
    # Créateur : formulaire par défaut des créateurs
    cr = creator()
    text = render("{lien_formulaire}", seqs.variables("creator", fetchone("SELECT * FROM creators WHERE id = %s", [cr["id"]])))
    assert fetchone("SELECT f.slug FROM form_links l JOIN forms f ON f.id = l.form_id WHERE l.creator_id = %s", [cr["id"]])["slug"] == "inscription-createur"


# ───────── Mode démo ─────────

def test_demo_mode(c, pub):
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).status_code == 200
    forms = c.get("/api/forms", headers=D).json()["data"]
    assert len(forms) == 3 and all(f["stats"]["sent"] > 0 for f in forms)
    subs = c.get("/api/forms/submissions", headers=D).json()["data"]
    assert len(subs) >= 4 and any(s["source"] == "public" and s["created_new"] for s in subs)
    assert c.get("/api/forms/alerts", headers=D).json()["count"] >= 1
    assert not c.get("/api/forms").json()["data"][0]["stats"].get("responses")       # rien dans les vraies données
    g = pub.get("/api/f/demo-formulaire", headers=D).json()
    assert g["state"] == "form" and g["demo"] is True and g["prefill"]
    assert pub.get("/api/f/demo-formulaire").status_code == 404                     # hors démo : lien inconnu
    assert pub.get("/api/f/demo-repondu", headers=D).json()["state"] == "done"
    assert pub.get("/api/f/demo-expire", headers=D).json()["state"] == "expired"
    assert pub.get("/api/f/demo-createur", headers=D).json()["form"]["tutoiement"] is True
    r = pub.post("/api/f/demo-formulaire", headers=D, json={"answers": {**HOT, "marque": g["prefill"]["marque"]}})
    assert r.json()["state"] == "done"
    pubform = pub.get("/api/f/public/marques", headers=D).json()
    assert pubform["form"]["rendez_vous"] and pubform["demo"]
