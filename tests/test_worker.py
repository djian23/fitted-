import json, httpx, pytest
from datetime import datetime, timezone
import database as db
from database import execute, fetchall, fetchone

# ───────── textes ─────────
def test_textutils():
    from textutils import clean_emails, web_domain, french_signal, render
    assert clean_emails("contact@maison.fr logo@2x.png x@sentry.io Hello@Shop.com") == ["contact@maison.fr", "hello@shop.com"]
    assert web_domain("https://www.maisonlune.fr/collections") == "maisonlune.fr"
    assert web_domain("linktr.ee/lea") is None and web_domain("https://shop.brand.co.uk/x") == "brand.co.uk"
    assert french_signal("Créatrice de contenu mode à Paris 🇫🇷") > 0
    assert french_signal("NYC based creator. Shop my looks and love the life") < 0
    assert french_signal("") == 0
    assert render("Bonjour {prenom},\nJ'adore {marque} !", {"prenom": "", "marque": "Lune"}) == "Bonjour,\nJ'adore Lune !"

def test_classify():
    from outreach.replies import classify, strip_quoted
    assert classify("Bonjour, merci mais nous ne sommes pas intéressés.") == "negative"
    assert classify("STOP") == "negative"
    assert classify("Merci de ne plus me contacter") == "negative"
    assert classify("Pas pour le moment, on a déjà une agence") == "negative"
    assert classify("Oui ça m'intéresse, vous avez un créneau jeudi ?") == "positive"
    assert classify("Avec plaisir, envoyez-moi vos tarifs") == "positive"
    assert classify("Bonjour, c'est noté.") == "neutral"
    quoted = "Pourquoi pas !\n\nLe lun. 3 déc. 2026 à 10:00, Fitted <a@b.fr> a écrit :\n> pas intéressé ? répondez STOP"
    assert strip_quoted(quoted) == "Pourquoi pas !" and classify(quoted) == "positive"

# ───────── upserts non destructifs ─────────
def test_upsert_brand_keeps_crm_work():
    b, created = db.upsert_brand({"nom": "Lune", "domaine": "lune.fr", "secteur": "mode", "source": "google_maps"})
    assert created
    execute("UPDATE brands SET status='contacted', score=4 WHERE id=%s", [b["id"]])
    b2, created2 = db.upsert_brand({"nom": "LUNE SAS", "domaine": "Lune.fr", "telephone": "0102", "status": "discovered", "score": 0, "a_pub_meta": True})
    assert not created2
    row = fetchone("SELECT * FROM brands WHERE id=%s", [b["id"]])
    assert (row["status"], row["score"], row["nom"], row["telephone"], row["a_pub_meta"]) == ("contacted", 4, "Lune", "0102", True)
    # même nom sans identifiant (Meta Ads) → rattaché, pas dupliqué
    _, c3 = db.upsert_brand({"nom": "lune", "meta_page_id": "99", "a_pub_meta": True})
    assert not c3 and fetchone("SELECT COUNT(*) n FROM brands")["n"] == 1

def test_upsert_creator_refreshes_metrics_only():
    c, created = db.upsert_creator({"instagram_handle": "lea", "followers": 20000, "niche": "mode", "email": "lea@x.fr"})
    assert created
    execute("UPDATE creators SET status='contacted' WHERE id=%s", [c["id"]])
    c2, created2 = db.upsert_creator({"instagram_handle": "lea", "followers": 25000, "niche": "food", "email": None})
    assert not created2
    row = fetchone("SELECT * FROM creators WHERE id=%s", [c["id"]])
    assert (row["followers"], row["niche"], row["email"], row["status"]) == (25000, "mode", "lea@x.fr", "contacted")

def test_scoring():
    from enrichment.scoring import score_all
    execute("INSERT INTO brands (nom, domaine, email_contact, est_ecommerce, instagram_handle, secteur, instagram_followers) VALUES ('A','a.fr','c@a.fr',true,'a','mode',5000)")
    execute("INSERT INTO brands (nom, siren) VALUES ('B','123456789')")
    execute("INSERT INTO brands (nom, domaine, email_contact, est_ecommerce, status) VALUES ('C','c.fr','c@c.fr',true,'contacted')")
    execute("INSERT INTO creators (instagram_handle, engagement_rate, email, pays, avg_views) VALUES ('x', 3.2, 'x@x.fr', 'FR', 9000)")
    execute("INSERT INTO creators (instagram_handle, engagement_rate) VALUES ('y', 0.5)")
    score_all()
    rows = {r["nom"]: (r["score"], r["status"]) for r in fetchall("SELECT nom, score, status FROM brands")}
    # A : email 12 + Instagram 6 + site 5 + e-commerce 12 + audience 12 + domaine 6 = 53
    assert rows == {"A": (53, "qualified"), "B": (0, "discovered"), "C": (29, "contacted")}
    cr = {r["instagram_handle"]: (r["score"], r["status"]) for r in fetchall("SELECT * FROM creators")}
    # x : engagement 16 + vues 10 + email 15 + France 5 = 46 ; y : engagement 0,5 % → 3
    assert cr == {"x": (46, "qualified"), "y": (3, "discovered")}
    # l'avis de l'IA compte pour 40 %
    execute("UPDATE creators SET score_ia = 96 WHERE instagram_handle = 'x'")
    score_all()
    assert fetchone("SELECT score FROM creators WHERE instagram_handle = 'x'")["score"] == round(46 * 0.6 + 96 * 0.4)
    assert score_all() == {"brands": 0, "creators": 0}      # idempotent : ne retouche rien

# ───────── HikerAPI simulé au format de l'OpenAPI 1.8.4 ─────────
PROFILES = {
    "lea.style":  dict(pk=1, follower_count=25000, biography="Créatrice mode à Paris 🇫🇷 collab: lea@mail.fr", is_private=False, full_name="Léa Martin"),
    "big.star":   dict(pk=2, follower_count=900000, biography="Mode", is_private=False),
    "us.girl":    dict(pk=3, follower_count=30000, biography="NYC based. Shop my looks and love the life", is_private=False),
    "hugo.mode":  dict(pk=4, follower_count=15000, biography="", is_private=False, public_email="Hugo@Mail.fr", city_name="Lyon"),
    "prive":      dict(pk=5, follower_count=20000, biography="", is_private=True),
    "maisonlune": dict(pk=10, follower_count=8000, biography="Marque française de prêt-à-porter. Livraison offerte", is_private=False,
                       is_business=True, account_type=2, external_url="https://www.maisonlune.fr/", public_email="hello@maisonlune.fr", city_name="Paris", full_name="Maison Lune"),
    "perso.jean": dict(pk=11, follower_count=5000, biography="vie de papa", is_private=False, is_business=False, account_type=1),
    "linkbrand":  dict(pk=12, follower_count=3000, biography="Bijoux faits main en France", is_private=False, is_business=True, account_type=2, external_url="https://linktr.ee/linkbrand", full_name="Link Brand"),
}
MEDIAS = {
    "1": [{"like_count": 900, "comment_count": 100, "play_count": 12000, "caption": {"text": "Nouveau look avec @maisonlune #collaborationcommerciale"}, "is_paid_partnership": True, "sponsor_tags": [{"sponsor": {"username": "maisonlune"}}]},
          {"like_count": 1100, "comment_count": 100, "caption": {"text": "Ma tenue du jour, je vous montre tout"}}],
    "4": [{"like_count": 300, "comment_count": 15, "caption": None}],
}
def hiker_handler(request: httpx.Request):
    assert request.headers["x-access-key"] == "k"
    p, q = request.url.path, dict(request.url.params)
    if p == "/g2/hashtag/medias":
        users = ["lea.style", "big.star", "us.girl", "hugo.mode", "prive"]
        return httpx.Response(200, json={"response": {"items": [{"user": {"username": u, "is_private": u == "prive"}, "caption": {"text": "x"}} for u in users]}, "next_page_id": None})
    if p == "/v2/fbsearch/accounts":
        return httpx.Response(200, json={"users": [{"username": u} for u in ("maisonlune", "perso.jean", "linkbrand")], "page_token": None})
    if p == "/v2/user/by/username":
        prof = PROFILES.get(q["username"])
        return httpx.Response(200, json={"user": {"username": q["username"], **prof}, "status": "ok"}) if prof else httpx.Response(404, json={})
    if p == "/g2/user/medias":
        return httpx.Response(200, json={"response": {"items": MEDIAS.get(q["user_id"], [])}, "next_page_id": None})
    if p == "/gql/user/about":
        return httpx.Response(200, json={"country": {"3": "United States", "4": "France"}.get(q["id"], "")})
    return httpx.Response(404, json={})

def make_hiker():
    from sources.hiker import Hiker
    return Hiker("k", client=httpx.Client(base_url="https://api.hikerapi.com", transport=httpx.MockTransport(hiker_handler)), pause=0)

def new_search(**kw):
    base = dict(target="creator", domaine="mode", keywords=[], sources=["instagram"], followers_min=10000, followers_max=100000, max_results=10)
    base.update(kw)
    cols = list(base)
    return execute(f"INSERT INTO searches ({', '.join(cols)}, status) VALUES ({', '.join(['%s']*len(cols))}, 'running') RETURNING *", list(base.values()))

def test_creator_search():
    import searches
    s = new_search()
    searches.run_creator_search(s, hiker=make_hiker())
    done = fetchone("SELECT * FROM searches WHERE id=%s", [s["id"]])
    assert (done["status"], done["found_count"], done["new_count"]) == ("done", 2, 2), done
    lea = fetchone("SELECT * FROM creators WHERE instagram_handle='lea.style'")
    assert lea["niche"] == "mode" and lea["email"] == "lea@mail.fr" and lea["pays"] == "FR" and str(lea["search_id"]) == str(s["id"])
    assert float(lea["engagement_rate"]) == 4.4 and lea["avg_views"] == 12000 and lea["partenariats_count"] == 1
    # 78 + 3 : la bio contient « collab », signal repéré par keywords.find_signals (+3 points par signal)
    assert lea["marques_partenaires"] == ["maisonlune"] and lea["score"] == 81 and lea["status"] == "qualified"
    hugo = fetchone("SELECT * FROM creators WHERE instagram_handle='hugo.mode'")
    assert hugo["pays"] == "FR" and hugo["email"] == "hugo@mail.fr" and hugo["ville"] == "Lyon"    # pays confirmé par /gql/user/about
    verdicts = {r["handle"]: r["verdict"] for r in fetchall("SELECT * FROM instagram_checked")}
    assert verdicts == {"big.star": "hors_taille", "us.girl": "etranger"}, verdicts   # 'prive' écarté sans appel
    # relance : rien n'est revérifié (0 appel profil), rien n'est dupliqué
    h = make_hiker(); s2 = new_search()
    searches.run_creator_search(s2, hiker=h)
    d2 = fetchone("SELECT * FROM searches WHERE id=%s", [s2["id"]])
    assert d2["checked_count"] == 0 and fetchone("SELECT COUNT(*) n FROM creators")["n"] == 2

def test_creator_search_bad_key():
    from sources.hiker import Hiker, HikerError
    h = Hiker("bad", client=httpx.Client(base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(401))), pause=0)
    with pytest.raises(HikerError, match="refusée"):
        h.hashtag_medias("mode")
    h = Hiker("k", client=httpx.Client(base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(402))), pause=0)
    with pytest.raises(HikerError, match="Crédit"):
        h.user("x")

def ext_handler(request: httpx.Request):
    host, q = request.url.host, dict(request.url.params)
    if host == "api.outscraper.cloud":
        assert request.headers["X-API-KEY"] == "ok" and q["async"] == "false"
        return httpx.Response(200, json={"id": "1", "status": "Success", "data": [[
            {"name": "Atelier Sève", "site": "https://atelier-seve.com/?utm=1", "phone": "+33 1 02", "city": "Paris", "rating": 4.6, "business_status": "OPERATIONAL"},
            {"name": "Sans site", "site": None, "rating": 4.9},
            {"name": "Mal noté", "site": "https://bof.fr", "rating": 2.1},
            {"name": "Fermé", "site": "https://ferme.fr", "rating": 4.5, "business_status": "CLOSED_PERMANENTLY"}]]})
    if host == "graph.facebook.com":
        if q["access_token"] != "ok":
            return httpx.Response(400, json={"error": {"message": "Error validating access token: Session has expired"}})
        return httpx.Response(200, json={"data": [{"page_id": "77", "page_name": "Bloom Paris"}, {"page_id": "77", "page_name": "Bloom Paris"}, {"page_id": "78", "page_name": "Maison Lune"}]})
    if host == "recherche-entreprises.api.gouv.fr":
        assert q["activite_principale"].startswith("47.71Z") and q["nature_juridique"] and q["per_page"] == "25" and q["departement"] == "75"
        return httpx.Response(200, json={"total_pages": 1, "results": [
            {"siren": "413151739", "nom_complet": "LA HALLE", "activite_principale": "47.71Z", "date_creation": "1997-01-01",
             "siege": {"libelle_commune": "PARIS", "nom_commercial": None, "liste_enseignes": None},
             "dirigeants": [{"denomination": "VIVARTE", "type_dirigeant": "personne morale"},
                            {"nom": "DURAND", "prenoms": "CAMILLE MARIE", "type_dirigeant": "personne physique"}]}]})
    if host in ("atelier-seve.com", "www.atelier-seve.com"):
        if request.url.path == "/":
            return httpx.Response(200, headers={"content-type": "text/html"}, text='<a href="/pages/contact">Contact</a> <a href="https://instagram.com/atelier.seve">ig</a> <script src="https://cdn.shopify.com/x.js"></script>')
        return httpx.Response(200, headers={"content-type": "text/html"}, text='<a href="mailto:bonjour@atelier-seve.com?subject=x">mail</a> img@2x.png')
    return httpx.Response(404)

def test_brand_search_all_sources(monkeypatch):
    import searches
    from enrichment import website
    client = httpx.Client(transport=httpx.MockTransport(ext_handler), follow_redirects=True)
    monkeypatch.setattr(website, "make_client", lambda: client)
    monkeypatch.setattr(searches, "get_key", lambda k: "ok")
    s = new_search(target="brand", sources=["instagram", "google_maps", "meta_ads", "registre"], ville="Paris", max_results=40, followers_min=None, followers_max=None)
    searches.run_brand_search(s, hiker=make_hiker(), client=client)
    done = fetchone("SELECT * FROM searches WHERE id=%s", [s["id"]])
    assert done["status"] == "done" and done["error"] is None, done
    brands = {b["nom"]: b for b in fetchall("SELECT * FROM brands")}
    assert set(brands) == {"Maison Lune", "Link Brand", "Atelier Sève", "Bloom Paris", "La Halle"}, set(brands)
    ml = brands["Maison Lune"]          # Instagram + rattachement de la pub Meta par le nom
    assert (ml["domaine"], ml["email_contact"], ml["instagram_handle"], ml["a_pub_meta"], ml["source"], ml["secteur"]) == \
           ("maisonlune.fr", "hello@maisonlune.fr", "maisonlune", True, "instagram", "mode")
    assert brands["Link Brand"]["domaine"] is None                       # linktr.ee n'est pas un site de marque
    sv = brands["Atelier Sève"]          # Google Maps + site analysé (page contact, shopify, instagram)
    assert (sv["domaine"], sv["email_contact"], sv["instagram_handle"], sv["est_ecommerce"]) == ("atelier-seve.com", "bonjour@atelier-seve.com", "atelier.seve", True)
    assert sv["enriched_at"] is not None and sv["score"] == 52 and sv["status"] == "qualified"
    lh = brands["La Halle"]
    assert (lh["siren"], lh["prenom_decideur"], lh["nom_decideur"], lh["ville"], lh["code_naf"]) == ("413151739", "Camille", "Durand", "Paris", "47.71Z")
    assert done["details"]["google_maps"]["found"] == 1 and done["details"]["meta_ads"]["found"] == 1 and done["new_count"] == 5

def test_brand_search_missing_keys_reports_per_source(monkeypatch):
    import searches
    client = httpx.Client(transport=httpx.MockTransport(ext_handler))
    monkeypatch.setattr(searches, "get_key", lambda k: "" if k == "outscraper_api_key" else "expired")
    monkeypatch.setattr(searches, "enrich_brands", lambda **kw: 0)
    s = new_search(target="brand", sources=["google_maps", "meta_ads", "registre"], ville="Paris", followers_min=None, followers_max=None)
    searches.run_brand_search(s, client=client)
    done = fetchone("SELECT * FROM searches WHERE id=%s", [s["id"]])
    assert done["status"] == "done" and done["found_count"] == 1
    assert "Google Maps : Clé Outscraper manquante" in done["error"] and "Session has expired" in done["error"]

def test_run_pending_failure_is_reported(monkeypatch):
    import searches
    monkeypatch.setattr(searches, "get_key", lambda k: "")
    execute("INSERT INTO searches (target, domaine, sources) VALUES ('creator', 'mode', '{instagram}')")
    assert searches.run_pending() == 1
    row = fetchone("SELECT * FROM searches")
    assert row["status"] == "failed" and "Clé HikerAPI manquante" in row["error"]
