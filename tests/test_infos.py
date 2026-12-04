"""Toutes les infos utiles sont bien récupérées : réseaux, téléphone, description, CA, activité…"""
import httpx
from datetime import datetime, timezone
from database import execute, fetchone
from test_worker import make_hiker, new_search

HOME = '''<html><head><meta name="description" content="Maison Sève : vêtements en lin fabriqués en France, en petites séries."></head>
<a href="/pages/contact">Contact</a> <a href="https://www.instagram.com/atelier.seve/">ig</a>
<a href="https://www.tiktok.com/@atelier.seve">tt</a> <a href="https://www.facebook.com/atelierseve">fb</a>
<a href="https://www.facebook.com/sharer/sharer.php?u=x">partager</a>
<script src="https://cdn.shopify.com/x.js"></script></html>'''
CONTACT = '<a href="mailto:bonjour@atelier-seve.com?subject=x">mail</a> <a href="tel:+33 1 84 00 00 01">appeler</a>'

def site(request):
    if request.url.host == "linktr.ee":
        return httpx.Response(200, headers={"content-type": "text/html"}, text='{"url":"mailto:lea.collab@gmail.com"} https://www.youtube.com/@leastyle')
    if request.url.path in ("/", ""):
        return httpx.Response(200, headers={"content-type": "text/html"}, text=HOME)
    return httpx.Response(200, headers={"content-type": "text/html"}, text=CONTACT)

def test_site_complet():
    from enrichment.website import enrich_brands
    execute("INSERT INTO brands (nom, domaine) VALUES ('Sève', 'atelier-seve.com')")
    client = httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True)
    assert enrich_brands(client=client) == 1
    b = fetchone("SELECT * FROM brands")
    assert (b["email_contact"], b["telephone"], b["instagram_handle"], b["tiktok_handle"], b["facebook_url"], b["plateforme"], b["est_ecommerce"]) == \
           ("bonjour@atelier-seve.com", "+33 1 84 00 00 01", "atelier.seve", "atelier.seve", "https://www.facebook.com/atelierseve", "Shopify", True), dict(b)
    assert b["description"].startswith("Maison Sève : vêtements en lin") and b["contact_url"].endswith("/pages/contact")

def test_meta_site_et_nombre_de_pubs():
    from sources import brands as src
    calls = []
    def meta(request):
        q = dict(request.url.params); calls.append(q["fields"])
        if "ad_creative_link_captions" in q["fields"] and q["access_token"] == "vieux":
            return httpx.Response(400, json={"error": {"message": "champ inconnu"}})
        ads = [{"page_id": "77", "page_name": "Bloom Paris", "ad_creative_link_captions": ["BLOOM-PARIS.FR"]},
               {"page_id": "77", "page_name": "Bloom Paris", "ad_creative_link_captions": ["Livraison offerte"]},
               {"page_id": "78", "page_name": "Insta Only", "ad_creative_link_captions": ["instagram.com"]}]
        return httpx.Response(200, json={"data": ads})
    client = httpx.Client(transport=httpx.MockTransport(meta))
    s = new_search(target="brand", sources=["meta_ads"], followers_min=None, followers_max=None)
    stats = src.from_meta_ads(client, "ok", s, {"ads": ["mode"]}, 10)
    assert stats["found"] == 2
    bloom = fetchone("SELECT * FROM brands WHERE nom = 'Bloom Paris'")
    assert (bloom["domaine"], bloom["nb_pubs_meta"], bloom["a_pub_meta"]) == ("bloom-paris.fr", 2, True)
    assert fetchone("SELECT domaine FROM brands WHERE nom = 'Insta Only'")["domaine"] is None
    # un jeton qui refuse le champ supplémentaire : la recherche continue avec l'essentiel
    execute("DELETE FROM brands"); calls.clear()
    assert src.from_meta_ads(client, "vieux", new_search(target="brand", sources=["meta_ads"], followers_min=None, followers_max=None), {"ads": ["mode"]}, 10)["found"] == 2
    assert calls == ["page_id,page_name,ad_creative_link_captions", "page_id,page_name"]

def test_registre_effectif_et_chiffre_affaires():
    from sources import brands as src
    def reg(request):
        return httpx.Response(200, json={"total_pages": 1, "results": [
            {"siren": "123456789", "nom_complet": "MAISON LIN", "activite_principale": "47.71Z", "tranche_effectif_salarie": "11",
             "finances": {"2022": {"ca": 800000, "resultat_net": 1}, "2023": {"ca": 1250000, "resultat_net": 5}},
             "siege": {"libelle_commune": "LYON", "code_postal": "69002", "adresse": "3 RUE DE LA RE 69002 LYON"}, "dirigeants": []},
            {"siren": "987654321", "nom_complet": "PETIT ATELIER", "finances": None, "siege": {}, "dirigeants": []}]})
    s = new_search(target="brand", sources=["registre"], followers_min=None, followers_max=None)
    src.from_registre(httpx.Client(transport=httpx.MockTransport(reg)), s, {"naf": ["47.71Z"]}, 10)
    b = fetchone("SELECT * FROM brands WHERE siren = '123456789'")
    assert (b["effectif"], b["chiffre_affaires"], b["annee_ca"], b["code_postal"]) == ("10 à 19 salariés", 1250000, 2023, "69002")
    assert fetchone("SELECT chiffre_affaires FROM brands WHERE siren = '987654321'")["chiffre_affaires"] is None

def test_activite_createur():
    from sources.creators import activity, profile_links
    day = 86400; t0 = 1_800_000_000
    items = [{"taken_at": t0 - i * 2 * day, "media_type": 2 if i % 2 == 0 else 1, "product_type": "clips" if i % 2 == 0 else "feed",
              "caption": {"text": "Look du jour #ModeFrançaise #ootd" + (" #lin" if i < 2 else "")}} for i in range(8)]
    items.insert(0, {"taken_at": t0 - 400 * day, "timeline_pinned_user_ids": [1], "media_type": 1, "caption": {"text": "#vieux"}})
    a = activity(items)
    assert a["dernier_post_at"] == datetime.fromtimestamp(t0, tz=timezone.utc)
    assert a["posts_par_semaine"] == 3.5 and a["part_reels"] == 50
    assert a["hashtags"][:2] == ["#modefrançaise", "#ootd"] and "#vieux" not in a["hashtags"]
    assert activity([]) == {}
    assert profile_links({"external_url": "https://linktr.ee/lea", "bio_links": [{"url": "https://linktr.ee/lea"}, {"url": "https://tiktok.com/@lea"}]}) == \
           ["https://linktr.ee/lea", "https://tiktok.com/@lea"]

def test_email_dans_le_lien_en_bio():
    from enrichment.profiles import enrich_creator_links
    execute("INSERT INTO creators (instagram_handle, website, liens) VALUES ('lea', 'https://linktr.ee/lea', ARRAY['https://linktr.ee/lea','https://www.tiktok.com/@lea'])")
    execute("INSERT INTO creators (instagram_handle, website, email) VALUES ('deja', 'https://linktr.ee/deja', 'deja@x.fr')")
    execute("INSERT INTO creators (instagram_handle, website) VALUES ('social', 'https://www.tiktok.com/@social')")
    client = httpx.Client(transport=httpx.MockTransport(site), follow_redirects=True)
    assert enrich_creator_links(client=client) == 1
    lea = fetchone("SELECT * FROM creators WHERE instagram_handle = 'lea'")
    assert (lea["email"], lea["youtube_url"]) == ("lea.collab@gmail.com", "https://www.youtube.com/@leastyle") and lea["enriched_at"]
    assert fetchone("SELECT email, enriched_at FROM creators WHERE instagram_handle = 'social'")["enriched_at"] is not None   # essayé une seule fois
    assert enrich_creator_links(client=client) == 0

def test_audience_instagram_des_marques():
    from enrichment.profiles import enrich_brand_instagram
    execute("INSERT INTO brands (nom, domaine, instagram_handle, email_contact) VALUES ('Maison Lune', 'maisonlune.fr', 'maisonlune', 'deja@maisonlune.fr')")
    execute("INSERT INTO brands (nom, instagram_handle) VALUES ('Fantôme', 'compte.inexistant')")
    h = make_hiker()
    assert enrich_brand_instagram(hiker=h) == 1
    b = fetchone("SELECT * FROM brands WHERE nom = 'Maison Lune'")
    assert b["instagram_followers"] and b["email_contact"] == "deja@maisonlune.fr"       # complète sans écraser
    before = h.requests
    assert enrich_brand_instagram(hiker=h) == 0 and h.requests == before                 # personne n'est reconsulté avant 30 jours
