import pytest
from fastapi.testclient import TestClient
import main
from db import execute, fetchone, fetchall, get_setting

H = {"x-api-key": "test-key"}

@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client

def seed():
    ids = {}
    for nom, sect, status, score, email, ville, src in [
        ("Maison Lune", "mode", "qualified", 4, "hello@lune.fr", "Paris", "instagram"), ("Bloom", "beaute", "discovered", 1, None, "Lyon", "google_maps"),
        ("Kaia", "mode", "signed", 5, "k@kaia.fr", "Paris", "google_maps"), ("Zed", "mode", "contacted", 3, "z@zed.fr", None, "registre")]:
        ids[nom] = execute("INSERT INTO brands (nom, domaine, secteur, status, score, email_contact, ville, source, instagram_handle, a_pub_meta) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id",
                           [nom, nom.lower().replace(" ", "") + ".fr", sect, status, score, email, ville, src, nom.lower().replace(" ", ""), nom == "Maison Lune"])["id"]
    for h, niche, f, eng, status, ville, partners in [("lea.style", "mode", 25000, 4.4, "qualified", "Paris", ["maisonlune"]), ("tom.food", "food", 60000, 1.2, "discovered", None, []),
                                                       ("ines.mode", "mode", 8000, 2.0, "registered", "Lyon", [])]:
        ids[h] = execute("INSERT INTO creators (instagram_handle, nom, niche, followers, engagement_rate, status, ville, email, instagram_pk, partenariats_count, marques_partenaires, avg_views, score) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'1',%s,%s,9000,3) RETURNING id",
                         [h, h.split(".")[0].title(), niche, f, eng, status, ville, h + "@mail.fr", len(partners), partners])["id"]
    return ids

def test_auth(c):
    assert TestClient(main.app).get("/api/stats").status_code == 401
    assert TestClient(main.app).get("/api/brands", headers={"x-api-key": "faux"}).status_code == 401
    assert c.get("/health").status_code == 200 and c.get("/api/stats").status_code == 200

def test_prospects_filters_sort_scope(c):
    ids = seed()
    r = c.get("/api/brands").json(); assert r["total"] == 4 and r["data"][0]["nom"] == "Kaia"
    assert [b["nom"] for b in c.get("/api/brands?scope=prospects&sort=nom").json()["data"]] == ["Bloom", "Maison Lune", "Zed"]
    assert [b["nom"] for b in c.get("/api/brands?scope=clients").json()["data"]] == ["Kaia"]
    assert c.get("/api/brands?domaine=mode&scope=prospects").json()["total"] == 2
    assert c.get("/api/brands?has_email=true&scope=prospects").json()["total"] == 2
    assert c.get("/api/brands?search=lyon").json()["total"] == 1 and c.get("/api/brands?source=registre").json()["total"] == 1
    assert c.get("/api/brands?sort=domaine").json()["data"][0]["secteur"] == "beaute"
    f = c.get("/api/brands/facets?scope=prospects").json(); assert f["total"] == 3 and {d["value"]: d["count"] for d in f["domaines"]} == {"mode": 2, "beaute": 1}
    assert [x["instagram_handle"] for x in c.get("/api/creators?sort=followers").json()["data"]] == ["tom.food", "lea.style", "ines.mode"]
    assert c.get("/api/creators?followers_min=5000&followers_max=30000&scope=prospects").json()["total"] == 1
    assert c.get("/api/creators?scope=clients").json()["data"][0]["instagram_handle"] == "ines.mode"
    assert c.get("/api/creators?sort=engagement").json()["data"][0]["instagram_handle"] == "lea.style"
    csv = c.get("/api/brands/export?domaine=mode"); assert csv.status_code == 200 and "Maison Lune;mode" in csv.text and csv.text.count("\n") == 4

def test_prospect_crud_and_crm(c):
    ids = seed(); lune = ids["Maison Lune"]
    r = c.post("/api/brands", json={"nom": "Nouvelle", "domaine": "https://www.Nouvelle.fr/shop", "secteur": "mode", "email_contact": "a@nouvelle.fr"})
    assert r.status_code == 201 and r.json()["domaine"] == "nouvelle.fr" and r.json()["source"] == "manuel"
    assert c.post("/api/brands", json={"nom": "Doublon", "domaine": "nouvelle.fr"}).status_code == 409
    assert c.post("/api/brands", json={"domaine": "x.fr"}).status_code == 400
    assert c.post("/api/creators", json={"instagram_handle": "@Nina_Plantes", "followers": "12000", "niche": "maison"}).json()["instagram_handle"] == "nina_plantes"
    assert c.post("/api/creators", json={"instagram_handle": "pas valide !"}).status_code == 400
    # inscription à une séquence puis passage en RDV → relances arrêtées, journal tenu
    seq = c.post("/api/sequences", json={"nom": "Marques mode", "canal": "email", "target_type": "brand", "steps": [{"subject": "Bonjour {marque}", "body": "x", "delay_days": 0}]}).json()
    e = c.post(f"/api/sequences/{seq['id']}/enroll", json={"ids": [str(lune), str(ids["Bloom"]), str(ids["Kaia"])]}).json()
    assert e == {"added": 1, "deja_inscrits": 0, "sans_contact": 1, "fermes": 1}
    assert c.post(f"/api/sequences/{seq['id']}/enroll", json={"ids": [str(lune)]}).json()["deja_inscrits"] == 1
    assert c.get("/api/brands?search=lune").json()["data"][0]["in_sequence"] is True
    p = c.patch(f"/api/brands/{lune}", json={"status": "meeting", "telephone": " 0102 ", "prenom_decideur": "Camille", "score": 99}).json()
    assert (p["status"], p["telephone"], p["prenom_decideur"], p["score"]) == ("meeting", "0102", "Camille", 4)
    assert c.patch(f"/api/brands/{lune}", json={"status": "nimporte"}).status_code == 400
    assert c.patch(f"/api/brands/{lune}", json={"domaine": "kaia.fr"}).status_code == 409
    c.post(f"/api/brands/{lune}/notes", json={"body": "Appel prévu jeudi"})
    assert c.post(f"/api/brands/{lune}/email", json={"subject": "Suite", "body": "Bonjour"}).status_code == 202
    assert c.post(f"/api/brands/{ids['Bloom']}/email", json={"subject": "x", "body": "y"}).status_code == 400
    t = c.post("/api/tasks", json={"kind": "brand", "prospect_id": str(lune), "title": "Rappeler Camille", "due_date": "2026-12-10"}).json()
    d = c.get(f"/api/brands/{lune}").json()
    assert d["sequences"][0]["status"] == "stopped" and d["tasks"][0]["title"] == "Rappeler Camille"
    kinds = [(x["kind"], x["type"], x["body"]) for x in d["timeline"]]
    assert ("activity", "note", "Appel prévu jeudi") in kinds and ("activity", "status", "Statut : Qualifié → RDV") in kinds
    assert ("message", "email", "Bonjour") in kinds and any("Ajouté à la séquence « Marques mode »" in k[2] for k in kinds)
    assert c.get("/api/tasks").json()["data"][0]["brand_nom"] == "Maison Lune"
    assert c.patch(f"/api/tasks/{t['id']}", json={"done": True}).json()["done_at"] and c.get("/api/tasks").json()["data"] == []
    assert c.post("/api/brands/bulk", json={"ids": [str(ids["Bloom"]), str(ids["Zed"])], "status": "lost"}).json() == {"updated": 2}
    assert c.delete(f"/api/brands/{ids['Bloom']}").status_code == 204 and c.get(f"/api/brands/{ids['Bloom']}").status_code == 404
    assert c.get("/api/brands/pas-un-uuid").status_code == 422

def test_sequences_rules(c):
    bad = {"nom": "x", "canal": "instagram_dm", "target_type": "brand", "steps": [{"body": "x"}]}
    assert c.post("/api/sequences", json=bad).status_code == 400
    assert c.post("/api/sequences", json={**bad, "canal": "email", "steps": [{"body": "sans objet"}]}).status_code == 400
    s = c.post("/api/sequences", json={"nom": "DM mode", "canal": "instagram_dm", "target_type": "creator", "steps": [{"body": "Salut"}], "auto_enroll": True, "auto_domaine": "mode"}).json()
    assert s["auto_enroll"] and s["auto_domaine"] == "mode"
    assert c.patch(f"/api/sequences/{s['id']}", json={"active": False}).json()["active"] is False
    row = c.get("/api/sequences").json()["data"][0]; assert row["enrolled_count"] == 0 and row["sent_count"] == 0
    assert c.delete(f"/api/sequences/{s['id']}").status_code == 204

def test_searches(c):
    r = c.post("/api/searches", json={"target": "creator", "domaine": "Beauté", "keywords": ["#skincare ", ""], "max_results": 20})
    assert r.status_code == 201; s = r.json()
    assert (s["domaine"], s["keywords"], s["followers_min"], s["followers_max"], s["sources"], s["status"]) == ("beaute", ["#skincare"], 5000, 100000, ["instagram"], "pending")
    b = c.post("/api/searches", json={"target": "brand", "domaine": "mode", "sources": ["google_maps", "pirate"], "ville": " Paris "}).json()
    assert b["sources"] == ["google_maps"] and b["ville"] == "Paris" and b["followers_min"] is None
    assert c.post("/api/searches", json={"target": "creator", "domaine": "mode", "followers_min": 9, "followers_max": 5}).status_code == 400
    assert c.post(f"/api/searches/{s['id']}/rerun").status_code == 409
    execute("UPDATE searches SET status='done'"); assert c.post(f"/api/searches/{s['id']}/rerun").json()["status"] == "pending"
    assert c.patch(f"/api/searches/{s['id']}", json={"recurrente": True}).json()["recurrente"] is True
    assert len(c.get("/api/searches").json()["data"]) == 2

def test_matching_and_pitch(c):
    ids = seed()
    r = c.get(f"/api/matching/suggest?brand_id={ids['Maison Lune']}").json()
    assert [x["instagram_handle"] for x in r["data"]] == ["lea.style", "ines.mode"]           # même domaine uniquement, meilleur d'abord
    top = r["data"][0]
    assert top["match_score"] == 100 and "Même ville (Paris)" in top["match_reasons"] and "A déjà cité la marque" in top["match_reasons"]
    pb, pc = top["pitch"]["brand"], top["pitch"]["creator"]
    assert pb["subject"] == "Un profil mode pour Maison Lune" and "@lea.style" in pb["body"] and "25 000 abonnés" in pb["body"] and "4,4 % d'engagement" in pb["body"]
    assert "basé à Paris, comme vous" in pb["body"] and "Salut Lea," in pc["body"] and "La marque investit déjà en publicité" in pc["body"] and "maisonlune.fr" in pc["body"]
    assert c.get(f"/api/matching/suggest?creator_id={ids['lea.style']}").json()["data"][0]["nom"] == "Maison Lune"
    assert c.get("/api/matching/suggest").status_code == 400
    m = c.post("/api/matching", json={"brand_id": str(ids["Maison Lune"]), "creator_id": str(ids["lea.style"])})
    assert m.status_code == 201 and m.json()["score"] == top["match_score"]
    assert c.post("/api/matching", json={"brand_id": str(ids["Maison Lune"]), "creator_id": str(ids["lea.style"])}).status_code == 409
    assert c.patch(f"/api/matching/{m.json()['id']}", json={"status": "accepted", "note": "ok"}).json()["status"] == "accepted"
    lst = c.get("/api/matching").json()["data"][0]
    assert lst["brand"]["nom"] == "Maison Lune" and lst["creator"]["instagram_handle"] == "lea.style" and lst["pitch"]["brand"]["body"]
    assert c.get(f"/api/matching/suggest?brand_id={ids['Maison Lune']}").json()["data"][0]["match_status"] == "accepted"

def test_stats_returns(c):
    ids = seed(); lune, zed = ids["Maison Lune"], ids["Zed"]
    seq = execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('S','brand','email','[]') RETURNING id")["id"]
    for bid, status in [(lune, "sent"), (lune, "sent"), (zed, "sent"), (ids["Kaia"], "bounced"), (ids["Bloom"], "queued")]:
        execute("INSERT INTO messages (type, direction, status, brand_id, sequence_id, body, sent_at) VALUES ('email','outbound',%s,%s,%s,'x',NOW())", [status, bid, seq])
    execute("INSERT INTO messages (type, direction, status, brand_id, sequence_id, body, sentiment, created_at) VALUES ('email','inbound','received',%s,%s,'non','negative',NOW() - interval '1 hour')", [lune, seq])
    m = execute("INSERT INTO messages (type, direction, status, brand_id, sequence_id, body, sentiment) VALUES ('email','inbound','received',%s,%s,'oui','positive') RETURNING id", [lune, seq])
    execute("INSERT INTO messages (type, direction, status, brand_id, body, sentiment) VALUES ('email','inbound','received',%s,'absent','auto')", [zed])
    s = c.get("/api/stats?days=30").json(); e = s["email"]
    assert (e["sent"], e["contacted"], e["bounced"], e["replied"], e["positive"], e["negative"]) == (4, 3, 1, 1, 1, 0), e      # dernière réponse de Lune = positive
    assert e["reply_rate"] == 33.3 and e["positive_rate"] == 33.3 and e["bounce_rate"] == 25.0
    assert s["by_sequence"][0]["nom"] == "S" and s["by_sequence"][0]["positive"] == 1 and len(s["activity"]) == 14 and s["activity"][-1]["sent"] == 4
    assert {d["domaine"]: (d["brands"], d["creators"]) for d in s["by_domain"]} == {"mode": (3, 2), "beaute": (1, 0), "food": (0, 1)}
    assert s["brands"]["total"] == 4 and s["brands"]["won"] == 1 and s["creators"]["won"] == 1
    # par canal : LinkedIn compté à part de l'email, et dans le bilan de la séquence (tous canaux)
    execute("INSERT INTO messages (type, direction, status, brand_id, sequence_id, body, sent_at) VALUES ('linkedin','outbound','sent',%s,%s,'x',NOW())", [ids["Bloom"], seq])
    execute("INSERT INTO messages (type, direction, status, brand_id, body, sentiment) VALUES ('linkedin','inbound','received',%s,'ok','positive')", [ids["Bloom"]])
    s = c.get("/api/stats?days=30").json(); ch = {x["channel"]: x for x in s["channels"]}
    assert list(ch) == ["email", "linkedin", "instagram_dm", "tiktok_dm", "whatsapp"] and ch["email"]["sent"] == 4
    assert (ch["linkedin"]["sent"], ch["linkedin"]["replied"], ch["linkedin"]["reply_rate"]) == (1, 1, 100.0) and ch["whatsapp"]["sent"] == 0
    assert s["by_sequence"][0]["sent"] == 5 and s["email"]["sent"] == 4
    # correction manuelle du classement → le statut suit
    assert c.patch(f"/api/messages/{m['id']}", json={"sentiment": "negative"}).status_code == 200
    assert fetchone("SELECT status FROM brands WHERE id=%s", [lune])["status"] == "lost"
    assert c.get("/api/messages?direction=inbound&sentiment=negative").json()["total"] == 2
    assert c.get("/api/messages?direction=inbound").json()["data"][0]["brand_nom"]
    src = c.get("/api/stats/sources?days=7").json()
    tools = {t["tool"]: t for t in src["tools"]}
    assert len(src["daily"]) == 7 and src["daily"][-1]["total"] == 7 and src["daily"][-1]["google_maps"] == 2 and src["daily"][-1]["instagram_createurs"] == 3
    assert tools["google_maps"]["today"] == 2 and tools["google_maps"]["with_email"] == 1 and tools["instagram_createurs"]["label"] == "Instagram · créateurs"
    assert src["global"]["total"] == 7 and src["global"]["today"] == 7

def test_settings(c, monkeypatch):
    from routers import settings as st
    s = c.get("/api/settings").json()
    assert s["secrets_ready"] and not s["mail"]["connected"] and s["worker"]["online"] is False and s["integrations"]["hiker_api_key"] is False
    assert s["google"]["redirect_uri"].endswith("/oauth/google/callback")
    c.put("/api/settings/integrations", json={"hiker_api_key": " hk-123 ", "inconnu": "x"})
    assert c.get("/api/settings").json()["integrations"]["hiker_api_key"] is True and get_setting("integrations")[1] == {"hiker_api_key": "hk-123"}
    assert "hk-123" not in c.get("/api/settings").text
    # SMTP : refus si le test échoue, enregistrement chiffré sinon
    monkeypatch.setattr(st, "test_smtp", lambda *a: st.SMTP_BLOCKED)
    body = {"email": "hello@gofitted.fr", "password": "app-pw", "smtp_host": "smtp.gmail.com", "smtp_port": 587, "imap_host": "imap.gmail.com"}
    r = c.put("/api/settings/mail/smtp", json=body); assert r.status_code == 400 and "Railway bloque" in r.json()["detail"]
    monkeypatch.setattr(st, "test_smtp", lambda *a: None); monkeypatch.setattr(st, "test_imap", lambda *a: None)
    assert c.put("/api/settings/mail/smtp", json=body).status_code == 200
    c.put("/api/settings/mail/prefs", json={"from_name": "David de Fitted", "signature": "David", "daily_limit": 25})
    m = c.get("/api/settings").json()["mail"]
    assert m["connected"] and m["mode"] == "smtp" and m["from_name"] == "David de Fitted" and m["daily_limit"] == 25 and "app-pw" not in str(m)
    assert get_setting("mail")[1] == {"password": "app-pw"}
    # Google : URL signée, retour refusé si l'état est faux
    assert c.get("/api/settings/google/url").status_code == 400
    c.put("/api/settings/google", json={"client_id": "abc.apps.googleusercontent.com", "client_secret": "sec"})
    url = c.get("/api/settings/google/url").json()["url"]; assert "client_id=abc.apps" in url and "gmail.send" in url and "access_type=offline" in url
    pub = TestClient(main.app, follow_redirects=False)
    assert pub.get("/oauth/google/callback?code=x&state=faux").headers["location"].endswith("/settings?mail=expire")
    state = url.split("state=")[1]
    class R:
        def __init__(s, code, data): s.status_code, s._d = code, data
        def json(s): return s._d
    monkeypatch.setattr(st.httpx, "post", lambda *a, **k: R(200, {"access_token": "at", "refresh_token": "rt"}))
    monkeypatch.setattr(st.httpx, "get", lambda *a, **k: R(200, {"emailAddress": "Hello@GoFitted.fr"}))
    assert pub.get(f"/oauth/google/callback?code=x&state={state}").headers["location"].endswith("/settings?mail=ok")
    m = c.get("/api/settings").json()["mail"]
    assert (m["mode"], m["email"], m["connected"], m["from_name"]) == ("google", "hello@gofitted.fr", True, "David de Fitted")
    assert c.delete("/api/settings/mail").status_code == 204 and not c.get("/api/settings").json()["mail"]["connected"]
    assert c.post("/api/jobs/score_all").status_code == 202 and c.post("/api/jobs/score_all").status_code == 409 and c.post("/api/jobs/rm").status_code == 404

def test_to_handle_and_deals(c):
    execute("TRUNCATE brands, creators, messages CASCADE")
    ids = seed()
    lune, kaia, zed = ids["Maison Lune"], ids["Kaia"], ids["Zed"]
    execute("UPDATE brands SET status='replied', montant_estime=10000, commission_pct=20 WHERE id=%s", [lune])
    execute("UPDATE brands SET montant_estime=5000, commission_pct=10 WHERE id=%s", [kaia])
    execute("UPDATE brands SET status='meeting', montant_estime=4000, probabilite=75 WHERE id=%s", [zed])
    m1 = execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, sentiment, created_at) VALUES ('email','inbound','received',%s,'Re','Oui','positive', NOW() - interval '2 hours') RETURNING id", [lune])["id"]
    m2 = execute("INSERT INTO messages (type, direction, status, brand_id, subject, body, sentiment, created_at) VALUES ('email','inbound','received',%s,'Re','Bof','negative', NOW()) RETURNING id", [zed])["id"]
    s = c.get("/api/stats").json()
    assert s["to_handle"] == 1 and s["unread_positive"] == 1
    d = s["deals"]
    assert d["open_count"] == 2 and d["open_amount"] == 14000
    assert d["weighted"] == 10000 * 20 // 100 + 4000 * 75 // 100
    assert d["signed_amount"] == 5000 and d["commission"] == 500
    r = c.get("/api/messages", params={"to_handle": True}).json()
    items = r["data"]
    assert [m["id"] for m in items] == [str(m1)] and items[0]["to_handle"]
    # Une réponse envoyée après le message le sort de « À traiter »
    execute("INSERT INTO messages (type, direction, status, brand_id, subject, body) VALUES ('email','outbound','sent',%s,'Re','Merci')", [lune])
    assert c.get("/api/stats").json()["to_handle"] == 0
    execute("DELETE FROM messages WHERE direction='outbound'")
    assert c.get("/api/stats").json()["to_handle"] == 1
    assert c.patch(f"/api/messages/{m1}", json={"handled": True}).status_code == 200
    assert c.get("/api/stats").json()["to_handle"] == 0
    assert c.patch(f"/api/messages/{m1}", json={"handled": False}).status_code == 200
    assert c.get("/api/stats").json()["to_handle"] == 1
