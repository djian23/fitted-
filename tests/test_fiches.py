"""Fiches marques et créateurs : identité (nom, réseaux, infos légales), contacts, accroche avec l'engagement
Instagram, et WhatsApp sans automatisation (détection, lien wa.me, liste d'exclusion).
Aucun appel réel : le site et l'API recherche-entreprises sont simulés. Données fictives uniquement."""
import json, os, shutil, subprocess
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

import main
from database import execute, fetchall, fetchone
from textutils import find_whatsapp, is_fr_mobile, phone_e164, wa_link
from outreach import sequences as seqs

H = {"x-api-key": "test-key"}
DASH = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "dashboard")
ESBUILD = f"{DASH}/node_modules/.bin/esbuild"
SIREN = "000000018"                       # fictif, clé de Luhn valide

HOME = """<html><head>
<title>Accueil – Maison Lune | Bijoux faits main</title>
<meta property="og:site_name" content="Maison Lune">
<script type="application/ld+json">{"@context": "https://schema.org", "@type": "Organization", "name": "Maison Lune",
  "address": {"@type": "PostalAddress", "postalCode": "75011"},
  "sameAs": ["https://www.youtube.com/@maisonlune-demo", "https://www.pinterest.fr/maisonlunedemo/"]}</script>
</head><body>
<a href="https://www.instagram.com/maison.lune.demo/">Instagram</a>
<a href="https://www.tiktok.com/@maison.lune.demo">TikTok</a>
<a href="https://www.facebook.com/maisonlunedemo">Facebook</a>
<a href="https://www.linkedin.com/company/maison-lune-demo">LinkedIn</a>
<a href="/pages/contact">Nous contacter</a> <a href="/pages/mentions-legales">Mentions légales</a>
<p>Livraison offerte, ajouter au panier</p></body></html>"""
CONTACT = """<html><body><h1>Contact</h1><p>Écrivez-nous : bonjour@maison-lune.example</p>
<p>WhatsApp : 06 00 00 00 12</p></body></html>"""
LEGAL = f"<html><body><p>MAISON LUNE SAS, RCS Paris {SIREN[:3]} {SIREN[3:6]} {SIREN[6:]}</p></body></html>"
GOUV = {"results": [{
    "siren": SIREN, "nom_complet": "MAISON LUNE", "nom_raison_sociale": "MAISON LUNE", "activite_principale": "47.77Z",
    "date_creation": "2019-03-01",
    "siege": {"siret": SIREN + "00010", "adresse": "1 RUE IMAGINAIRE 75011 PARIS", "code_postal": "75011", "libelle_commune": "PARIS"},
    "dirigeants": [{"type_dirigeant": "personne morale", "denomination": "HOLDING TEST", "qualite": "Associé"},
                   {"type_dirigeant": "personne physique", "nom": "EXEMPLE", "prenoms": "ALEX MARIE", "qualite": "Président"}]}]}


def make_site(calls):
    def site(request):
        if request.url.host == "recherche-entreprises.api.gouv.fr":
            calls.append(dict(request.url.params))
            return httpx.Response(200, json=GOUV)
        page = {"/": HOME, "/pages/contact": CONTACT, "/pages/mentions-legales": LEGAL}.get(request.url.path)
        return httpx.Response(200, text=page, headers={"content-type": "text/html"}) if page else httpx.Response(404)
    return site


@pytest.fixture(autouse=True)
def fast_registry(monkeypatch):
    from enrichment import legal
    monkeypatch.setattr(legal, "MIN_INTERVAL", 0)


@pytest.fixture
def c():
    with TestClient(main.app) as client:
        client.headers.update(H)
        yield client


# ── Extraction depuis le site ─────────────────────────────────────────────────
def test_site_nom_reseaux_whatsapp_et_identite_legale():
    from enrichment.website import enrich_brands
    execute("INSERT INTO brands (nom, domaine) VALUES ('maison-lune.example', 'https://www.Maison-Lune.example/boutique')")
    calls = []
    client = httpx.Client(transport=httpx.MockTransport(make_site(calls)), follow_redirects=True)
    assert enrich_brands(client=client) == 1
    b = fetchone("SELECT * FROM brands")
    assert b["nom"] == "Maison Lune" and b["domaine"] == "maison-lune.example"
    assert (b["instagram_handle"], b["tiktok_handle"], b["facebook_url"]) == \
           ("maison.lune.demo", "maison.lune.demo", "https://www.facebook.com/maisonlunedemo")
    assert b["linkedin_url"].endswith("linkedin.com/company/maison-lune-demo")
    assert b["youtube_url"] == "https://www.youtube.com/@maisonlune-demo"
    assert b["pinterest_url"].startswith("https://www.pinterest.fr/maisonlunedemo")
    assert b["contact_url"].endswith("/pages/contact") and b["email_contact"] == "bonjour@maison-lune.example"
    assert (b["whatsapp"], b["whatsapp_source"]) == ("+33600000012", "site (page contact)")
    # mentions légales → SIREN → registre de l'État (recherche par SIREN, jamais par nom quand on l'a)
    assert calls and calls[0]["q"] == SIREN
    assert (b["siren"], b["siret"], b["raison_sociale"]) == (SIREN, SIREN + "00010", "Maison Lune")
    assert b["adresse_siege"] == "1 Rue Imaginaire 75011 Paris" and b["ville"] == "Paris" and b["code_naf"] == "47.77Z"
    assert b["dirigeant"] == "Alex Exemple, Président" and (b["prenom_decideur"], b["nom_decideur"]) == ("Alex", "Exemple")
    assert b["legal_checked_at"] is not None


def test_saisie_manuelle_jamais_ecrasee_et_registre_pas_rappele():
    from enrichment.website import enrich_brands
    execute("INSERT INTO brands (nom, domaine, source, telephone, champs_manuels) "
            "VALUES ('LUNE (nom choisi)', 'maison-lune.example', 'manuel', '01 00 00 00 01', ARRAY['nom', 'telephone'])")
    calls = []
    client = httpx.Client(transport=httpx.MockTransport(make_site(calls)), follow_redirects=True)
    enrich_brands(client=client)
    b = fetchone("SELECT * FROM brands")
    assert b["nom"] == "LUNE (nom choisi)" and b["telephone"] == "01 00 00 00 01" and b["siren"] == SIREN
    # vérifié il y a moins de 6 mois : pas de nouvel appel au registre
    execute("UPDATE brands SET enriched_at = NOW() - interval '100 days'")
    n = len(calls)
    enrich_brands(client=client)
    assert len(calls) == n


def test_meme_siren_sur_une_autre_fiche_rien_n_est_ecrase():
    from enrichment.website import enrich_brands
    execute("INSERT INTO brands (nom, siren) VALUES ('Lune SAS (registre)', %s)", [SIREN])
    execute("INSERT INTO brands (nom, domaine) VALUES ('Maison Lune', 'maison-lune.example')")
    client = httpx.Client(transport=httpx.MockTransport(make_site([])), follow_redirects=True)
    enrich_brands(client=client)
    b = fetchone("SELECT * FROM brands WHERE domaine = 'maison-lune.example'")
    assert b["siren"] is None and b["raison_sociale"] is None
    assert fetchone("SELECT 1 FROM activities WHERE brand_id = %s AND body LIKE '%%doublon possible%%'", [b["id"]])


def test_rapprochement_par_nom_prudent():
    from enrichment import legal
    calls = []

    def api(results):
        def handler(request):
            calls.append(dict(request.url.params))
            return httpx.Response(200, json={"results": results})
        return httpx.Client(transport=httpx.MockTransport(handler))

    one = [{"siren": SIREN, "nom_complet": "MAISON LUNE (MAISON LUNE)", "siege": {}}]
    assert legal.by_name(api(one), "Maison Lune", None) is None and not calls          # sans code postal : rien
    assert legal.by_name(api(one), "Maison Lune", "75011")["siren"] == SIREN
    two = one + [{"siren": "000000026", "nom_complet": "MAISON LUNE", "siege": {}}]
    assert legal.by_name(api(two), "Maison Lune", "75011") is None                    # homonymes : on ne choisit pas
    other = [{"siren": SIREN, "nom_complet": "MAISON LUNE ET SOLEIL", "siege": {}}]
    assert legal.by_name(api(other), "Maison Lune", "75011") is None                  # nom différent


def test_siren_dans_le_texte():
    from enrichment.legal import find_siren, luhn_ok
    assert find_siren(f"SAS au capital de 1 000 €, RCS Lyon {SIREN}") == (SIREN, None)
    assert find_siren(f"SIRET : {SIREN} 00010") == (SIREN, SIREN + "00010")
    assert find_siren("TVA intracommunautaire : FR 12 000000018") == (SIREN, None)
    assert find_siren("Commande n° 123456789") == (None, None)                       # pas de mot-clé
    assert not luhn_ok("000000019")


# ── Téléphones et WhatsApp ────────────────────────────────────────────────────
PHONES = [("06 00 00 00 12", "+33600000012"), ("+33 (0)6 00 00 00 12", "+33600000012"), ("0033600000012", "+33600000012"),
          ("+33 6 00 00 00 12", "+33600000012"), ("%2B33600000012", "+33600000012"), ("07.00.00.00.13", "+33700000013"),
          ("01 00 00 00 01", "+33100000001"), ("+32 470 00 00 00", "+32470000000"), ("12 34", None), ("", None), (None, None),
          ("+33 6 00 00 00", None)]


def test_mobile_en_e164():
    assert [phone_e164(raw) for raw, _ in PHONES] == [e for _, e in PHONES]
    assert is_fr_mobile("06 00 00 00 12") and is_fr_mobile("+33 7 00 00 00 13")
    assert not is_fr_mobile("01 00 00 00 01") and not is_fr_mobile("+32 470 00 00 00") and not is_fr_mobile(None)


def test_whatsapp_publie_seulement():
    assert find_whatsapp("Écrivez-nous sur WhatsApp : 06 00 00 00 12") == "+33600000012"
    assert find_whatsapp("06 00 00 00 13 (WhatsApp)") == "+33600000013"
    assert find_whatsapp('<a href="https://wa.me/33600000014?text=Bonjour">') == "+33600000014"
    assert find_whatsapp("https://api.whatsapp.com/send?phone=33600000015&text=x") == "+33600000015"
    assert find_whatsapp("whatsapp://send?phone=+33600000016") == "+33600000016"
    assert find_whatsapp("WhatsApp ou tél. : 01 00 00 00 00") is None                # un fixe cité près du mot
    assert find_whatsapp("Appelez le 06 00 00 00 17") is None                        # un mobile n'est pas un WhatsApp


def test_whatsapp_des_createurs():
    from sources.creators import profile_whatsapp
    assert profile_whatsapp({}, "Collabs : whatsapp 06 00 00 00 21", []) == ("+33600000021", "bio Instagram")
    assert profile_whatsapp({}, "", ["https://wa.me/33600000022"]) == ("+33600000022", "lien en bio Instagram")
    assert profile_whatsapp({"whatsapp_number": "+33 6 00 00 00 23"}, "", [])[0] == "+33600000023"
    assert profile_whatsapp({}, "Contact pro : 06 00 00 00 24", []) == (None, None)


# ── Contacts ──────────────────────────────────────────────────────────────────
def test_contacts_crud_et_decideur(c):
    bid = c.post("/api/brands", json={"nom": "Maison Lune", "domaine": "maison-lune.example"}).json()["id"]
    assert c.get(f"/api/brands/{bid}").json()["contacts"] == []
    base = {"kind": "brand", "prospect_id": bid}
    assert c.post("/api/contacts", json={**base, "role": "Fondatrice"}).status_code == 400          # rien pour joindre
    assert c.post("/api/contacts", json={**base, "nom": "A", "email": "pas-un-email"}).status_code == 400
    assert c.post("/api/contacts", json={**base, "nom": "A", "whatsapp": "12"}).status_code == 400
    first = c.post("/api/contacts", json={**base, "nom": "Camille Exemple", "role": "Fondatrice",
                                          "email": "Camille@Maison-Lune.example", "whatsapp": "06 00 00 00 31"}).json()
    assert first["principal"] and first["whatsapp"] == "+33600000031" and first["email"] == "camille@maison-lune.example"
    b = fetchone("SELECT * FROM brands WHERE id = %s", [bid])
    assert (b["prenom_decideur"], b["nom_decideur"], b["email_decideur"]) == ("Camille", "Exemple", "camille@maison-lune.example")
    assert {"prenom_decideur", "nom_decideur", "email_decideur"} <= set(b["champs_manuels"])        # le robot n'y touchera plus
    second = c.post("/api/contacts", json={**base, "nom": "Sacha Test", "role": "Presse", "telephone": "07 00 00 00 32",
                                           "principal": True}).json()
    rows = c.get("/api/contacts", params={"kind": "brand", "prospect_id": bid}).json()["data"]
    assert [r["nom"] for r in rows] == ["Sacha Test", "Camille Exemple"] and [r["principal"] for r in rows] == [True, False]
    assert fetchone("SELECT prenom_decideur, email_decideur FROM brands WHERE id = %s", [bid]) == \
           {"prenom_decideur": "Sacha", "email_decideur": None}
    up = c.patch(f"/api/contacts/{second['id']}", json={"email": "presse@maison-lune.example", "notes": "Préfère le matin"}).json()
    assert up["email"] == "presse@maison-lune.example" and up["notes"] == "Préfère le matin"
    assert fetchone("SELECT email_decideur FROM brands WHERE id = %s", [bid])["email_decideur"] == "presse@maison-lune.example"
    assert c.patch(f"/api/contacts/{first['id']}", json={"principal": True}).status_code == 200
    assert fetchone("SELECT prenom_decideur FROM brands WHERE id = %s", [bid])["prenom_decideur"] == "Camille"
    assert c.delete(f"/api/contacts/{first['id']}").status_code == 204
    b = fetchone("SELECT * FROM brands WHERE id = %s", [bid])
    assert b["prenom_decideur"] is None and b["email_decideur"] is None                # le décideur part avec le principal
    assert c.delete(f"/api/contacts/{first['id']}").status_code == 404
    det = c.get(f"/api/brands/{bid}").json()
    assert [x["nom"] for x in det["contacts"]] == ["Sacha Test"]
    assert any(a["body"].startswith("Contact ajouté") for a in det["timeline"])


def test_decideur_de_la_fiche_devient_contact_principal(c):
    bid = c.post("/api/brands", json={"nom": "Atelier Test", "prenom_decideur": "Alex", "nom_decideur": "Exemple",
                                      "email_decideur": "alex@atelier-test.example"}).json()["id"]
    det = c.get(f"/api/brands/{bid}").json()
    assert [(x["nom"], x["email"], x["principal"]) for x in det["contacts"]] == [("Alex Exemple", "alex@atelier-test.example", True)]
    c.patch(f"/api/brands/{bid}", json={"email_decideur": "direction@atelier-test.example"})
    assert c.get(f"/api/brands/{bid}").json()["contacts"][0]["email"] == "direction@atelier-test.example"
    assert "email_decideur" in fetchone("SELECT champs_manuels FROM brands WHERE id = %s", [bid])["champs_manuels"]


def test_contacts_d_un_createur(c):
    cid = c.post("/api/creators", json={"instagram_handle": "lea.test.demo"}).json()["id"]
    r = c.post("/api/contacts", json={"kind": "creator", "prospect_id": cid, "nom": "Agence Test", "role": "Agent",
                                      "telephone": "06 00 00 00 41"}).json()
    assert r["principal"] and r["creator_id"] == cid
    assert c.get(f"/api/creators/{cid}").json()["contacts"][0]["role"] == "Agent"


def test_whatsapp_saisi_a_la_main(c):
    bid = c.post("/api/brands", json={"nom": "Maison Test", "whatsapp": "06 00 00 00 51"}).json()["id"]
    b = fetchone("SELECT * FROM brands WHERE id = %s", [bid])
    assert (b["whatsapp"], b["whatsapp_source"]) == ("+33600000051", "manuel") and "whatsapp" in b["champs_manuels"]
    assert c.patch(f"/api/brands/{bid}", json={"whatsapp": "pas un numéro"}).status_code == 400
    c.patch(f"/api/brands/{bid}", json={"whatsapp": "+33 7 00 00 00 52", "siren": SIREN})
    b = fetchone("SELECT * FROM brands WHERE id = %s", [bid])
    assert b["whatsapp"] == "+33700000052" and "siren" in b["champs_manuels"]


# ── Messages : accroche avec engagement, lien wa.me, étape WhatsApp ──────────
ENGAGEMENT = [
    ("brand", {"nom": "Maison Lune", "instagram_handle": "maison.lune.demo", "instagram_engagement": 3.456},
     "J'ai remarqué que votre compte Instagram @maison.lune.demo a un taux d'engagement de 3,5 % sur ses dernières publications"),
    ("brand", {"nom": "Maison Lune", "instagram_handle": "maison.lune.demo", "instagram_engagement": "2.25"},
     "J'ai remarqué que votre compte Instagram @maison.lune.demo a un taux d'engagement de 2,3 % sur ses dernières publications"),
    ("brand", {"nom": "Maison Lune", "instagram_handle": "maison.lune.demo", "instagram_engagement": 1},
     "J'ai remarqué que votre compte Instagram @maison.lune.demo a un taux d'engagement de 1,0 % sur ses dernières publications"),
]
WA_TEXTS = ["Bonjour Camille, j'ai vu (test) 4,5 % ! ça ?", "Salut Léa !\nOn se parle ? A&B = 100 % #collab",
            "Prix : 10 € / mois ; *offre* ~ [test] {x} « ok »"]


def test_accroche_marque_avec_engagement():
    for kind, fiche, attendu in ENGAGEMENT:
        assert seqs.accroche(kind, fiche, "Mode") == attendu
    # trop faible ou inconnu : on ne le cite pas ; une pub Meta reste prioritaire
    faible = seqs.accroche("brand", {"nom": "Maison Lune", "instagram_handle": "x.demo", "instagram_engagement": 0.6}, "Mode")
    assert "engagement" not in faible
    pub = seqs.accroche("brand", {"nom": "Maison Lune", "a_pub_meta": True, "nb_pubs_meta": 4, "instagram_handle": "x.demo",
                                  "instagram_engagement": 4.2}, "Mode")
    assert "engagement" not in pub


def test_lien_wa_me_encode():
    assert wa_link("06 00 00 00 12", WA_TEXTS[0]) == \
        "https://wa.me/33600000012?text=Bonjour%20Camille%2C%20j'ai%20vu%20(test)%204%2C5%20%25%20!%20%C3%A7a%20%3F"
    assert wa_link("+33 6 00 00 00 12") == "https://wa.me/33600000012"
    assert wa_link("12", "x") is None
    q = parse_qs(urlparse(wa_link("0600000012", WA_TEXTS[1])).query)
    assert q["text"] == [WA_TEXTS[1]]


@pytest.fixture(scope="module")
def front(tmp_path_factory):
    if not (shutil.which("node") and os.path.exists(ESBUILD)):
        pytest.skip("node ou esbuild indisponible")
    d = tmp_path_factory.mktemp("fiches")
    (d / "data.json").write_text(json.dumps({"engagement": [[k, f] for k, f, _ in ENGAGEMENT], "phones": [p for p, _ in PHONES],
                                             "texts": WA_TEXTS}))
    (d / "probe.mjs").write_text(f"""
import fs from 'fs'
import {{ accroche, countWords, whatsappText, WHATSAPP_TEMPLATES }} from '{DASH}/src/lib/templates.js'
import {{ toE164, isFrMobile, waLink, whatsappTarget }} from '{DASH}/src/lib/whatsapp.js'
const data = JSON.parse(fs.readFileSync('{d}/data.json', 'utf8'))
const brand = {{ id: 'b', nom: 'Maison Lune', prenom_decideur: 'Camille', secteur: 'mode', instagram_handle: 'maison.lune.demo', instagram_engagement: 3.4 }}
const creator = {{ id: 'c', instagram_handle: 'lea.demo', nom: 'Léa Test', niche: 'beaute', engagement_rate: 4.1, followers: 12000 }}
const exclusion = {{ kind: 'domain', value: 'maison-lune.example', reason: 'stop', reason_label: 'a répondu STOP' }}
console.log(JSON.stringify({{
  accroches: data.engagement.map(([k, f]) => accroche(k, f, 'Mode')),
  phones: data.phones.map(toE164),
  mobiles: ['06 00 00 00 12', '01 00 00 00 01'].map(isFrMobile),
  links: data.texts.map(t => waLink('06 00 00 00 12', t)),
  wa: {{ brand: whatsappText('brand', brand), creator: whatsappText('creator', creator) }},
  words: {{ brand: countWords(whatsappText('brand', brand)), creator: countWords(whatsappText('creator', creator)) }},
  targets: {{
    published: whatsappTarget('brand', {{ ...brand, whatsapp: '+33600000012', whatsapp_source: 'site' }}, []),
    mobile: whatsappTarget('brand', brand, [{{ nom: 'Sacha', telephone: '07 00 00 00 13', principal: false }}]),
    fixe: whatsappTarget('brand', {{ ...brand, telephone: '01 00 00 00 01' }}, []),
    excluded: whatsappTarget('brand', {{ ...brand, whatsapp: '+33600000012' }}, [], exclusion),
    creator: whatsappTarget('creator', creator, []),
  }},
}}))
""")
    out = d / "probe.out.mjs"
    subprocess.run([ESBUILD, str(d / "probe.mjs"), "--bundle", "--format=esm", "--platform=node", "--loader:.js=jsx",
                    f"--outfile={out}", "--log-level=error"], check=True, cwd=DASH)
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def test_front_accroche_identique(front):
    assert front["accroches"] == [a for _, _, a in ENGAGEMENT]


def test_front_telephones_et_lien_identiques(front):
    assert front["phones"] == [e for _, e in PHONES]
    assert front["mobiles"] == [True, False]
    assert front["links"] == [wa_link("06 00 00 00 12", t) for t in WA_TEXTS]


def test_modele_whatsapp_court(front):
    b, c = front["wa"]["brand"], front["wa"]["creator"]
    assert b.startswith("Bonjour Camille,\nJ'ai remarqué que votre compte Instagram @maison.lune.demo a un taux d'engagement "
                        "de 3,4 % sur ses dernières publications. Chez Fitted, nous sélectionnons pour Maison Lune")
    assert "vous" in b and " tu " not in b and b.rstrip().endswith("?") and b.count("?") == 1
    assert c.startswith("Salut Léa ! ") and " tu " in f" {c} " and "vous" not in c and c.rstrip().endswith("?") and c.count("?") == 1
    assert front["words"]["brand"] < 60 and front["words"]["creator"] < 60


def test_front_bouton_whatsapp(front):
    t = front["targets"]
    assert t["published"]["number"] == "+33600000012" and t["published"]["published"] and not t["published"]["disabled"]
    assert t["mobile"]["number"] == "+33700000013" and t["mobile"]["published"] is False and not t["mobile"]["disabled"]
    assert t["mobile"]["label"] == "Mobile, WhatsApp non vérifié"
    assert t["fixe"]["disabled"] and t["fixe"]["number"] is None
    assert t["excluded"]["disabled"] and "a répondu STOP" in t["excluded"]["reason"] and "maison-lune.example" in t["excluded"]["reason"]
    assert t["creator"]["disabled"]


def test_prospect_exclu_bouton_bloque(c):
    bid = c.post("/api/brands", json={"nom": "Maison Lune", "domaine": "maison-lune.example", "whatsapp": "06 00 00 00 12"}).json()["id"]
    assert c.get(f"/api/brands/{bid}").json()["exclusion"] is None
    c.post("/api/contacts", json={"kind": "brand", "prospect_id": bid, "nom": "Camille Exemple", "email": "camille@lune-groupe.example"})
    c.post("/api/suppressions", json={"value": "lune-groupe.example", "kind": "domain", "reason": "stop"})
    ex = c.get(f"/api/brands/{bid}").json()["exclusion"]
    assert ex["value"] == "lune-groupe.example" and ex["reason_label"] == "a répondu STOP"    # via l'adresse d'un contact
    r = c.post(f"/api/brands/{bid}/whatsapp", json={"action": "opened", "number": "+33600000012"})
    assert r.status_code == 409 and "liste d'exclusion" in r.json()["detail"]
    assert c.post(f"/api/brands/{bid}/whatsapp", json={"action": "sent", "text": "x"}).status_code == 409
    assert not fetchall("SELECT 1 FROM messages WHERE brand_id = %s", [bid])


def test_whatsapp_ouvert_puis_envoye_compte_comme_contact(c):
    bid = c.post("/api/brands", json={"nom": "Maison Lune", "whatsapp": "06 00 00 00 12"}).json()["id"]
    assert c.post(f"/api/brands/{bid}/whatsapp", json={"action": "opened", "number": "+33600000012"}).json() == {"ok": True}
    assert c.post(f"/api/brands/{bid}/whatsapp", json={"action": "sent", "number": "+33600000012",
                                                       "text": "Bonjour, puis-je vous envoyer trois profils ?"}).status_code == 200
    det = c.get(f"/api/brands/{bid}").json()
    assert det["prospect"]["status"] == "contacted"
    kinds = [(t["kind"], t["type"]) for t in det["timeline"]]
    assert ("message", "whatsapp") in kinds and ("activity", "whatsapp") in kinds
    assert any(t["body"] == "WhatsApp ouvert au +33600000012" for t in det["timeline"])
    stats = c.get("/api/stats").json()
    assert stats["whatsapp_sent"] == 1 and stats["sent_today"] == 0      # pas dans le quota d'envoi des emails


def test_etape_whatsapp_cree_une_tache(c):
    from outreach.whatsapp import whatsapp_steps
    seq = c.post("/api/sequences", json={"nom": "Marques · WhatsApp", "canal": "email", "target_type": "brand", "steps": [
        {"subject": "", "body": "Bonjour {prenom},\n{accroche}. Puis-je vous envoyer trois profils ?", "delay_days": 0, "canal": "whatsapp"},
        {"subject": "Des créateurs pour {marque}", "body": "Bonjour {prenom},\n\n{accroche}.", "delay_days": 3}]})
    assert seq.status_code == 201, seq.text
    steps = seq.json()["steps"]
    assert steps[0]["canal"] == "whatsapp" and "canal" not in steps[1]
    assert c.post("/api/sequences", json={"nom": "x", "canal": "email", "target_type": "brand", "steps": [
        {"subject": "", "body": "x", "delay_days": 0, "canal": "whatsapp"}, {"subject": "", "body": "y", "delay_days": 3}]}).status_code == 400
    with_wa = c.post("/api/brands", json={"nom": "Maison Lune", "prenom_decideur": "Camille", "instagram_handle": "maison.lune.demo"}).json()["id"]
    execute("UPDATE brands SET instagram_engagement = 3.4, telephone = '06 00 00 00 12' WHERE id = %s", [with_wa])
    without = c.post("/api/brands", json={"nom": "Atelier Fixe", "telephone": "01 00 00 00 01"}).json()["id"]
    for bid in (with_wa, without):
        execute("INSERT INTO prospect_sequences (sequence_id, brand_id, current_step, status, next_send_at) "
                "VALUES (%s, %s, 0, 'active', NOW() - interval '1 minute')", [seq.json()["id"], bid])
    assert whatsapp_steps() == 1
    task = fetchone("SELECT * FROM tasks WHERE brand_id = %s", [with_wa])
    assert task["title"] == "WhatsApp : écrire à Maison Lune (mobile, WhatsApp non vérifié)"
    assert task["link"] == wa_link("+33600000012", "Bonjour Camille,\nJ'ai remarqué que votre compte Instagram @maison.lune.demo "
                                   "a un taux d'engagement de 3,4 % sur ses dernières publications. Puis-je vous envoyer trois profils ?")
    assert not fetchall("SELECT 1 FROM messages")                                       # rien n'est envoyé
    assert fetchone("SELECT current_step FROM prospect_sequences WHERE brand_id = %s", [with_wa])["current_step"] == 1
    assert not fetchone("SELECT 1 FROM tasks WHERE brand_id = %s", [without])
    assert fetchone("SELECT 1 FROM activities WHERE brand_id = %s AND body LIKE 'Étape WhatsApp passée%%'", [without])
    # la tâche se ferme quand l'envoi est noté depuis « À faire »
    c.post(f"/api/brands/{with_wa}/whatsapp", json={"action": "sent", "number": "+33600000012", "text": "x", "task_id": str(task["id"])})
    assert fetchone("SELECT done_at FROM tasks WHERE id = %s", [task["id"]])["done_at"] is not None
