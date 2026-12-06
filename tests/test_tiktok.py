"""Source TikTok (Apify) : lecture des résultats, filtres, engagement, fusion avec les fiches Instagram, plafond du
jour, créateur sans Instagram dans tout le CRM, bouton TikTok et démo.

Aucun acteur Apify n'est jamais lancé : chaque appel HTTP passe par un httpx.MockTransport qui rejoue des résultats
au format des acteurs clockworks~tiktok-scraper et clockworks~tiktok-profile-scraper."""
import csv
import io
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

import database as db
import keywords as kw
import main
import searches
from database import execute, fetchall, fetchone
from sources import apify as ap
from sources import tiktok as tt

H = {"x-api-key": "test-key"}
NOW = datetime.now(timezone.utc)
DASH = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "dashboard")
ESBUILD = f"{DASH}/node_modules/.bin/esbuild"


@pytest.fixture(autouse=True)
def clean_tiktok():
    execute("TRUNCATE tiktok_checked, apify_usage, suppressions, keyword_runs, contracts, contract_templates CASCADE")
    yield


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


# ───────── Résultats simulés, au format des acteurs ─────────
def author(name, fans=20000, sig="Créatrice mode à Paris, j'adore partager mes tenues", link=None, region="FR",
           private=False, nick=None, videos=150, **extra):
    a = {"id": f"id-{name}", "name": name, "nickName": nick or name.split(".")[0].title(), "profileUrl": f"https://www.tiktok.com/@{name}",
         "verified": False, "privateAccount": private, "signature": sig, "bioLink": link, "fans": fans, "video": videos,
         "following": 120, "heart": 1000, "digg": 10, **extra}
    if region is not None:
        a["region"] = region
    return a


def video(a, play=10000, digg=800, comment=50, share=30, days=2, lang="fr", pinned=False, loc="FR", tag="modefrancaise",
          iso=False):
    created = NOW - timedelta(days=days)
    v = {"id": f"{a['name']}-{days}-{play}", "text": f"Ma tenue du jour #{tag}", "textLanguage": lang,
         "webVideoUrl": f"https://www.tiktok.com/@{a['name']}/video/1", "locationCreated": loc, "isAd": False,
         "authorMeta": a, "playCount": play, "diggCount": digg, "commentCount": comment, "shareCount": share,
         "collectCount": 3, "isPinned": pinned, "hashtags": [{"name": tag}], "searchHashtag": {"name": tag}}
    if iso:
        v["createTimeISO"] = created.strftime("%Y-%m-%dT%H:%M:%S.000Z")
    else:
        v["createTime"] = int(created.timestamp())
    return v


def profile_videos(a, n=6, every=4, **kw_):
    return [video(a, days=1 + i * every, play=10000 + i * 1000, **kw_) for i in range(n)]


class FakeApify:
    """Transport HTTP simulé : répond à run-sync-get-dataset-items selon l'acteur appelé, et note chaque appel."""

    def __init__(self, discovery=(), profiles=None, status=200):
        self.discovery, self.profiles, self.status = list(discovery), profiles or {}, status
        self.calls = []

    def __call__(self, request: httpx.Request):
        body = json.loads(request.content or b"{}")
        self.calls.append({"path": request.url.path, "params": dict(request.url.params), "body": body,
                           "auth": request.headers.get("authorization")})
        assert request.url.path.endswith("/run-sync-get-dataset-items")
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"type": "x", "message": "simulé"}})
        if "tiktok-profile-scraper" in request.url.path:
            out = []
            for h in body["profiles"]:
                out += self.profiles.get(h, [{"error": "Profile not found", "url": f"https://www.tiktok.com/@{h}"}])
            return httpx.Response(201, json=out)
        return httpx.Response(201, json=self.discovery)

    def client(self, token="tok-test"):
        return ap.Apify(token, client=httpx.Client(base_url=ap.BASE_URL, transport=httpx.MockTransport(self)))


def search_row(**extra):
    row = {"target": "creator", "domaine": "mode", "keywords": [], "sources": ["tiktok"], "followers_min": 5000,
           "followers_max": 100000, "max_results": 30, **extra}
    s = execute("INSERT INTO searches (target, domaine, keywords, sources, followers_min, followers_max, max_results, options) "
                "VALUES (%(target)s, %(domaine)s, %(keywords)s, %(sources)s, %(followers_min)s, %(followers_max)s, "
                "%(max_results)s, %(options)s) RETURNING *", {**row, "options": json.dumps(extra.get("options", {}))})
    return s


# ───────── Lecture des résultats ─────────
def test_engagement_mediane_par_vue():
    a = author("lea.mode")
    vids = [video(a, play=1000, digg=90, comment=5, share=5),      # 10 %
            video(a, play=1000, digg=40, comment=5, share=5),      # 5 %
            video(a, play=1000, digg=900, comment=50, share=50),   # 100 % (virale) : la médiane l'ignore
            video(a, play=0, digg=10),                              # sans vues : exclue
            {"authorMeta": a}]                                      # champs absents : ignorée
    assert tt.engagement(vids) == 10.0
    assert tt.engagement([{"playCount": None}]) is None and tt.engagement([]) is None
    st = tt.video_stats([video(a, play=3000, days=1), video(a, play=1000, days=8, iso=True), video(a, play=2000, days=15)])
    assert st["tiktok_avg_views"] == 2000 and st["tiktok_posts_semaine"] == 1.0
    assert (NOW - st["tiktok_last_post_at"]).days == 1 and st["hashtags"] == ["#modefrancaise"]


def test_instagram_et_email_dans_la_bio():
    assert tt.instagram_in_bio("Insta : @Lea.Mode_") == "lea.mode_"
    assert tt.instagram_in_bio("collab 📩 lea@mail.example | IG @lea.ig") == "lea.ig"
    assert tt.instagram_in_bio("", "https://www.instagram.com/lea.link/") == "lea.link"
    assert tt.instagram_in_bio("instagram lover, j'adore insta") is None
    assert tt.instagram_in_bio("https://instagram.com/p/abc") is None
    c, verdict = tt.build_tiktok_creator(author("lea.mode", sig="Mode éthique à Lyon · contact : lea.pro@mail.example · insta @lea.ig"),
                                         profile_videos(author("lea.mode")), 5000, 100000, "mode")
    assert verdict == "ok"
    assert (c["email"], c["instagram_handle"], c["ville"], c["pays"]) == ("lea.pro@mail.example", "lea.ig", "Lyon", "FR")
    assert c["tiktok_url"] == "https://www.tiktok.com/@lea.mode" and c["tiktok_videos"] == 150


def test_filtres_taille_pays_activite():
    a = author("lea.mode")
    vids = profile_videos(a)
    build = lambda au, v=vids, **k: tt.build_tiktok_creator(au, v, 5000, 100000, "mode", **k)[1]
    assert build(a) == "ok"
    assert build(author("petit", fans=800)) == "hors_taille"
    assert build(author("gros", fans=900000)) == "hors_taille"
    assert build(author("prive", private=True)) == "prive"
    assert build({"name": "sanschiffres", "signature": "x"}) == "sans_chiffres"          # champ fans absent
    assert build(a, profile_videos(a, every=1, n=3) and [video(a, days=75), video(a, days=90)]) == "inactif"
    assert build(a, [video(a, days=75)], active_days=90) == "ok"
    assert build(a, [video(a, pinned=True, days=1)]) == "sans_video"                     # épinglée seule : ignorée
    assert build(author("us.girl", region="US", sig="NYC based creator, love fashion")) == "etranger"
    assert build(author("us.girl", region="US", sig="NYC based creator"), pays="all") == "ok"
    # sans région : pays de publication puis langue des légendes
    sans = author("sans.region", region=None, sig="")
    assert build(sans, [video(sans, loc="BE", lang="nl", days=d) for d in (1, 3, 5)]) == "etranger"
    assert build(sans, [video(sans, loc="", lang="fr", days=d) for d in (1, 3, 5)]) == "ok"
    # refus affiché : écarté et mis dans la liste d'opposition TikTok
    assert build(author("non.merci", sig="Pas de collab, merci de ne pas me contacter")).startswith("exclu:")
    assert fetchone("SELECT 1 AS x FROM suppressions WHERE kind = 'tiktok' AND value = 'non.merci'")
    kw.add_suppression("tiktok", "@Bloque.Moi", "manuel")
    assert build(author("bloque.moi")) == "opposition"


# ───────── Recherche complète (HTTP simulé) ─────────
def _setup_search_world():
    ig = db.upsert_creator({"instagram_handle": "lea.ig", "nom": "Léa", "followers": 30000, "engagement_rate": 1.1,
                            "niche": "mode"})[0]
    execute("UPDATE creators SET champs_manuels = ARRAY['nom'] WHERE id = %s", [ig["id"]])
    lea = author("lea.mode", sig="Mode à Paris · insta @lea.ig", link="https://liens.example/lea", nick="Léa TikTok")
    zoe = author("zoe.style", sig="Looks du quotidien, Bordeaux · zoe.collab@mail.example")
    tiny = author("tout.petit", fans=300)
    blocked = author("bloque.tt")
    kw.add_suppression("tiktok", "bloque.tt", "stop")
    discovery = [video(lea), video(lea, days=3), video(zoe), video(tiny), video(blocked),
                 {"error": "Hashtag not found", "url": "x"}]
    profiles = {"lea.mode": profile_videos(lea), "zoe.style": profile_videos(zoe)}
    return ig, FakeApify(discovery, profiles)


def test_recherche_tiktok_fusion_et_nouveaux():
    ig, fake = _setup_search_world()
    s = search_row(options={"pays": "FR", "actif_jours": 60})
    searches.run_creator_search(s, apify=fake.client())
    # deux appels : vidéos des hashtags, puis profils retenus seulement
    assert len(fake.calls) == 2
    first, second = fake.calls
    assert "clockworks~tiktok-scraper" in first["path"] and first["auth"] == "Bearer tok-test"
    assert first["body"]["proxyCountryCode"] == "FR" and first["body"]["resultsPerPage"] == tt.VIDEOS_PER_KEYWORD
    assert 1 <= len(first["body"]["hashtags"]) <= tt.MAX_HASHTAGS
    assert int(first["params"]["maxItems"]) == tt.VIDEOS_PER_KEYWORD * len(first["body"]["hashtags"])
    assert float(first["params"]["maxTotalChargeUsd"]) <= tt.DISCOVERY_BUDGET_USD
    assert sorted(second["body"]["profiles"]) == ["lea.mode", "zoe.style"]       # trop petit et opposé : jamais payés
    assert second["body"]["resultsPerPage"] == tt.VIDEOS_PER_PROFILE and second["body"]["excludePinnedPosts"] is True
    # Léa : sa fiche Instagram gagne les champs TikTok, son nom saisi à la main reste
    row = fetchone("SELECT * FROM creators WHERE id = %s", [ig["id"]])
    assert (row["tiktok_handle"], row["source"], row["nom"]) == ("lea.mode", "instagram", "Léa")
    assert row["tiktok_followers"] == 20000 and row["tiktok_engagement"] > 0 and row["tiktok_avg_views"] > 0
    assert row["liens"] == ["https://liens.example/lea"]
    # Zoé : nouvelle fiche TikTok, sans compte Instagram
    zoe = fetchone("SELECT * FROM creators WHERE tiktok_handle = 'zoe.style'")
    assert zoe["instagram_handle"] is None and zoe["source"] == "tiktok" and zoe["email"] == "zoe.collab@mail.example"
    assert zoe["ville"] == "Bordeaux" and zoe["score"] > 0
    done = fetchone("SELECT * FROM searches WHERE id = %s", [s["id"]])
    d = done["details"]["tiktok"]
    assert done["status"] == "done" and (done["found_count"], done["new_count"]) == (2, 1)
    assert (d["fusionnes"], d["opposition"], d["candidats"]) == (1, 1, 3)
    assert d["resultats_apify"] == 6 + 12 and d["cout_usd"] > 0
    usage = {r["actor"]: r for r in fetchall("SELECT * FROM apify_usage")}
    assert usage[ap.SEARCH_ACTOR]["results"] == 6 and usage[ap.PROFILE_ACTOR]["results"] == 12
    assert fetchone("SELECT COUNT(*) AS n FROM keyword_runs WHERE source = 'tiktok_hashtag'")["n"] >= 1
    # Deuxième passage : comptes déjà analysés, rien de plus n'est payé pour leurs profils (pas de doublon)
    fake2 = FakeApify(fake.discovery, fake.profiles)
    searches.run_creator_search(search_row(), apify=fake2.client())
    assert len(fake2.calls) == 1
    assert fetchone("SELECT COUNT(*) AS n FROM creators")["n"] == 2


def test_fusion_par_email_et_conflit():
    db.upsert_creator({"instagram_handle": "nina.ig", "email": "nina@mail.example", "niche": "mode"})
    other = db.upsert_creator({"instagram_handle": "autre.ig", "tiktok_handle": "autre.tt"})[0]
    a = author("nina.tt", sig="Contact nina@mail.example")
    c, _ = tt.build_tiktok_creator(a, profile_videos(a), 5000, 100000, "mode")
    row, how = tt.save_tiktok_creator(c)
    assert how == "fusionne" and row["instagram_handle"] == "nina.ig" and row["tiktok_handle"] == "nina.tt"
    # Le compte Instagram cité appartient à une fiche qui a déjà un autre TikTok : nouvelle fiche, sans Instagram
    b = author("imposteur.tt", sig="insta @autre.ig")
    c2, _ = tt.build_tiktok_creator(b, profile_videos(b), 5000, 100000, "mode")
    row2, how2 = tt.save_tiktok_creator(c2)
    assert how2 == "nouveau" and row2["instagram_handle"] is None and row2["id"] != other["id"]
    # Même compte TikTok revu : mis à jour, chiffre saisi à la main conservé
    execute("UPDATE creators SET tiktok_followers = 1, champs_manuels = ARRAY['tiktok_followers'] WHERE id = %s", [row2["id"]])
    row3, how3 = tt.save_tiktok_creator({**c2, "tiktok_followers": 99999})
    assert how3 == "mis_a_jour" and row3["id"] == row2["id"] and row3["tiktok_followers"] == 1


def test_instagram_cite_un_tiktok_deja_en_base():
    t = tt.save_tiktok_creator(tt.build_tiktok_creator(author("solo.tt"), profile_videos(author("solo.tt")), 5000, 100000)[0])[0]
    # la recherche Instagram trouve le même créateur (TikTok dans sa bio) : une seule fiche
    row, created = db.upsert_creator({"instagram_handle": "solo.ig", "tiktok_handle": "solo.tt", "followers": 9000})
    assert fetchone("SELECT COUNT(*) AS n FROM creators")["n"] == 1
    assert fetchone("SELECT instagram_handle FROM creators WHERE id = %s", [t["id"]])["instagram_handle"] == "solo.ig"
    # un autre compte Instagram citant ce TikTok ne le vole pas
    db.upsert_creator({"instagram_handle": "copie.ig", "tiktok_handle": "solo.tt"})
    assert fetchone("SELECT tiktok_handle FROM creators WHERE instagram_handle = 'copie.ig'")["tiktok_handle"] is None


# ───────── Coût : plafond du jour et erreurs ─────────
def test_plafond_journalier():
    db.set_setting("tiktok", {"daily_budget_usd": 0.4}, {})
    fake = FakeApify([], {})
    with pytest.raises(ap.BudgetError, match="Plafond TikTok"):
        fake.client().run(ap.SEARCH_ACTOR, {"hashtags": ["mode"]}, max_items=100, budget_usd=0.6)
    assert fake.calls == []                                       # rien n'est parti
    s = search_row()
    searches.run_creator_search(s, apify=fake.client())
    done = fetchone("SELECT status, error FROM searches WHERE id = %s", [s["id"]])
    assert done["status"] == "failed" and "Plafond TikTok" in done["error"]
    # plafond relevé, dépense du jour déjà de 4,40 $ : l'appel des profils est borné par ce qui reste
    db.set_setting("tiktok", {"daily_budget_usd": 5}, {})
    ap.record_usage(ap.SEARCH_ACTOR, 100, 4.4)
    fake2 = FakeApify([], {"x": []})
    fake2.client().run(ap.PROFILE_ACTOR, {"profiles": ["x"]}, max_items=320, budget_usd=1.0)
    p = fake2.calls[0]["params"]
    assert float(p["maxTotalChargeUsd"]) == 0.6 and int(p["maxItems"]) == int(0.6 / 0.003)
    assert ap.remaining_today() == pytest.approx(0.6)


def test_erreurs_apify_lisibles():
    for status, text in ((401, "Jeton Apify refusé"), (402, "Crédit Apify épuisé"), (408, "trop de temps"), (500, "refusé la demande")):
        with pytest.raises(ap.ApifyError, match=text):
            FakeApify(status=status).client().run(ap.SEARCH_ACTOR, {}, max_items=10, budget_usd=0.6)
    with pytest.raises(ap.ApifyError, match="Jeton Apify manquant"):
        ap.Apify("")
    s = search_row(sources=["instagram", "tiktok"])

    from sources.hiker import HikerError

    class DownHiker:
        requests = 0

        def __getattr__(self, name):
            def fail(*a, **k):
                raise HikerError("HikerAPI indisponible")
            return fail
    searches.run_creator_search(s, hiker=DownHiker(), apify=FakeApify(status=401).client())
    done = fetchone("SELECT status, error FROM searches WHERE id = %s", [s["id"]])
    assert done["status"] == "failed"
    assert "Jeton Apify refusé" in done["error"] and "HikerAPI indisponible" in done["error"]


# ───────── Score ─────────
def test_score_tiktok_et_meilleur_des_deux():
    from enrichment.scoring import score_all
    good_tt = dict(tiktok_followers=20000, tiktok_engagement=10, tiktok_avg_views=15000,
                   tiktok_last_post_at=NOW - timedelta(days=3), tiktok_posts_semaine=3)
    execute("INSERT INTO creators (tiktok_handle, source, niche, pays, tiktok_followers, tiktok_engagement, tiktok_avg_views, "
            "tiktok_last_post_at, tiktok_posts_semaine) VALUES ('tt.seul', 'tiktok', 'mode', 'FR', %(tiktok_followers)s, "
            "%(tiktok_engagement)s, %(tiktok_avg_views)s, %(tiktok_last_post_at)s, %(tiktok_posts_semaine)s)", good_tt)
    execute("INSERT INTO creators (instagram_handle, niche, pays, followers, engagement_rate) VALUES ('ig.faible', 'mode', 'FR', 20000, 0.4)")
    execute("INSERT INTO creators (instagram_handle, tiktok_handle, niche, pays, followers, engagement_rate, tiktok_followers, "
            "tiktok_engagement, tiktok_avg_views, tiktok_last_post_at, tiktok_posts_semaine) VALUES ('ig.deux', 'tt.deux', 'mode', 'FR', "
            "20000, 0.4, %(tiktok_followers)s, %(tiktok_engagement)s, %(tiktok_avg_views)s, %(tiktok_last_post_at)s, %(tiktok_posts_semaine)s)", good_tt)
    score_all()
    s = {r["h"]: r for r in fetchall("SELECT COALESCE(instagram_handle, tiktok_handle) AS h, score, status FROM creators")}
    # TikTok : 15 (taille) + 25 (10 % par vue) + 10 (vues ≥ 50 % des abonnés) + 10 (récent) + 5 (rythme) + FR 5 + niche 5
    assert s["tt.seul"]["score"] == 75 and s["tt.seul"]["status"] == "qualified"
    assert s["ig.deux"]["score"] == s["tt.seul"]["score"] > s["ig.faible"]["score"]


# ───────── Créateur sans Instagram dans tout le CRM ─────────
def _tiktok_only():
    return execute("INSERT INTO creators (tiktok_handle, tiktok_url, source, nom, niche, ville, tiktok_followers, "
                   "tiktok_engagement, tiktok_avg_views, status, score) VALUES ('mila.tt', 'https://www.tiktok.com/@mila.tt', "
                   "'tiktok', 'Mila Test', 'mode', 'Paris', 24000, 9.5, 18000, 'qualified', 60) RETURNING *")


def test_createur_tiktok_partout_dans_l_api(c):
    p = _tiktok_only()
    execute("INSERT INTO creators (instagram_handle, niche, followers, status) VALUES ('ig.only', 'mode', 30000, 'qualified')")
    execute("INSERT INTO creators (instagram_handle, tiktok_handle, niche, followers, tiktok_followers) "
            "VALUES ('les.deux', 'les.deux.tt', 'mode', 8000, 50000)")
    brand = execute("INSERT INTO brands (nom, secteur, ville, status) VALUES ('Maison Test', 'mode', 'Paris', 'qualified') RETURNING id")
    # liste et filtre Plateforme
    names = lambda q: sorted(r["instagram_handle"] or r["tiktok_handle"] for r in c.get(f"/api/creators?{q}").json()["data"])
    assert names("plateforme=tiktok") == ["les.deux", "mila.tt"]
    assert names("plateforme=instagram") == ["ig.only", "les.deux"]
    assert names("plateforme=both") == ["les.deux"] and names("plateforme=tiktok_only") == ["mila.tt"]
    assert names("search=mila") == ["mila.tt"]
    assert c.get("/api/creators?sort=followers").json()["data"][0]["tiktok_handle"] == "les.deux.tt"
    assert names("followers_min=20000&followers_max=40000") == ["ig.only", "mila.tt"]
    assert c.get("/api/creators/facets").json()["plateformes"] == {"instagram": 2, "tiktok": 2, "both": 1}
    # fiche
    d = c.get(f"/api/creators/{p['id']}").json()
    assert d["prospect"]["tiktok_handle"] == "mila.tt" and d["exclusion"] is None
    # export CSV
    rows = list(csv.DictReader(io.StringIO(c.get("/api/creators/export?plateforme=tiktok_only").text.lstrip("﻿")), delimiter=";"))
    assert rows[0]["tiktok_handle"] == "mila.tt" and rows[0]["instagram_handle"] == "" and rows[0]["source"] == "tiktok"
    assert rows[0]["tiktok_engagement"] == "9.50"
    # matching : chiffres TikTok, nom « @mila.tt (TikTok) »
    sug = c.get(f"/api/matching/suggest?brand_id={brand['id']}").json()["data"]
    mila = next(x for x in sug if x["id"] == str(p["id"]))
    assert "Engagement TikTok 9,5 %" in mila["match_reasons"] and "Bonne audience vidéo" in mila["match_reasons"]
    assert "@mila.tt (TikTok)" in mila["pitch"]["brand"]["body"] and "24 000 abonnés sur TikTok" in mila["pitch"]["brand"]["body"]
    m = c.post("/api/matching", json={"brand_id": str(brand["id"]), "creator_id": str(p["id"])})
    assert m.status_code == 201
    assert fetchone("SELECT body FROM activities WHERE brand_id = %s AND type = 'match'", [brand["id"]])["body"].startswith(
        "Match proposé avec @mila.tt · TikTok")
    # contrats : compte TikTok et réseau dans les valeurs proposées, titre lisible
    tpls = c.get("/api/contracts/templates").json()["data"]
    charte = next(t for t in tpls if t["kind"] == "createur")
    assert "compte {{createur.reseau}} @{{createur.handle}}" in fetchone("SELECT body FROM contract_templates WHERE id = %s",
                                                                          [charte["id"]])["body"]
    ct = c.post("/api/contracts", json={"template_id": charte["id"], "creator_id": str(p["id"])})
    assert ct.status_code == 201, ct.text
    vals = fetchone("SELECT variables, titre FROM contracts WHERE id = %s", [ct.json()["id"]])
    assert vals["variables"]["createur.handle"] == "mila.tt" and vals["variables"]["createur.reseau"] == "TikTok"
    assert "@mila.tt · TikTok" in vals["titre"]
    assert any(r["creator_handle"] == "mila.tt · TikTok" for r in c.get("/api/contracts").json()["data"])
    assert c.get("/api/contracts?q=mila").json()["total"] == 1
    # séquence DM Instagram : pas éligible (pas de compte Instagram) ; séquence email : éligible s'il a un email
    dm = execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('DM', 'creator', 'instagram_dm', "
                 "'[{\"subject\": \"\", \"body\": \"Salut\", \"delay_days\": 0}]') RETURNING id")
    r = c.post(f"/api/sequences/{dm['id']}/enroll", json={"ids": [str(p["id"])]}).json()
    assert r["sans_contact"] == 1 and r["added"] == 0
    # tâches, messages et conversations : nom « @mila.tt · TikTok »
    execute("INSERT INTO tasks (creator_id, title) VALUES (%s, 'Relancer')", [p["id"]])
    assert c.get("/api/tasks").json()["data"][0]["creator_handle"] == "mila.tt · TikTok"
    conv = c.get(f"/api/conversations/creator/{p['id']}").json()
    assert conv["conversation"]["name"] == "@mila.tt · TikTok"


def test_creation_et_modification_d_un_createur_tiktok(c):
    r = c.post("/api/creators", json={"tiktok_handle": "https://www.tiktok.com/@Nouvelle.TT", "nom": "Nouvelle"})
    assert r.status_code == 201 and r.json()["tiktok_handle"] == "nouvelle.tt" and r.json()["instagram_handle"] is None
    assert r.json()["source"] == "tiktok"
    assert c.post("/api/creators", json={"tiktok_handle": "nouvelle.tt"}).status_code == 409
    assert c.post("/api/creators", json={"nom": "Sans compte"}).status_code == 400
    assert c.post("/api/creators", json={"instagram_handle": "ig.classique"}).status_code == 201
    other = c.post("/api/creators", json={"instagram_handle": "ig.deux", "tiktok_handle": "deux.tt"}).json()
    assert c.patch(f"/api/creators/{other['id']}", json={"tiktok_handle": "@nouvelle.tt"}).status_code == 409
    assert c.patch(f"/api/creators/{r.json()['id']}", json={"tiktok_handle": ""}).status_code == 400   # son seul compte
    ok = c.patch(f"/api/creators/{other['id']}", json={"tiktok_handle": "@deux.bis"}).json()
    assert ok["tiktok_handle"] == "deux.bis" and ok["tiktok_url"] == "https://www.tiktok.com/@deux.bis"
    assert "tiktok_handle" in ok["champs_manuels"] and "tiktok_url" not in ok["champs_manuels"]


def test_bouton_tiktok(c):
    p = _tiktok_only()
    assert c.post(f"/api/creators/{p['id']}/tiktok", json={"action": "opened"}).json() == {"ok": True}
    assert c.post(f"/api/creators/{p['id']}/tiktok", json={"action": "copied"}).json() == {"ok": True}
    r = c.post(f"/api/creators/{p['id']}/tiktok", json={"action": "sent", "text": "Salut Mila !"})
    assert r.json()["status"] == "sent"
    msg = fetchone("SELECT * FROM messages WHERE creator_id = %s", [p["id"]])
    assert (msg["type"], msg["direction"], msg["body"]) == ("tiktok_dm", "outbound", "Salut Mila !")
    assert fetchone("SELECT status FROM creators WHERE id = %s", [p["id"]])["status"] == "contacted"
    acts = [a["body"] for a in fetchall("SELECT body FROM activities WHERE creator_id = %s ORDER BY created_at", [p["id"]])]
    assert "Profil TikTok ouvert" in acts and "Message TikTok copié" in acts
    st = c.get("/api/stats").json()
    assert st["dms_sent"] == 1 and st["tiktok_sent"] == 1 and st["sent_today"] == 0     # hors quota du robot
    tt = next(x for x in st["channels"] if x["channel"] == "tiktok_dm")
    assert (tt["sent"], tt["contacted"], tt["replied"]) == (1, 1, 0)
    execute("UPDATE creators SET status = 'registered' WHERE id = %s", [p["id"]])   # réponse lue dans l'appli
    tt = next(x for x in c.get("/api/stats").json()["channels"] if x["channel"] == "tiktok_dm")
    assert (tt["replied"], tt["positive"], tt["reply_rate"]) == (1, 1, 100.0)
    assert next(x for x in c.get("/api/stats").json()["channels"] if x["channel"] == "email")["sent"] == 0
    conv = c.get("/api/conversations?channel=tiktok_dm").json()
    assert conv["data"][0]["name"] == "@mila.tt · TikTok"
    # brand : pas de route TikTok ; créateur sans TikTok : refus ; exclu : refus
    ig = execute("INSERT INTO creators (instagram_handle) VALUES ('ig.sans.tt') RETURNING id")
    assert c.post(f"/api/creators/{ig['id']}/tiktok", json={"action": "sent"}).status_code == 400
    assert c.post("/api/suppressions", json={"value": "https://www.tiktok.com/@mila.tt"}).json()["kind"] == "tiktok"
    assert c.post(f"/api/creators/{p['id']}/tiktok", json={"action": "sent"}).status_code == 409
    assert c.get(f"/api/creators/{p['id']}").json()["exclusion"]["kind"] == "tiktok"
    # supprimer une fiche avec exclusion : son compte TikTok part dans la liste
    other = execute("INSERT INTO creators (tiktok_handle) VALUES ('a.oublier') RETURNING id")
    c.delete(f"/api/creators/{other['id']}?exclude=true")
    assert kw.suppressed(tiktok="@A.Oublier")


def test_recherche_tiktok_via_l_api(c):
    body = {"target": "creator", "domaine": "mode", "sources": ["tiktok", "instagram", "google_maps"],
            "options": {"pays": "all", "actif_jours": 30}}
    r = c.post("/api/searches", json=body)
    assert r.status_code == 400 and "Apify" in r.json()["detail"]                      # pas de jeton
    db.set_setting("integrations", {}, {"apify_api_token": "tok"})
    r = c.post("/api/searches", json=body).json()
    assert r["sources"] == ["instagram", "tiktok"] and r["options"] == {"pays": "all", "actif_jours": 30}
    assert c.post("/api/searches", json={"target": "creator", "domaine": "mode"}).json()["sources"] == ["instagram"]
    s = c.get("/api/settings").json()
    assert s["integrations"]["apify_api_token"] is True and s["tiktok"]["daily_budget_usd"] == 5.0
    assert c.put("/api/settings/tiktok", json={"daily_budget_usd": 2.5}).json()["daily_budget_usd"] == 2.5
    assert ap.daily_budget() == 2.5


def test_sources_vue_d_ensemble(c):
    _tiktok_only()
    execute("INSERT INTO creators (instagram_handle) VALUES ('ig.x')")
    d = c.get("/api/stats/sources").json()
    tools = {t["tool"]: t["total"] for t in d["tools"]}
    assert tools["tiktok_createurs"] == 1 and tools["instagram_createurs"] == 1
    assert d["labels"]["tiktok_createurs"] == "TikTok · créateurs"


def test_messages_et_accroche_pour_un_createur_tiktok():
    from outreach import sequences as seqs
    p = dict(_tiktok_only())
    v = seqs.variables("creator", p)
    assert v["handle"] == "@mila.tt" and v["abonnes"] == "24 000"
    assert v["accroche"] == "J'ai remarqué que tes vidéos TikTok font beaucoup réagir, avec 9,5 % d'engagement sur tes dernières vidéos"
    assert seqs.accroche("creator", {"tiktok_handle": "x"}, "Mode") == "J'ai découvert ton contenu mode sur TikTok"
    assert db.creator_label(p) == "@mila.tt · TikTok" and db.creator_label({"instagram_handle": "a", "tiktok_handle": "b"}) == "@a"


# ───────── Démo : sans aucun appel réseau ─────────
def test_demo_tiktok_sans_reseau(c, monkeypatch):
    import socket
    import demo

    def no_network(*a, **k):
        raise AssertionError("appel réseau en démo")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", no_network)     # Apify passe par httpx
    monkeypatch.setattr(socket, "create_connection", no_network)
    D = {"x-demo": "1"}
    assert c.post("/api/demo/reset", headers=D).json() == {"ok": True}
    tiktok = c.get("/api/creators?plateforme=tiktok&limit=100", headers=D).json()
    assert tiktok["total"] >= 20
    assert all(r["tiktok_handle"].endswith(".demo") for r in tiktok["data"])
    assert c.get("/api/creators?plateforme=both", headers=D).json()["total"] >= 5    # fiches Instagram liées
    assert c.get("/api/creators?plateforme=tiktok_only", headers=D).json()["total"] >= 10
    assert c.get("/api/conversations?channel=tiktok_dm", headers=D).json()["data"]
    st = c.get("/api/settings", headers=D).json()
    assert st["integrations"]["apify_api_token"] is True and st["tiktok"]["spent_today_usd"] > 0
    s = c.post("/api/searches", headers=D, json={"target": "creator", "domaine": "food", "sources": ["tiktok"]}).json()
    demo.tick()                                                                 # en attente → en cours
    with demo.cursor("demo") as cur:
        cur.execute("UPDATE searches SET started_at = NOW() - interval '10 seconds' WHERE id = %s", [s["id"]])
    demo.tick()                                                                 # en cours → terminée
    with demo.cursor("demo") as cur:
        cur.execute("SELECT status, details FROM searches WHERE id = %s", [s["id"]])
        row = cur.fetchone()
        cur.execute("SELECT COUNT(*) AS n FROM creators WHERE search_id = %s AND source = 'tiktok' "
                    "AND instagram_handle IS NULL AND tiktok_handle LIKE '%%.demo'", [s["id"]])
        n = cur.fetchone()["n"]
    assert row["status"] == "done" and row["details"]["tiktok"]["cout_usd"] > 0 and n > 0
    assert c.get("/api/creators").json()["total"] == 0                          # les vraies données ne voient rien


# ───────── Interface : même libellé et même message que l'API ─────────
def test_front_libelles_et_message_tiktok(tmp_path):
    if not (shutil.which("node") and os.path.exists(ESBUILD)):
        pytest.skip("node ou esbuild indisponible")
    (tmp_path / "probe.mjs").write_text(f"""
import {{ creatorLabel, platformOf, tiktokText, tiktokUrl }} from '{DASH}/src/lib/tiktok.js'
import {{ accroche }} from '{DASH}/src/lib/templates.js'
const p = {{ tiktok_handle: 'mila.tt', nom: 'Mila Test', niche: 'mode', tiktok_engagement: 9.5, tiktok_followers: 24000 }}
console.log(JSON.stringify({{
  label: creatorLabel(p), both: creatorLabel({{ ...p, instagram_handle: 'mila.ig' }}), platform: platformOf(p),
  url: tiktokUrl(p), text: tiktokText(p), hook: accroche('creator', {{ tiktok_handle: 'x' }}, 'Mode'),
}}))
""")
    out = tmp_path / "probe.out.mjs"
    subprocess.run([ESBUILD, str(tmp_path / "probe.mjs"), "--bundle", "--format=esm", "--platform=node", "--loader:.js=jsx",
                    f"--outfile={out}", "--log-level=error"], check=True, cwd=DASH)
    r = json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)
    from outreach import sequences as seqs
    assert r["label"] == db.creator_label({"tiktok_handle": "mila.tt"}) == "@mila.tt · TikTok" and r["both"] == "@mila.ig"
    assert r["platform"] == "tiktok" and r["url"] == "https://www.tiktok.com/@mila.tt"
    assert r["hook"] == seqs.accroche("creator", {"tiktok_handle": "x"}, "Mode")
    assert r["text"].startswith("Salut Mila ! J'ai remarqué que tes vidéos TikTok font beaucoup réagir")
    assert "{" not in r["text"] and len(r["text"].split()) < 60
