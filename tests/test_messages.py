"""Messages de prospection : accroches par règles (worker + miroir du dashboard), pied de message,
modèles de séquences par groupe de domaines, rendu complet d'une étape et « quoi dire » du matching."""
import json, os, re, shutil, subprocess
import pytest
from database import execute, fetchone
from textutils import render
from outreach import sequences as seqs

DASH = str(__import__("pathlib").Path(__file__).resolve().parents[1] / "dashboard")
ESBUILD = f"{DASH}/node_modules/.bin/esbuild"
CFG = {"mode": "smtp", "email": "hello@gofitted.fr", "from_name": "David de Fitted", "signature": "David\nFitted", "daily_limit": 40}


class FakeMailer:
    def __init__(self): self.sent = []
    def send(self, msg, thread_ref=None):
        self.sent.append(msg); return {"external_id": msg["Message-ID"], "thread_ref": thread_ref or msg["Message-ID"]}


# ── Fiches types : (cible, fiche, accroche attendue) ─────────────────────────
CASES = [
    # Marques : le meilleur fait disponible, dans l'ordre
    ("brand", {"nom": "Maison Lune", "cite_par_createurs": 3, "a_pub_meta": True, "nb_pubs_meta": 9, "est_ecommerce": True},
     "J'ai vu que Maison Lune a déjà collaboré avec 3 profils Instagram que nous suivons"),
    ("brand", {"nom": "Atelier Perlimpin", "cite_par_createurs": 1},
     "J'ai vu qu'Atelier Perlimpin a déjà collaboré avec un profil Instagram que nous suivons"),
    ("brand", {"nom": "Maison Lune", "a_pub_meta": True, "nb_pubs_meta": 7, "signaux": ["code promo"]},
     "J'ai repéré 7 publicités en cours pour Maison Lune sur Instagram et Facebook"),
    ("brand", {"nom": "Maison Lune", "a_pub_meta": True},
     "J'ai vu que Maison Lune fait déjà de la publicité sur Instagram et Facebook"),
    ("brand", {"nom": "Éclat", "signaux": ["Fait main", "Code promo"], "est_ecommerce": True, "domaine": "eclat.fr"},
     "J'ai vu qu'Éclat propose déjà des codes promo"),
    ("brand", {"nom": "Lune", "signaux": ["NOUVELLE COLLECTION"]}, "J'ai vu que Lune présente une nouvelle collection"),
    ("brand", {"nom": "Lune", "signaux": ["fabriqué en France"]}, "J'ai vu que Lune met en avant la fabrication française"),
    ("brand", {"nom": "Lune", "signaux": ["dropshipping", "livraison offerte"], "ville": "Lyon"}, "J'ai découvert Lune à Lyon"),
    ("brand", {"nom": "Lune", "est_ecommerce": True, "domaine": "lune.fr", "plateforme": "shopify"},
     "J'ai parcouru votre boutique Shopify lune.fr"),
    ("brand", {"nom": "Lune", "est_ecommerce": True, "domaine": "lune.fr", "plateforme": "Inconnue"},
     "J'ai parcouru votre boutique en ligne lune.fr"),
    ("brand", {"nom": "Lune", "est_ecommerce": True}, "J'ai parcouru votre boutique en ligne"),
    ("brand", {"nom": "Lune", "instagram_handle": "lune.paris", "instagram_followers": 12400, "ville": "Paris"},
     "J'ai découvert votre compte Instagram @lune.paris, suivi par 12 400 personnes"),
    ("brand", {"nom": "Lune", "instagram_handle": "@lune", "instagram_followers": 300}, "J'ai découvert votre compte Instagram @lune"),
    ("brand", {"nom": "Lune", "ville": "Lyon"}, "J'ai découvert Lune à Lyon"),
    ("brand", {"nom": "Lune", "ville": ""}, "J'ai découvert Lune"),
    ("brand", {}, "J'ai découvert votre marque"),
    # Créateurs
    ("creator", {"marques_partenaires": ["sezane", "@rouje", "sezane"], "engagement_rate": 6},
     "J'ai vu tes collaborations avec @sezane et @rouje"),
    ("creator", {"marques_partenaires": ["sezane"]}, "J'ai vu ta collaboration avec @sezane"),
    ("creator", {"signaux": ["Code promo"], "engagement_rate": 5}, "J'ai vu que tu partages déjà des codes promo avec ta communauté"),
    ("creator", {"engagement_rate": "4.25", "posts_par_semaine": 5},
     "J'ai remarqué que ta communauté réagit beaucoup à tes publications, avec 4,3 % d'engagement"),
    ("creator", {"engagement_rate": 2, "posts_par_semaine": 2.5}, "J'ai vu que tu publies environ 3 fois par semaine"),
    ("creator", {"posts_par_semaine": 9}, "J'ai vu que tu publies presque tous les jours"),
    ("creator", {"part_reels": 75, "hashtags": ["skincare"]}, "J'ai vu que la plupart de tes dernières publications sont des Reels"),
    ("creator", {"hashtags": ["#love", "#Paris", "#peauSensible"]}, "J'ai découvert tes publications autour de #peausensible"),
    ("creator", {"hashtags": ["love"], "ville": "Nantes"}, "J'ai découvert ton contenu beauté sur Instagram, et j'ai vu que tu es à Nantes"),
    ("creator", {}, "J'ai découvert ton contenu beauté sur Instagram"),
]


@pytest.mark.parametrize("kind,fiche,attendu", CASES)
def test_accroche_rules(kind, fiche, attendu):
    out = seqs.accroche(kind, fiche, "Beauté")
    assert out == attendu
    assert not out.endswith(".") and "  " not in out
    assert not re.search(r"[\U0001F300-\U0001FAFF☀-➿]", out)                 # aucun emoji
    if kind == "brand":
        assert not re.search(r"\b(tu|ton|ta|tes)\b", out)                               # vouvoiement
    else:
        assert not re.search(r"\b(vous|votre|vos)\b", out)                              # tutoiement


def test_accroche_creator_without_label():
    assert seqs.accroche("creator", {}, "") == "J'ai découvert ton contenu sur Instagram"


def test_accroche_ia_always_wins():
    b = {"nom": "Maison Lune", "secteur": "mode", "cite_par_createurs": 4, "a_pub_meta": True,
         "accroche_ia": "  J'ai lu l'histoire de votre atelier lyonnais.  "}
    assert seqs.variables("brand", b)["accroche"] == "J'ai lu l'histoire de votre atelier lyonnais"
    c = {"instagram_handle": "lea", "nom": "Léa", "niche": "mode", "marques_partenaires": ["sezane"], "accroche_ia": "Ton dernier Reel m'a fait rire"}
    assert seqs.variables("creator", c)["accroche"] == "Ton dernier Reel m'a fait rire"
    # Vide ou blanc : on revient aux règles
    assert seqs.variables("brand", {**b, "accroche_ia": "  "})["accroche"].startswith("J'ai vu que Maison Lune a déjà collaboré")


def test_footer_brand_vs_creator():
    brand, creator = seqs.footer("brand"), seqs.footer("creator")
    assert brand == ("Votre adresse professionnelle a été trouvée ou déduite à partir de sources publiques (site, réseaux sociaux, registre des entreprises).\n"
                     "Si vous ne souhaitez plus recevoir de messages de Fitted, répondez simplement STOP.")
    assert creator == ("Tes coordonnées proviennent de ton profil public ou de ton site.\n"
                       "Si tu ne veux plus recevoir de messages de Fitted, réponds simplement STOP.")
    assert seqs.OPT_OUT in brand and seqs.OPT_OUT_CREATOR in creator and set(seqs.FOOTER_LINES) == set(brand.split("\n") + creator.split("\n"))
    body = seqs.with_footer("Bonjour,\n\nTexte.", CFG, opt_out=True, kind="creator")
    assert body == "Bonjour,\n\nTexte.\n\nDavid\nFitted\n\n" + creator
    assert seqs.with_footer("Texte", CFG, opt_out=True).endswith(brand)                       # marque par défaut
    assert "STOP" not in seqs.with_footer("Texte", {}, opt_out=False)


def test_footer_not_read_as_refusal():
    """Hormis le mot STOP, nos lignes de pied ne contiennent aucune tournure classée « négative » ou « positive »."""
    from outreach import replies
    for line in seqs.FOOTER_LINES:
        low = line.lower().replace("’", "'")
        neg = [p for p in getattr(replies, "NEGATIVE", []) if "stop" not in p and re.search(p, low)]
        pos = [p for p in getattr(replies, "POSITIVE", []) if re.search(p, low)]
        assert not neg and not pos, (line, neg, pos)


def test_empty_variables_do_not_break_sentences():
    v = seqs.variables("creator", {"instagram_handle": "x_y", "nom": "x_y"})
    assert v["prenom"] == "" and v["ville"] is None and v["abonnes"] == ""
    assert render("Salut {prenom},\n\n{accroche}. Des marques {domaine} pour toi.", v) == \
        "Salut,\n\nJ'ai découvert ton contenu sur Instagram. Des marques pour toi."
    vb = seqs.variables("brand", {"nom": "Lune"})
    assert render("Bonjour {prenom},\n\n{accroche}. Des créateurs {domaine} vérifiés pour {marque}.", vb) == \
        "Bonjour,\n\nJ'ai découvert Lune. Des créateurs vérifiés pour Lune."


# ── Dashboard : modèles et miroir JS de l'accroche ──────────────────────────
@pytest.fixture(scope="module")
def dashboard(tmp_path_factory):
    if not (shutil.which("node") and os.path.exists(ESBUILD)):
        pytest.skip("node ou esbuild indisponible")
    d = tmp_path_factory.mktemp("dash")
    (d / "cases.json").write_text(json.dumps([[k, f] for k, f, _ in CASES]))
    (d / "probe.mjs").write_text(f"""
import fs from 'fs'
import {{ TEMPLATES, render, countWords, sampleProspect, SAMPLE_PROFILES, accroche, variablesOf, footerFor, templatesFor, templateById }} from '{DASH}/src/lib/templates.js'
const cases = JSON.parse(fs.readFileSync('{d}/cases.json', 'utf8'))
const renders = []
for (const t of TEMPLATES) for (const prof of SAMPLE_PROFILES[t.cible]) for (const dom of [t.domaine || 'mode', 'vins', 'cliniques'])
  t.steps.forEach((st, i) => {{ const s = sampleProspect(t.cible, dom, prof.id); renders.push({{ id: t.id, cible: t.cible, canal: t.canal, i, subject: render(st.subject, s.vars), body: render(st.body, s.vars), words: countWords(render(st.body, s.vars)) }}) }})
const emptyVars = {{ prenom: '', nom: '', marque: 'Lune', domaine: '', ville: '', site: '', handle: '@x', accroche: 'J\\'ai découvert Lune', abonnes: '' }}
const empties = TEMPLATES.flatMap(t => t.steps.map(st => render(st.subject, emptyVars) + '\\n' + render(st.body, emptyVars)))
console.log(JSON.stringify({{
  templates: TEMPLATES.map(t => ({{ id: t.id, cible: t.cible, canal: t.canal, groupe: t.groupe, encadre: !!t.encadre, steps: t.steps }})),
  accroches: cases.map(([k, f]) => accroche(k, f, 'Beauté')),
  ia: variablesOf('brand', {{ nom: 'Lune', cite_par_createurs: 2, accroche_ia: 'Phrase IA.' }}).accroche,
  footers: [footerFor('brand'), footerFor('creator')],
  order: {{ vins: templatesFor('brand', 'vins').slice(0, 3).map(t => t.id), bijoux: templatesFor('creator', 'bijoux').filter(t => t.recommended).map(t => t.id) }},
  byId: templateById('marques-mode~bijoux'),
  renders, empties,
}}))
""")
    out = d / "probe.out.mjs"
    subprocess.run([ESBUILD, str(d / "probe.mjs"), "--bundle", "--format=esm", "--platform=node", "--loader:.js=jsx",
                    f"--outfile={out}", "--log-level=error"], check=True, cwd=DASH)
    return json.loads(subprocess.run(["node", str(out)], check=True, capture_output=True, text=True).stdout)


def test_js_accroche_is_an_exact_mirror(dashboard):
    assert dashboard["accroches"] == [a for _, _, a in CASES]
    assert dashboard["ia"] == "Phrase IA"
    assert dashboard["footers"] == [seqs.footer("brand"), seqs.footer("creator")]


def test_templates_cover_every_group(dashboard):
    from domains import GROUPS
    t = dashboard["templates"]
    for g in GROUPS:
        mine = [x for x in t if x["groupe"] == g]
        brand = [x for x in mine if x["cible"] == "brand" and x["canal"] == "email"]
        assert brand and all([s["delay_days"] for s in x["steps"]] == [0, 4, 10] for x in brand), g        # J0, J+4, J+14
        assert any(x["cible"] == "creator" and x["canal"] == "email" and len(x["steps"]) == 2 for x in mine), g
        assert any(x["cible"] == "creator" and x["canal"] == "instagram_dm" for x in mine), g
    encadres = {x["id"] for x in t if x["encadre"]}
    assert {"marques-sante", "marques-complements", "marques-alcool", "marques-finance"} <= encadres


def test_templates_follow_the_rules(dashboard):
    for r in dashboard["renders"]:
        body, where = r["body"], (r["id"], r["i"])
        if r["i"] == 0:
            assert r["words"] < 90, (where, r["words"])
        if r["canal"] == "instagram_dm":
            assert r["words"] <= 60 and "http" not in body and "www." not in body, where
        assert body.count("?") == 1 and body.rstrip().endswith("?"), where          # une seule question, à la fin
        assert not re.search(r"\s[,.]|\(\s|\s\)|\{|\}|\.\.|«\s*»", body), (where, body)
        assert not re.search(r"[\U0001F300-\U0001FAFF☀-➿]", body), where
        assert not re.search(r"\d+\s?%|x\s?\d|fois plus", body.replace("4,6 % d'engagement", "").replace("4,1 % d'engagement", "")), where
        if r["cible"] == "brand":
            assert not re.search(r"\b(tu|ton|ta|tes|toi)\b", body), where
            assert not re.search(r"\bje me permets\b|15 minutes|rendez-vous", body, re.I), where
        else:
            assert not re.search(r"\b(vous|votre|vos)\b", body), where
    for text in dashboard["empties"]:                                               # variables vides : aucune phrase cassée
        assert not re.search(r"\s[,.]|\(\s|\s\)|\{|\}|\b(?:à|de|pour)\s*[.?]|[a-z]\s{2,}\?", text), text


def test_encadres_never_promise(dashboard):
    for t in dashboard["templates"]:
        if t["encadre"]:
            text = " ".join(s["body"] for s in t["steps"]).lower()
            assert "promesse de résultat" in text or "sans promesse" in text or "relecture" in text or "relus" in text, t["id"]
            assert not re.search(r"garanti|efficace|résultats? (visibles|assurés)|guéri", text), t["id"]


def test_picker_order(dashboard):
    assert dashboard["order"]["vins"][:2] == ["marques-alcool", "marques-food"]
    assert dashboard["order"]["bijoux"] == ["createurs-mode", "dm-mode"]
    assert dashboard["byId"]["domaine"] == "bijoux" and dashboard["byId"]["nom"] == "Marques bijoux · premier contact"


# ── Rendu complet d'une étape, avec un vrai modèle du dashboard ──────────────
def _seq(target, canal, steps):
    return execute("INSERT INTO sequences (nom, target_type, canal, steps) VALUES ('S', %s, %s, %s) RETURNING *",
                   [target, canal, json.dumps(steps)])


def test_full_step_rendering_brand_and_creator(dashboard):
    tpl = {t["id"]: t for t in dashboard["templates"]}
    s = _seq("brand", "email", tpl["marques-mode"]["steps"])
    b = execute("INSERT INTO brands (nom, domaine, email_contact, secteur, status, prenom_decideur, a_pub_meta, nb_pubs_meta) "
                "VALUES ('Maison Lune', 'maisonlune.fr', 'hello@lune.fr', 'bijoux', 'qualified', 'Camille', TRUE, 4) RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, brand_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], b["id"]])
    m = FakeMailer()
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    mail = m.sent[0]
    body = mail.get_body(("plain",)).get_content().replace("\r\n", "\n").strip()
    assert mail["Subject"] == "créateurs bijoux pour Maison Lune"
    assert body.startswith("Bonjour Camille,\n\nJ'ai repéré 4 publicités en cours pour Maison Lune sur Instagram et Facebook. Une pièce")
    assert "Je vous envoie 3 profils pour Maison Lune ?\n\nDavid\nFitted\n\n" + seqs.footer("brand") in body
    assert body.endswith(seqs.OPT_OUT) and seqs.OPT_OUT_CREATOR not in body

    s2 = _seq("creator", "email", tpl["createurs-beaute"]["steps"])
    c = execute("INSERT INTO creators (instagram_handle, nom, email, niche, status, engagement_rate) "
                "VALUES ('ines.routine', 'Inès Morel', 'ines@exemple.fr', 'beaute', 'qualified', 4.6) RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, creator_id, next_send_at) VALUES (%s, %s, NOW())", [s2["id"], c["id"]])
    assert seqs.process_sequences(mailer=m, cfg=CFG, pause=(0, 0))["email"] == 1
    mail = m.sent[1]
    body = mail.get_body(("plain",)).get_content().replace("\r\n", "\n").strip()
    assert mail["Subject"] == "des marques beauté pour @ines.routine"
    assert body.startswith("Salut Inès,\n\nJ'ai remarqué que ta communauté réagit beaucoup à tes publications, avec 4,6 % d'engagement.")
    assert "Je t'envoie le lien ?\n\nDavid\nFitted\n\n" + seqs.footer("creator") in body
    assert body.endswith(seqs.OPT_OUT_CREATOR) and seqs.OPT_OUT not in body


def test_dm_step_has_no_footer(dashboard):
    tpl = {t["id"]: t for t in dashboard["templates"]}
    s = _seq("creator", "instagram_dm", tpl["dm-food"]["steps"])
    c = execute("INSERT INTO creators (instagram_handle, instagram_pk, nom, niche, status, ville) "
                "VALUES ('hugo.cuisine', '42', 'Hugo', 'food', 'qualified', 'Bordeaux') RETURNING *")
    execute("INSERT INTO prospect_sequences (sequence_id, creator_id, next_send_at) VALUES (%s, %s, NOW())", [s["id"], c["id"]])
    sent = []
    seqs.process_sequences(cfg=CFG, mailer=FakeMailer(), pause=(0, 0), dm_sender=lambda pk, text: sent.append(text) or "t1")
    assert sent == ["Salut Hugo ! J'ai découvert ton contenu food sur Instagram, et j'ai vu que tu es à Bordeaux. Chez Fitted, "
                    "on met en relation des profils comme le tien avec des marques food et des adresses près de chez toi. "
                    "C'est gratuit et tu choisis tes collabs. Je t'envoie le lien ?"]


# ── Matching : « quoi dire » ─────────────────────────────────────────────────
def _pitch(brand, creator):
    import importlib
    return importlib.import_module("routers.matching").pitch(brand, creator)


def test_pitch_adapts_to_group_and_stays_neutral():
    creator = {"instagram_handle": "lea.style", "nom": "Lea", "followers": 25000, "engagement_rate": 4.4, "ville": "Paris",
               "marques_partenaires": ["maisonlune", "rouje"]}
    p = _pitch({"nom": "Maison Lune", "secteur": "bijoux", "ville": "Paris", "instagram_handle": "maisonlune",
                "a_pub_meta": True, "est_ecommerce": True, "domaine": "maisonlune.fr"}, creator)
    b, c = p["brand"]["body"], p["creator"]["body"]
    assert p["brand"]["subject"] == "Un profil bijoux pour Maison Lune"
    assert "@lea.style, qui crée du contenu bijoux à Paris (25 000 abonnés, 4,4 % d'engagement)." in b
    assert "Ce profil a déjà parlé de Maison Lune" in b and "@rouje" in b and "basé à Paris, comme vous" in b
    assert "Reel d'essayage" in b and "Reel d'essayage" in c and p["conseil"]["moment"]
    assert "Tu as déjà parlé de cette marque" in c and "La marque investit déjà en publicité" in c
    for text in (b, c, p["brand"]["subject"]):
        assert not re.search(r"\b(créateur|créatrice|influenceur|influenceuse|ils|elles|eux|basée|intéressée?)\b", text, re.I), text
    assert b.rstrip().endswith("?") and c.rstrip().endswith("?")
    assert not p["conseil"]["encadre"]


def test_pitch_regulated_sectors_are_careful():
    creator = {"instagram_handle": "x.vin", "nom": "Sam"}
    for slug, word in [("vins", "Evin"), ("finance", "rendement"), ("pharmacie", "pédagogiques"), ("nutrition", "allégation")]:
        p = _pitch({"nom": "Domaine Bleu", "secteur": slug}, creator)
        assert p["conseil"]["encadre"] and word in p["brand"]["body"], slug
        assert "sans promesse de résultat" in p["brand"]["body"] and "pas de promesse de résultat" in p["creator"]["body"]
    other = _pitch({"nom": "Lune", "secteur": "inconnu"}, creator)
    assert "un Reel et quelques stories" in other["brand"]["body"] and not other["conseil"]["encadre"]
