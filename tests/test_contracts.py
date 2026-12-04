"""Contrats et signature électronique simple : variables, empreinte, code par email, signature, refus, document,
envoi par le worker, mode démo."""
import hashlib
import re

import psycopg2
import pytest
from fastapi.testclient import TestClient

import os
import main
import demo
from db import execute, fetchall, fetchone

H = {"x-api-key": "test-key"}
SIG = demo._demo_signature(0.3)
CFG = {"mode": "smtp", "email": "equipe@fitted.example", "from_name": "Fitted"}
IDENT = {"raison_sociale": "Fitted SAS", "forme": "SAS au capital de 1 000 €", "siren": "000000000",
         "adresse": "1 rue de l'Exemple, 75000 Paris", "representant": "Alex Martin", "qualite": "Président",
         "email": "contrats@fitted.example"}


@pytest.fixture(autouse=True)
def clean_contracts():
    conn = psycopg2.connect(os.environ["DATABASE_URL"]); conn.autocommit = True
    conn.cursor().execute("TRUNCATE contracts, contract_templates CASCADE")
    conn.close()


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


@pytest.fixture
def pub():
    with TestClient(main.app) as client:     # sans clé admin
        yield client


def brand(**kw):
    data = {**dict(nom="Maison Test", domaine="maisontest.example", email_decideur="direction@maisontest.example",
                   prenom_decideur="Camille", nom_decideur="Roux", secteur="mode", status="meeting",
                   montant_estime=4500, commission_pct=20, adresse="12 rue Imaginaire, Paris", ville="Paris"), **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def creator(**kw):
    data = {**dict(instagram_handle="lea.test", nom="Léa Test", email="lea@mail.example", niche="mode", status="replied"), **kw}
    cols = list(data)
    return execute(f"INSERT INTO creators ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def template(c, slug):
    return next(t for t in c.get("/api/contracts/templates").json()["data"] if t["slug"] == slug)


def last_code(signer_email):
    m = fetchone("SELECT body FROM contract_mails WHERE kind = 'otp' AND to_email = %s ORDER BY created_at DESC LIMIT 1", [signer_email])
    return re.search(r"\b(\d{6})\b", m["body"]).group(1)


def ready_contract(c, slug="partenariat-marque", **ids):
    """Brouillon complété, prêt à envoyer."""
    c.put("/api/contracts/identity", json=IDENT)
    if not ids:
        ids = {"brand_id": str(brand()["id"])}
    d = c.post("/api/contracts", json={"template_id": template(c, slug)["id"], **ids}).json()
    fill = {k: "valeur " + k for k in d["missing"]}
    return c.patch(f"/api/contracts/{d['id']}", json={"variables": fill}).json()


def token_of(url):
    return url.rsplit("/", 1)[-1]


def test_templates_seeded_once_and_editable(c):
    r = c.get("/api/contracts/templates").json()
    assert {t["slug"] for t in r["data"]} == {"partenariat-marque", "collaboration-createur", "charte-createur"}
    assert len(c.get("/api/contracts/templates").json()["data"]) == 3            # idempotent
    assert "avocat" in r["warning"] and all("avocat" in t["body"] for t in r["data"])
    collab = template(c, "collaboration-createur")
    for mention in ("Publicité", "Collaboration commerciale", "droit français", "solidairement responsables",
                    "Propriété intellectuelle", "{{montant}}", "{{createur.handle}}", "{{exclusivite}}"):
        assert mention in collab["body"]
    assert collab["signers"] == ["marque", "createur", "fitted"]
    t = c.patch(f"/api/contracts/templates/{collab['id']}", json={"titre": "Collab modifiée"}).json()
    assert t["titre"] == "Collab modifiée"
    assert c.delete(f"/api/contracts/templates/{collab['id']}").status_code == 204
    assert len(c.get("/api/contracts/templates").json()["data"]) == 2            # archivé, pas recréé
    assert c.post("/api/contracts/templates", json={"titre": "Avenant", "kind": "marque", "body": "# Avenant\n\n{{marque.nom}} accepte."}).status_code == 201


def test_missing_variables_block_sending_and_fingerprint_is_frozen(c):
    c.put("/api/contracts/identity", json=IDENT)
    b = brand()
    d = c.post("/api/contracts", json={"template_id": template(c, "partenariat-marque")["id"], "brand_id": str(b["id"])}).json()
    vals = {v["key"]: v["value"] for v in d["vars"]}
    assert vals["marque.nom"] == "Maison Test" and vals["montant"] == "4 500" and vals["commission"] == "20"
    assert vals["fitted.siren"] == "000000000" and vals["marque.representant"] == "Camille Roux"
    assert set(d["missing"]) == {"marque.siren", "formule"}
    assert [p["email"] for p in d["parties"]] == ["contrats@fitted.example", "direction@maisontest.example"]
    r = c.post(f"/api/contracts/{d['id']}/send")
    assert r.status_code == 400 and "Il manque 2 informations" in r.json()["detail"] and "Formule" in r.json()["detail"]
    prev = c.post(f"/api/contracts/{d['id']}/preview", json={"body": "# T\n\n**{{marque.nom}}** <script>x</script> {{formule}}"}).json()
    assert prev["html"] == '<h1>T</h1>\n<p><strong>Maison Test</strong> &lt;script&gt;x&lt;/script&gt; <mark class="var">formule</mark></p>'
    assert prev["missing"] == ["formule"]
    d = c.patch(f"/api/contracts/{d['id']}", json={"variables": {"marque.siren": "900000001", "formule": "abonnement mensuel"},
                                                   "parties": [{"role": "marque", "nom": "", "email": "direction@maisontest.example"}]}).json()
    assert d["missing"] == []
    r = c.post(f"/api/contracts/{d['id']}/send")
    assert r.status_code == 400 and "nom du signataire Marque" in r.json()["detail"]
    c.patch(f"/api/contracts/{d['id']}", json={"parties": [{"role": "marque", "nom": "Camille Roux", "email": "direction@maisontest.example"}]})
    r = c.post(f"/api/contracts/{d['id']}/send").json()
    sent = r["contract"]
    assert sent["status"] == "sent" and "{{" not in sent["body"] and "abonnement mensuel" in sent["body"]
    assert sent["sha256"] == hashlib.sha256(sent["body"].encode()).hexdigest()
    assert [l["role"] for l in r["links"]] == ["marque"] and r["links"][0]["url"].startswith("http://localhost:5173/signer/")
    row = fetchone("SELECT token_hash FROM contract_signers WHERE role = 'marque'")
    assert row["token_hash"] == hashlib.sha256(token_of(r["links"][0]["url"]).encode()).hexdigest()   # seul le hash est stocké
    mails = fetchall("SELECT * FROM contract_mails")
    assert len(mails) == 1 and mails[0]["kind"] == "invite" and r["links"][0]["url"] in mails[0]["body"]
    assert c.patch(f"/api/contracts/{d['id']}", json={"titre": "Autre"}).status_code == 409
    assert c.post(f"/api/contracts/{d['id']}/send").status_code == 409
    tpl_id = template(c, "partenariat-marque")["id"]
    c.patch(f"/api/contracts/templates/{tpl_id}", json={"body": "# Nouveau texte du modèle"})
    again = c.get(f"/api/contracts/{d['id']}").json()
    assert again["body"] == sent["body"] and again["sha256"] == sent["sha256"]
    assert fetchone("SELECT COUNT(*) AS n FROM messages")["n"] == 0                        # rien dans la boîte Messages
    assert c.get("/api/contracts/summary").json()["pending"] == 1
    assert c.get("/api/contracts?status=sent").json()["data"][0]["signers_total"] == 2


def test_otp_limits_wrong_codes_lock_and_expiry(c, pub):
    d = ready_contract(c)
    links = c.post(f"/api/contracts/{d['id']}/send").json()["links"]
    tok = token_of(links[0]["url"])
    g = pub.get(f"/api/sign/{tok}").json()
    assert g["state"] == "sign" and g["signer"]["email"].startswith("di") and "@maisontest.example" in g["signer"]["email"]
    assert "demo_code" not in pub.post(f"/api/sign/{tok}/otp").json()
    # 3 envois max par tranche de 10 minutes
    assert pub.post(f"/api/sign/{tok}/otp").status_code == 200 and pub.post(f"/api/sign/{tok}/otp").status_code == 200
    r = pub.post(f"/api/sign/{tok}/otp"); assert r.status_code == 429 and "3 codes" in r.json()["detail"]
    execute("UPDATE contract_signers SET otp_window_at = NOW() - interval '11 minutes' WHERE role = 'marque'")
    assert pub.post(f"/api/sign/{tok}/otp").status_code == 200
    code = last_code("direction@maisontest.example")
    # code expiré
    execute("UPDATE contract_signers SET otp_expires = NOW() - interval '1 second' WHERE role = 'marque'")
    r = pub.post(f"/api/sign/{tok}/verify", json={"code": code}); assert r.status_code == 400 and "expiré" in r.json()["detail"]
    execute("UPDATE contract_signers SET otp_window_at = NOW() - interval '11 minutes' WHERE role = 'marque'")
    pub.post(f"/api/sign/{tok}/otp"); code = last_code("direction@maisontest.example")
    wrong = "000000" if code != "000000" else "111111"
    for left in (4, 3, 2, 1):
        r = pub.post(f"/api/sign/{tok}/verify", json={"code": wrong})
        assert r.status_code == 400 and f"reste {left} essai" in r.json()["detail"]
    r = pub.post(f"/api/sign/{tok}/sign", json={"code": wrong, "nom": "Camille Roux", "signature": SIG, "consent": True})
    assert r.status_code == 423                                                          # 5e essai : bloqué
    assert pub.post(f"/api/sign/{tok}/verify", json={"code": code}).status_code == 423   # même le bon code
    assert pub.get(f"/api/sign/{tok}").json()["state"] == "locked"
    types = [e["type"] for e in c.get(f"/api/contracts/{d['id']}").json()["events"]]
    assert types.count("otp_failed") == 4 and "locked" in types and "viewed" in types and types.count("otp_sent") == 5
    # relance : nouveau lien, blocage levé, l'ancien lien ne marche plus
    sid = links[0]["signer_id"]
    r = c.post(f"/api/contracts/{d['id']}/signers/{sid}/remind", json={"send_email": True}).json()
    assert r["queued"] and pub.get(f"/api/sign/{tok}").status_code == 404
    new = token_of(r["url"])
    assert pub.get(f"/api/sign/{new}").json()["state"] == "sign"
    pub.post(f"/api/sign/{new}/otp")
    assert pub.post(f"/api/sign/{new}/verify", json={"code": last_code("direction@maisontest.example")}).json() == {"ok": True}


def test_full_signature_updates_brand_and_document_has_certificate(c, pub):
    d = ready_contract(c)
    bid = d["brand_id"]
    tok = token_of(c.post(f"/api/contracts/{d['id']}/send").json()["links"][0]["url"])
    pub.get(f"/api/sign/{tok}")
    pub.post(f"/api/sign/{tok}/otp")
    code = last_code("direction@maisontest.example")
    assert pub.post(f"/api/sign/{tok}/verify", json={"code": code}).status_code == 200
    base = {"code": code, "nom": "Camille Roux", "signature": SIG, "consent": True}
    assert pub.post(f"/api/sign/{tok}/sign", json={**base, "consent": False}).status_code == 400
    assert pub.post(f"/api/sign/{tok}/sign", json={**base, "signature": "data:image/png;base64,AAAA"}).status_code == 400
    assert pub.post(f"/api/sign/{tok}/sign", json={**base, "signature": "data:image/png;base64," + "A" * 210_000}).status_code in (413, 422)
    assert pub.post(f"/api/sign/{tok}/document").status_code == 405
    r = pub.post(f"/api/sign/{tok}/sign", json=base, headers={"user-agent": "Navigateur de test"}).json()
    assert r == {"ok": True, "state": "waiting", "document": False}
    assert pub.get(f"/api/sign/{tok}").json()["state"] == "waiting"
    assert pub.get(f"/api/sign/{tok}/document").status_code == 409
    assert fetchone("SELECT status FROM brands WHERE id = %s", [bid])["status"] == "meeting"
    # Fitted signe depuis le CRM : pas de code, IP enregistrée
    assert c.post(f"/api/contracts/{d['id']}/sign-fitted", json={"nom": "Alex Martin", "signature": SIG, "consent": False}).status_code == 400
    done = c.post(f"/api/contracts/{d['id']}/sign-fitted", json={"nom": "Alex Martin", "signature": SIG, "consent": True}).json()
    assert done["status"] == "signed" and done["progress"] == {"signed": 2, "total": 2}
    assert all(s["ip"] == "testclient" for s in done["signers"])
    assert [s["method"] for s in done["signers"]] == ["crm", "email_otp"]
    assert fetchone("SELECT status FROM brands WHERE id = %s", [bid])["status"] == "signed"
    acts = [a["body"] for a in fetchall("SELECT body FROM activities WHERE brand_id = %s", [bid])]
    assert any("signé par toutes les parties" in a for a in acts) and "Statut : RDV → Signé" in acts
    assert [e["type"] for e in done["events"]][-1] == "completed"
    completed = fetchall("SELECT * FROM contract_mails WHERE kind = 'completed' ORDER BY to_email")
    assert len(completed) == 2
    doc_tok = re.search(r"/signer/([A-Za-z0-9_-]+)", completed[1]["body"]).group(1)
    assert pub.get(f"/api/sign/{doc_tok}").json()["state"] == "completed"
    assert pub.get(f"/api/sign/{tok}").json()["document"] is True
    html = pub.get(f"/api/sign/{doc_tok}/document").text
    for part in ("Certificat de signature électronique", done["sha256"], "direction@maisontest.example", "contrats@fitted.example",
                 "Navigateur de test", "Code validé", "Terminé : toutes les parties ont signé",
                 "Enregistrer en PDF", "@media print", "Code à usage unique", "eIDAS", "data:image/png;base64,"):
        assert part in html, part
    # Les adresses IP restent dans le journal interne : jamais dans le document ni le certificat
    # (« testclient » est aussi le navigateur du client de test : on vérifie les intitulés)
    assert "Adresse IP" not in html and "<th>IP</th>" not in html and "<td class='mono'>testclient</td>" not in html
    assert c.get(f"/api/contracts/{d['id']}/document").text == html
    assert c.post(f"/api/contracts/{d['id']}/cancel", json={}).status_code == 409


def test_invalid_tokens_get_generic_answer(c, pub):
    msgs = set()
    for tok in ["inconnu", "x" * 43, "a.b", "%3Cscript%3E", "demo-a-signer"]:
        r = pub.get(f"/api/sign/{tok}")
        assert r.status_code == 404
        msgs.add(r.json()["detail"])
    assert len(msgs) == 1
    assert pub.post("/api/sign/inconnu/otp").status_code == 404
    assert pub.post("/api/sign/inconnu/sign", json={"code": "123456", "nom": "X Y", "signature": SIG, "consent": True}).status_code == 404
    assert TestClient(main.app).get("/api/contracts").status_code == 401           # le CRM reste protégé


def test_decline_and_cancel(c, pub):
    d = ready_contract(c)
    tok = token_of(c.post(f"/api/contracts/{d['id']}/send").json()["links"][0]["url"])
    assert pub.post(f"/api/sign/{tok}/decline", json={"motif": ""}).status_code == 400
    assert pub.post(f"/api/sign/{tok}/decline", json={"motif": "Le montant ne correspond pas"}).json()["state"] == "declined"
    det = c.get(f"/api/contracts/{d['id']}").json()
    assert det["status"] == "declined" and det["signers"][1]["decline_reason"] == "Le montant ne correspond pas"
    assert pub.get(f"/api/sign/{tok}").json()["state"] == "declined"
    assert pub.post(f"/api/sign/{tok}/otp").status_code == 409
    assert any("refusé" in a["body"] for a in fetchall("SELECT body FROM activities WHERE brand_id = %s", [d["brand_id"]]))
    # annulation d'un contrat envoyé
    d2 = ready_contract(c, brand_id=str(brand(nom="Autre Test", domaine="autretest.example")["id"]))
    tok2 = token_of(c.post(f"/api/contracts/{d2['id']}/send").json()["links"][0]["url"])
    assert c.post(f"/api/contracts/{d2['id']}/cancel", json={"motif": "Erreur de montant"}).json()["status"] == "cancelled"
    assert pub.get(f"/api/sign/{tok2}").json()["state"] == "cancelled"
    assert pub.post(f"/api/sign/{tok2}/otp").status_code == 409
    # expiration après 30 jours
    d3 = ready_contract(c, brand_id=str(brand(nom="Trois Test", domaine="troistest.example")["id"]))
    tok3 = token_of(c.post(f"/api/contracts/{d3['id']}/send").json()["links"][0]["url"])
    execute("UPDATE contracts SET expires_at = NOW() - interval '1 minute' WHERE id = %s", [d3["id"]])
    assert pub.get(f"/api/sign/{tok3}").json()["state"] == "expired"
    # un brouillon se supprime ; un contrat envoyé non
    d4 = ready_contract(c, brand_id=str(brand(nom="Quatre Test", domaine="quatretest.example")["id"]))
    assert c.delete(f"/api/contracts/{d4['id']}").status_code == 204
    assert c.delete(f"/api/contracts/{d2['id']}").status_code == 409


def test_charter_registers_creator_and_tripartite_moves_match(c, pub):
    cr = creator()
    d = ready_contract(c, "charte-createur", creator_id=str(cr["id"]))
    assert [p["role"] for p in d["parties"]] == ["createur"]
    tok = token_of(c.post(f"/api/contracts/{d['id']}/send").json()["links"][0]["url"])
    pub.post(f"/api/sign/{tok}/otp")
    r = pub.post(f"/api/sign/{tok}/sign", json={"code": last_code("lea@mail.example"), "nom": "Léa Test", "signature": SIG, "consent": True})
    assert r.json()["state"] == "completed"
    assert fetchone("SELECT status FROM creators WHERE id = %s", [cr["id"]])["status"] == "registered"
    # tripartite depuis un match
    b, cr2 = brand(nom="Collab Test", domaine="collabtest.example"), creator(instagram_handle="nina.test", email="nina@mail.example")
    m = c.post("/api/matching", json={"brand_id": str(b["id"]), "creator_id": str(cr2["id"])}).json()
    d = ready_contract(c, "collaboration-createur", match_id=str(m["id"]))
    assert d["brand_id"] == str(b["id"]) and d["creator_id"] == str(cr2["id"]) and d["match_id"] == str(m["id"])
    assert "Collab Test × @nina.test" in d["titre"]
    links = c.post(f"/api/contracts/{d['id']}/send").json()["links"]
    assert [l["role"] for l in links] == ["marque", "createur"]
    for l in links:
        t = token_of(l["url"]); pub.post(f"/api/sign/{t}/otp")
        pub.post(f"/api/sign/{t}/sign", json={"code": last_code(l["email"]), "nom": l["nom"] or "Nom Test", "signature": SIG, "consent": True})
    assert c.get("/api/contracts?q=nina").json()["data"][0]["signers_signed"] == 2
    assert fetchone("SELECT status FROM matches WHERE id = %s", [m["id"]])["status"] == "proposed"
    c.post(f"/api/contracts/{d['id']}/sign-fitted", json={"nom": "Alex Martin", "signature": SIG, "consent": True})
    assert fetchone("SELECT status FROM matches WHERE id = %s", [m["id"]])["status"] == "live"


class FakeMailer:
    def __init__(self, fail=None): self.sent, self.fail = [], fail
    def send(self, msg, thread_ref=None):
        from outreach.mailer import MailError
        if self.fail: raise MailError(self.fail)
        self.sent.append(msg); return {"external_id": msg["Message-ID"], "thread_ref": msg["Message-ID"]}


def test_worker_outbox_sends_and_redacts(c, pub):
    from outreach.contract_mail import send_contract_mails
    d = ready_contract(c)
    tok = token_of(c.post(f"/api/contracts/{d['id']}/send").json()["links"][0]["url"])
    pub.post(f"/api/sign/{tok}/otp")
    code = last_code("direction@maisontest.example")
    m = FakeMailer()
    assert send_contract_mails(mailer=m, cfg=CFG) == 2
    assert [x["To"] for x in m.sent] == ["Camille Roux <direction@maisontest.example>"] * 2
    assert tok in m.sent[0].get_content() and code in m.sent[1].get_content()
    assert "List-Unsubscribe" not in m.sent[0] and "STOP" not in m.sent[0].get_content()
    rows = fetchall("SELECT * FROM contract_mails ORDER BY created_at")
    assert all(r["status"] == "sent" and r["sent_at"] and r["redact"] is None for r in rows)
    assert tok not in rows[0]["body"] and code not in rows[1]["body"] and "[masqué]" in rows[1]["body"]
    assert send_contract_mails(mailer=m, cfg=CFG) == 0
    # sans boîte connectée : échec avec la raison, visible dans le CRM
    sid = fetchone("SELECT id FROM contract_signers WHERE role = 'marque'")["id"]
    tok = token_of(c.post(f"/api/contracts/{d['id']}/signers/{sid}/remind", json={"send_email": True}).json()["url"])
    assert send_contract_mails() == 0
    det = c.get(f"/api/contracts/{d['id']}").json()
    last = det["signers"][1]["last_mail"]
    assert last["kind"] == "reminder" and last["status"] == "failed" and "Aucune boîte mail" in last["error"]
    assert c.get("/api/contracts").json()["data"][0]["mail_issue"] is True
    # code demandé il y a plus de 10 minutes : pas envoyé
    execute("UPDATE contract_signers SET otp_window_at = NULL")
    assert pub.post(f"/api/sign/{tok}/otp").status_code == 200
    execute("UPDATE contract_mails SET created_at = NOW() - interval '11 minutes' WHERE status = 'queued'")
    assert send_contract_mails(mailer=m, cfg=CFG) == 0
    assert fetchone("SELECT error FROM contract_mails WHERE kind = 'otp' AND status = 'failed'")["error"] == "Code expiré avant l'envoi"


def test_demo_mode(c, pub):
    D = {"x-demo": "1"}
    c.post("/api/demo/reset", headers=D)
    rows = c.get("/api/contracts", headers=D).json()["data"]
    statuses = [r["status"] for r in rows]                                        # + l'historique signé sur un an
    assert statuses.count("draft") == 1 and statuses.count("sent") == 1 and statuses.count("signed") >= 13
    pending = next(r for r in rows if r["status"] == "sent")
    assert (pending["signers_signed"], pending["signers_total"]) == (1, 2)
    draft = next(r for r in rows if r["status"] == "draft")
    assert c.get(f"/api/contracts/{draft['id']}", headers=D).json()["missing"]
    assert c.get("/api/contracts", ).json()["data"] == []                          # les vraies données ne voient rien
    g = pub.get("/api/sign/demo-a-signer", headers=D).json()
    assert g["state"] == "sign" and g["demo"] is True
    assert pub.get("/api/sign/demo-a-signer").status_code == 404                  # hors démo : lien inconnu
    otp = pub.post("/api/sign/demo-a-signer/otp", headers=D).json()
    assert re.fullmatch(r"\d{6}", otp["demo_code"])
    r = pub.post("/api/sign/demo-a-signer/sign", headers=D,
                 json={"code": otp["demo_code"], "nom": "Inès Morel", "signature": SIG, "consent": True}).json()
    assert r["state"] == "completed"
    assert pub.get("/api/sign/demo-document/document", headers=D).status_code == 200
    assert pub.get("/api/sign/demo-signe", headers=D).json()["state"] == "completed"
    det = c.get(f"/api/contracts/{pending['id']}", headers=D).json()
    assert det["brand"]["status"] == "signed"
    demo.tick()
    with demo.cursor("demo") as cur:
        cur.execute("SELECT status, body FROM contract_mails WHERE kind IN ('otp', 'completed')")
        mails = cur.fetchall()
    assert mails and all(m["status"] == "sent" for m in mails) and all(otp["demo_code"] not in m["body"] for m in mails)

