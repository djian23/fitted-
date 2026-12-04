"""Mots-clés : signaux, exclusions, liste d'opposition, keyword_runs, reprise à la page suivante, rendement."""
import httpx
import pytest

from database import execute, fetchall, fetchone


@pytest.fixture(autouse=True)
def clean_keywords():
    execute("TRUNCATE keyword_runs, suppressions")
    yield


# ───────── Fonctions pures ─────────

def test_signaux_accents_casse_mots_entiers():
    from keywords import find_signals
    s = find_signals("Bijoux FAITS MAIN en Argent 925 et plaque OR · livraison OFFERTE · #MadeInFrance", "bijoux", "brand")
    assert s[:2] == ["made in France", "livraison offerte"]             # communs d'abord, puis le domaine
    assert {"fait main", "argent 925", "plaqué or"} <= set(s) and len(s) == len(set(s)) <= 6
    assert find_signals("Collaborateur chez Decathlon, pas collabo", "mode") == []      # mots entiers seulement
    assert find_signals("e-shop", "mode", "brand") == find_signals("eshop", "mode", "brand") == ["e-shop"]
    assert find_signals("Pas de collab, merci", "mode", "creator") == []               # un refus n'est pas un signal
    assert find_signals("Media kit sur demande 📩 collab@lea.fr", "mode", "creator") == ["collab", "media kit", "contact en bio"]
    long = "code promo collab partenariat ambassadrice made in france ugc media kit contact pro"
    assert len(find_signals(long, "mode")) == 6
    assert find_signals("", "mode") == [] and find_signals(None, None) == []


def test_exclusions():
    from keywords import exclusion_reason as ex
    assert ex("Pas de collab merci", "mode", "creator") == "refus affiché : pas de collab"
    assert ex("NO DM", "beaute", "creator").startswith("refus affiché")
    assert ex("Grossiste prêt-à-porter Aubervilliers", "mode", "brand") == "revendeur : grossiste"
    assert ex("Déstockage", "mode", "brand") == ex("destockage", "mode", "brand") == "revendeur : déstockage"
    assert ex("Agence de communication à Lyon", "mode", "brand") == "agence : agence de communication"
    assert ex("Agence de communication à Lyon", "b2b", "brand") is None          # le domaine B2B la cherche
    assert ex("Le média de la mode éthique", "mode", "creator").startswith("média")
    assert ex("Media kit sur demande · vu dans les médias", "mode", "creator") is None
    assert ex("Créatrice de contenu lifestyle", "lifestyle", "brand").startswith("pas une marque")
    assert ex("Créatrice de contenu lifestyle", "lifestyle", "creator") is None
    assert ex("Livraison offerte dès 50 €", "mode", "creator").startswith("pas un créateur")
    assert ex("Rachat d'or au meilleur prix", "bijoux", "brand") == "hors cible : rachat d'or"
    assert ex("Rachat d'or au meilleur prix", "mode", "brand") is None          # négatif propre aux bijoux
    assert ex("Trader forex", "finance", "creator").startswith("secteur interdit")
    assert ex("Cartes Pokémon : trading cards", "jouets", "brand") is None
    assert ex("manches puff, robe fluide", "mode", "brand") is None
    # mineurs
    assert ex("15 ans | Lyon", "mode", "creator").startswith("mineur")
    assert ex("j'ai 16 ans et j'adore la mode", "mode", "creator").startswith("mineur")
    assert ex("Coiffeuse depuis 15 ans", "coiffure", "creator") is None
    assert ex("Maman de Léo 👦 4 ans", "famille", "creator") is None
    assert ex("15 ans | Lyon", "mode", "brand") is None
    # grandes chaînes et structures : sur le nom seul
    assert ex("", "mode", "brand", name="SHEIN France") == "grande chaîne : shein"
    assert ex("Disponible chez Sephora", "beaute", "brand", name="Belle Peau") is None
    assert ex("", "velo", "brand", name="Action Vélo") is None
    assert ex("", "mode", "brand", name="SCI DU MOULIN").startswith("structure")


def test_hors_france_seulement_si_clair():
    from keywords import exclusion_reason as ex
    assert ex("Basée à Bruxelles", "mode", "creator") == "hors France : basee a bruxelles"
    assert ex("Créatrice belge", "mode", "creator").startswith("hors France")
    assert ex("🇧🇪", "mode", "creator") == "hors France : drapeau Belgique"
    assert ex("Contact +32 470 12 34 56", "mode", "brand").startswith("hors France")
    assert ex("https://www.boutique.be", "mode", "brand").startswith("hors France")
    # une marque française qui livre ailleurs, ou un compte binational, n'est pas étranger
    assert ex("Livraison en France, Belgique et Suisse 🇧🇪🇨🇭", "mode", "brand") is None
    assert ex("🇫🇷🇲🇦 Paris", "mode", "creator") is None
    assert ex("Lyon · +33 6 12 34 56 78 · www.maisonlune.fr", "mode", "brand") is None


def test_domaines_complets():
    from domains import DOMAINS, preset
    for slug, d in DOMAINS.items():
        assert 8 <= len(d["hashtags"]) <= 12 and 3 <= len(d["ig"]) <= 5 and 3 <= len(d["maps"]) <= 5, slug
        assert 3 <= len(d["ads"]) <= 4 and d["signaux"] and d["negatifs"], slug
    p = preset("mode", ["#lin", "robe en lin"])
    assert p["hashtags"][:2] == ["robeenlin", "lin"] and p["manuels"]["ig"] == ["robe en lin"]
    assert preset("domaine libre")["signaux"] == [] and preset("domaine libre")["manuels"]["hashtags"] == ["domainelibre"]


# ───────── Base de données ─────────

def test_suppressions():
    from keywords import add_suppression, is_suppressed, suppressed, suppressed_handles
    execute("INSERT INTO suppressions (kind, value, reason) VALUES ('email', 'stop@x.fr', 'stop'), "
            "('domain', 'maisonlune.fr', 'refus'), ('instagram', 'lea.style', 'manuel')")
    assert is_suppressed("email", ["Stop@X.fr"]) and not is_suppressed("email", ["autre@x.fr"])
    assert is_suppressed("domain", "https://www.maisonlune.fr/boutique") and is_suppressed("instagram", "@Lea.Style")
    assert suppressed(email="hello@maisonlune.fr") == "domain maisonlune.fr"      # domaine de l'email
    assert suppressed(website="https://maisonlune.fr") and suppressed(instagram="lea.style")
    assert suppressed(email="lea@gmail.com", instagram="autre") is None
    assert suppressed_handles(["lea.style", "hugo"]) == {"lea.style"}
    add_suppression("instagram", "@Nope", "refus"); add_suppression("instagram", "nope", "refus")
    assert fetchone("SELECT COUNT(*) n FROM suppressions WHERE value = 'nope'")["n"] == 1


def _hiker(pages=None, profiles=None, seen=None):
    """HikerAPI simulé : hashtags à 2 pages ; journal des appels dans seen."""
    from sources.hiker import Hiker
    pages = pages or {}
    profiles = profiles or {}

    def handler(request):
        p, q = request.url.path, dict(request.url.params)
        if seen is not None:
            seen.append((p, q.get("name") or q.get("username") or q.get("user_id") or q.get("query"), q.get("page_id") or q.get("page_token")))
        if p == "/g2/hashtag/medias":
            page = q.get("page_id") or "1"
            users, nxt = pages.get((q["name"], page), ([], None))
            return httpx.Response(200, json={"response": {"items": [{"user": u} for u in users]}, "next_page_id": nxt})
        if p == "/v2/user/by/username":
            prof = profiles.get(q["username"])
            return httpx.Response(200, json={"user": {"username": q["username"], **prof}}) if prof else httpx.Response(404, json={})
        if p == "/g2/user/medias":
            return httpx.Response(200, json={"response": {"items": [{"like_count": 500, "comment_count": 20, "caption": {"text": "Look du jour à Paris"}}]}})
        if p == "/gql/user/about":
            return httpx.Response(200, json={"country": "France"})
        if p == "/v2/fbsearch/accounts":
            return httpx.Response(200, json={"users": [{"username": "grossiste.mode"}, {"username": "atelier.lune"}], "page_token": "T2"})
        return httpx.Response(404, json={})
    return Hiker("k", client=httpx.Client(base_url="https://api.hikerapi.com", transport=httpx.MockTransport(handler)), pause=0)


def _search(**kw):
    from test_worker import new_search
    return new_search(**kw)


PROFILES = {
    "lea": dict(pk=1, follower_count=20000, biography="Créatrice mode à Paris 🇫🇷 · collab : lea@mail.fr"),
    "refus": dict(pk=2, follower_count=20000, biography="Mode et voyages · pas de collab"),
    "boutique": dict(pk=3, follower_count=20000, biography="Livraison offerte dès 60 €"),
    "opp": dict(pk=4, follower_count=20000, biography="Mode", public_email="opp@gmail.com"),
    "hugo": dict(pk=5, follower_count=30000, biography="Style homme à Lyon"),
}


def test_creator_search_exclut_avant_de_payer_et_ecrit_keyword_runs():
    import searches
    execute("INSERT INTO suppressions (kind, value) VALUES ('email', 'opp@gmail.com'), ('instagram', 'bloque')")
    pages = {("modefrancaise", "1"): ([{"username": "lea"}, {"username": "grossiste_mode", "full_name": "Grossiste mode"},
                                       {"username": "refus"}, {"username": "bloque"}], "P2"),
             ("modefrancaise", "P2"): ([{"username": "boutique"}, {"username": "opp"}], "P3"),
             ("modefrancaise", "P3"): ([{"username": "hugo"}], "P4")}
    seen = []
    s = _search(keywords=[], max_results=10)
    searches.run_creator_search(s, hiker=_hiker(pages, PROFILES, seen))
    creators = {c["instagram_handle"]: c for c in fetchall("SELECT * FROM creators")}
    assert set(creators) == {"lea", "hugo"}
    assert creators["lea"]["signaux"] == ["collab"] and creators["lea"]["source_keyword"] == "modefrancaise"
    assert creators["hugo"]["signaux"] is None
    # aucun appel profil pour le grossiste (nom) ni le compte en opposition ; aucune publication achetée pour les exclus
    profile_calls = [x[1] for x in seen if x[0] == "/v2/user/by/username"]
    assert "grossiste_mode" not in profile_calls and "bloque" not in profile_calls
    media_calls = {x[1] for x in seen if x[0] == "/g2/user/medias"}
    assert media_calls == {"1", "5"}                     # refus, boutique et opp écartés avant /medias
    # le refus affiché part en liste d'opposition
    assert fetchone("SELECT reason FROM suppressions WHERE kind = 'instagram' AND value = 'refus'")
    verdicts = {r["handle"]: r["verdict"] for r in fetchall("SELECT * FROM instagram_checked")}
    assert verdicts["refus"].startswith("exclu:refus") and verdicts["boutique"].startswith("exclu:pas un créateur")
    assert verdicts["opp"] == "opposition"
    run = fetchone("SELECT * FROM keyword_runs WHERE keyword = 'modefrancaise'")
    assert (run["target"], run["domaine"], run["source"], str(run["search_id"])) == ("creator", "mode", "instagram_hashtag", str(s["id"]))
    assert (run["found"], run["new_count"], run["excluded"], run["next_cursor"]) == (2, 2, 3, "P4")
    # 3 pages + 5 profils (lea, refus, boutique, opp, hugo) + 2 × medias (bios françaises : pas d'appel « pays »)
    assert run["calls"] == 3 + 5 + 2, run
    details = fetchone("SELECT details FROM searches WHERE id = %s", [s["id"]])["details"]["instagram"]
    assert details["exclus"] == 3 and details["opposition"] >= 2


def test_reprise_au_curseur_et_ordre_par_rendement():
    import searches
    from domains import DOMAINS
    from keywords import order_keywords
    tags = DOMAINS["mode"]["hashtags"]
    # page 1 assez fournie pour la recherche (8 candidats pour 1 voulu) : la page 2 reste à lire
    pages = {("modefrancaise", "1"): ([{"username": "lea"}] + [{"username": f"inconnu{i}"} for i in range(7)], "P2"),
             ("modefrancaise", "P2"): ([{"username": "hugo"}], None)}
    seen = []
    searches.run_creator_search(_search(max_results=1), hiker=_hiker(pages, PROFILES, seen))
    assert fetchone("SELECT next_cursor FROM keyword_runs WHERE keyword = 'modefrancaise'")["next_cursor"] == "P2"
    # deuxième passage (recherche récurrente) : on reprend à P2, la page 1 n'est pas repayée
    seen.clear()
    searches.run_creator_search(_search(max_results=1), hiker=_hiker(pages, PROFILES, seen))
    hashtag_calls = [(x[1], x[2]) for x in seen if x[0] == "/g2/hashtag/medias"]
    assert hashtag_calls[0] == ("modefrancaise", "P2") and ("modefrancaise", None) not in hashtag_calls
    assert fetchone("SELECT COUNT(*) n FROM creators")["n"] == 2

    # rendement : rentable > jamais essayé > rien rapporté > pages épuisées ; saisis à la main en tête
    execute("TRUNCATE keyword_runs")
    execute("""INSERT INTO keyword_runs (target, domaine, source, keyword, next_cursor, calls, new_count, ran_at) VALUES
        ('creator', 'mode', 'instagram_hashtag', 'lookdujour', 'X', 10, 1, NOW() - interval '2 days'),
        ('creator', 'mode', 'instagram_hashtag', 'tenuedujour', 'X', 10, 5, NOW() - interval '1 day'),
        ('creator', 'mode', 'instagram_hashtag', 'modefemme', 'X', 10, 0, NOW() - interval '1 day'),
        ('creator', 'mode', 'instagram_hashtag', 'modefrancaise', NULL, 10, 4, NOW() - interval '1 day'),
        ('creator', 'mode', 'instagram_hashtag', 'ootdfrance', 'X', 10, 50, NOW() - interval '40 days'),
        ('creator', 'beaute', 'instagram_hashtag', 'blogueusemode', 'X', 1, 9, NOW())""")
    order = order_keywords("creator", "mode", "instagram_hashtag", tags, manual=["inspirationmode"])
    assert order[:3] == ["inspirationmode", "tenuedujour", "lookdujour"]
    untried = [t for t in tags if t not in ("inspirationmode", "tenuedujour", "lookdujour", "modefemme", "modefrancaise")]
    assert order[3:3 + len(untried)] == untried          # ootdfrance : essayé il y a plus de 30 jours = à réessayer
    assert order[-2:] == ["modefemme", "modefrancaise"]  # rien rapporté, puis toutes les pages déjà vues


def test_brand_sources_signaux_exclusions_opposition(monkeypatch):
    import searches
    from sources import brands as src

    def ext(request):
        host, q = request.url.host, dict(request.url.params)
        if host == "api.outscraper.cloud":
            assert q.get("skip") in (None, "20")
            return httpx.Response(200, json={"status": "Success", "data": [[
                {"name": "Atelier Lune", "site": "https://atelier-lune.fr", "rating": 4.8, "category": "Boutique de vêtements",
                 "description": "Vêtements fabriqués en France en petites séries, nouvelle collection chaque saison"},
                {"name": "Mode Gros", "site": "https://modegros.fr", "rating": 4.5, "description": "Grossiste prêt-à-porter"},
                {"name": "Bye", "site": "https://bye.fr", "rating": 4.5},
            ] * 1 + [{"name": f"Boutique {i}", "site": f"https://b{i}.fr", "rating": 4.0} for i in range(7)]]})
        if host == "graph.facebook.com":
            assert q.get("after") in (None, "C2")
            return httpx.Response(200, json={"data": [{"page_id": "1", "page_name": "SHEIN"}, {"page_id": "2", "page_name": "Belle Maille"}],
                                             "paging": {"cursors": {"after": "C2"}, "next": "https://graph.facebook.com/next"}})
        return httpx.Response(404)
    execute("INSERT INTO suppressions (kind, value) VALUES ('domain', 'bye.fr')")
    client = httpx.Client(transport=httpx.MockTransport(ext))
    s = _search(target="brand", sources=["google_maps", "meta_ads"], ville="Paris", max_results=20, followers_min=None, followers_max=None)
    maps = src.from_google_maps(client, "ok", s, src_preset("mode"), 10)
    # 3 requêtes passent (la 1re ne suffit pas) : le grossiste et la marque en opposition sont écartés à chaque fois
    assert maps["excluded"] == 3 and maps["opposition"] == 3
    lune = fetchone("SELECT * FROM brands WHERE nom = 'Atelier Lune'")
    assert lune["signaux"][:2] == ["made in France", "nouvelle collection"] and "petites séries" in lune["signaux"]
    assert lune["source_keyword"] == "boutique de vêtements, Paris, France"
    assert not fetchone("SELECT 1 x FROM brands WHERE nom IN ('Mode Gros', 'Bye')")
    run = fetchone("SELECT * FROM keyword_runs WHERE source = 'google_maps' AND keyword = 'boutique de vêtements, Paris, France'")
    assert (run["calls"], run["excluded"], run["next_cursor"]) == (10, 1, "20")
    meta = src.from_meta_ads(client, "ok", s, src_preset("mode"), 10)
    assert meta["excluded"] >= 1 and not fetchone("SELECT 1 x FROM brands WHERE nom = 'SHEIN'")
    assert fetchone("SELECT next_cursor FROM keyword_runs WHERE source = 'meta_ads' AND keyword = 'prêt-à-porter'")["next_cursor"] == "C2"
    # second passage : Maps reprend à 20, Meta reprend au curseur
    src.from_google_maps(client, "ok", s, src_preset("mode"), 10)
    src.from_meta_ads(client, "ok", s, src_preset("mode"), 10)


def src_preset(domaine):
    from domains import preset
    return preset(domaine)


def test_brand_instagram_exclut_le_nom_avant_le_profil():
    from sources import brands as src
    seen = []
    profiles = {"atelier.lune": dict(pk=9, follower_count=5000, is_business=True, account_type=2, full_name="Atelier Lune",
                                     biography="Marque française · Code promo LUNE10 · nouvelle collection", city_name="Paris")}
    s = _search(target="brand", sources=["instagram"], followers_min=None, followers_max=None)
    stats = src.from_instagram(_hiker(profiles=profiles, seen=seen), s, src_preset("mode"), 5)
    assert stats["found"] == 1 and stats["excluded"] >= 1
    assert "grossiste.mode" not in [x[1] for x in seen if x[0] == "/v2/user/by/username"]
    b = fetchone("SELECT * FROM brands WHERE instagram_handle = 'atelier.lune'")
    assert b["signaux"] == ["code promo", "nouvelle collection", "marque française"] and b["source_keyword"]
    assert fetchone("SELECT COUNT(*) n FROM keyword_runs WHERE source = 'instagram_search'")["n"] >= 1
    assert fetchone("SELECT next_cursor FROM keyword_runs WHERE source = 'instagram_search' LIMIT 1")["next_cursor"] == "T2"
