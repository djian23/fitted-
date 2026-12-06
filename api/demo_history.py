"""Mode démo : un an d'historique fictif, pour que les vues par mois et par année aient quelque chose à montrer.

Ajoute des marques et des créateurs trouvés tout au long des 12 derniers mois par chaque outil (Instagram, TikTok,
LinkedIn, Google Maps, Meta, registre, formulaire), les messages envoyés et les réponses de chaque mois sur chaque canal
(email, LinkedIn, DM Instagram, DM TikTok, WhatsApp ; activité en hausse au fil de l'année), et des contrats signés
presque chaque mois avec leur montant.
Tout est inventé : domaines en .example, comptes en .demo, aucune personne réelle.
"""
import hashlib
import json
import random
from datetime import timedelta

PREFIXES = ["Atelier", "Maison", "Studio", "Comptoir", "Les Jardins de", "Belle", "Petite", "Nord", "Origine", "Rive"]
NOUNS = ["Lin", "Sauge", "Argile", "Corail", "Ambre", "Cèdre", "Opale", "Rivage", "Mistral", "Lune", "Iris", "Ocre",
         "Sel", "Givre", "Brume", "Olive", "Jade", "Figue", "Velours", "Écume"]
DOMAINES = ["mode", "beaute", "bijoux", "food", "maison", "sport", "bienetre", "lifestyle", "famille", "animaux"]
VILLES = ["Paris", "Lyon", "Marseille", "Bordeaux", "Nantes", "Lille", "Toulouse", "Rennes", "Nice", "Montpellier"]
SOURCES = ["instagram", "linkedin", "google_maps", "meta_ads", "registre", "formulaire", "manuel"]
SOURCE_WEIGHTS = [5, 4, 4, 3, 3, 1, 1]
NOMS = ["Roux", "Morel", "Garnier", "Faure", "Lambert", "Bonnet", "Fontaine", "Mercier"]
ROLES = ["Fondatrice", "Directrice marketing", "Fondateur", "Responsable e-commerce", "Responsable communication"]
ACCOUNT = {"linkedin": "demo-linkedin", "instagram_dm": "demo-instagram", "whatsapp": "demo-whatsapp"}
FIRST_MSG = {
    "email": "Bonjour,\n\nPremier contact (démo).",
    "linkedin": "Bonjour {prenom}, je travaille avec des marques françaises et leurs créatrices. Ravie d'échanger ici.",
    "instagram_dm": "Coucou ! Ton contenu est top. Fitted propose des collabs rémunérées avec des marques françaises, "
                    "ça te dit que je t'en dise plus ?",
    "tiktok_dm": "Salut ! J'adore tes vidéos. On lance des collaborations rémunérées avec des marques françaises via "
                 "Fitted, ça te dit ?",
    "whatsapp": "Bonjour {prenom}, je me permets de vous écrire ici après mon email : je peux vous envoyer trois "
                "profils de créatrices cette semaine.",
}
FOLLOW_MSG = {
    "email": "Bonjour,\n\nPetite relance (démo).",
    "linkedin": "Merci pour la mise en relation, {prenom}. Voulez-vous que je vous envoie trois profils de créatrices ?",
    "instagram_dm": "Je me permets de te relancer : l'inscription est gratuite, je t'envoie le lien ?",
    "tiktok_dm": "Petite relance : tu serais partant(e) pour une première collab ?",
    "whatsapp": "Je reviens vers vous : souhaitez-vous recevoir la sélection ?",
}
CH_REPLIES = {
    "linkedin": {"positive": "Bonjour, avec plaisir, envoyez-moi les profils ici.",
                 "neutral": "Bonjour, quels sont vos tarifs ?", "negative": "Merci, mais pas pour le moment."},
    "instagram_dm": {"positive": "Oui carrément, envoie-moi le lien !", "neutral": "C'est payé comment ?",
                     "negative": "Merci mais je ne fais pas de collabs en ce moment."},
    "whatsapp": {"positive": "Oui, envoyez-moi la sélection, merci !", "neutral": "Vous pouvez m'appeler demain ?",
                 "negative": "Non merci."},
}
FIRST = ["Camille", "Léa", "Inès", "Hugo", "Manon", "Jade", "Louis", "Chloé", "Sacha", "Emma", "Noé", "Zoé"]
REPLIES = {
    "positive": "Bonjour, merci pour votre message, le sujet nous intéresse. Pouvez-vous nous envoyer quelques profils ?",
    "neutral": "Bonjour, pouvez-vous m'en dire plus sur vos tarifs et la façon dont vous sélectionnez les créateurs ?",
    "negative": "Bonjour, merci mais ce n'est pas le moment pour nous. Bonne continuation.",
}


def _slug(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return "".join(ch for ch in t if ch.isalnum())


def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def seed_history(cur, now):
    rng = random.Random(2026)
    ago = lambda d, h=0: now - timedelta(days=d, hours=h)
    names = [f"{p} {n}" for p in PREFIXES for n in NOUNS]
    rng.shuffle(names)

    # ── Marques trouvées au fil de l'année (plus anciennes = plus avancées dans le pipeline) ──
    brands = []
    for i in range(72):
        # Activité en hausse au fil de l'année : plus de prospects récents que d'anciens.
        days = 20 + int(340 * rng.random() ** 1.3)
        nom = names[i]
        slug = _slug(nom) + "-h"
        if i < 13:                     # au moins un client signé par mois sur l'année écoulée
            days, status = 28 + 27 * i + rng.randint(0, 6), "signed"
        elif days > 200:
            status = rng.choices(["signed", "lost", "contacted", "replied", "meeting"], [3, 4, 3, 2, 1])[0]
        elif days > 90:
            status = rng.choices(["signed", "lost", "contacted", "replied", "meeting", "qualified"], [2, 2, 4, 2, 2, 2])[0]
        else:
            status = rng.choices(["contacted", "qualified", "replied", "discovered", "meeting"], [4, 3, 2, 2, 1])[0]
        dom = rng.choice(DOMAINES)
        source = rng.choices(SOURCES, SOURCE_WEIGHTS)[0]
        prenom, nom_dec = rng.choice(FIRST), rng.choice(NOMS)
        montant = rng.choice([1500, 2400, 3000, 4500, 6000, 8000, 12000]) if status in ("signed", "meeting", "replied") else None
        cur.execute(
            "INSERT INTO brands (nom, domaine, instagram_handle, email_contact, secteur, ville, source, status, score, "
            "est_ecommerce, a_pub_meta, montant_estime, commission_pct, prenom_decideur, nom_decideur, linkedin_url, "
            "whatsapp, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            [nom, f"{slug}.example", f"{slug}.demo", f"contact@{slug}.example", dom, rng.choice(VILLES), source,
             status, rng.randint(38, 92), rng.random() < 0.7, source == "meta_ads" or rng.random() < 0.3, montant,
             20 if montant else None, prenom if source in ("linkedin", "registre") or i % 2 else None,
             nom_dec if source in ("linkedin", "registre") or i % 2 else None,
             f"https://www.linkedin.com/company/{slug}-demo/" if source == "linkedin" or i % 3 == 0 else None,
             "+3360000%04d" % (1000 + i) if i % 4 == 0 else None, ago(days), ago(max(days - 30, 1))])
        bid = cur.fetchone()["id"]
        if source == "linkedin":                  # décideur trouvé sur LinkedIn, devenu contact principal
            cur.execute("INSERT INTO contacts (brand_id, nom, role, linkedin, source, principal, created_at) "
                        "VALUES (%s, %s, %s, %s, 'linkedin', TRUE, %s)",
                        [bid, f"{prenom} {nom_dec}", rng.choice(ROLES),
                         f"https://www.linkedin.com/in/{_slug(prenom)}-{slug}-demo/", ago(days)])
        # canal du premier contact : LinkedIn pour les marques trouvées sur LinkedIn, sinon surtout l'email
        # (WhatsApp seulement si la marque a publié un numéro)
        channel = "linkedin" if source == "linkedin" else "whatsapp" if i % 4 == 0 and rng.random() < 0.45 \
            else rng.choices(["email", "linkedin"], [7, 2])[0]
        brands.append({"id": bid, "nom": nom, "slug": slug, "days": days, "status": status, "montant": montant,
                       "channel": channel, "prenom": prenom})

    # ── Créateurs trouvés au fil de l'année ──
    creators = []
    for i in range(54):
        days = 15 + int(345 * rng.random() ** 1.3)
        prenom = FIRST[i % len(FIRST)]
        handle = f"{_slug(prenom)}.{rng.choice(DOMAINES)}{i}.demo"
        status = rng.choices(["registered", "contacted", "replied", "qualified", "lost"], [4, 4, 2, 2, 2])[0] if days > 60 \
            else rng.choices(["contacted", "qualified", "discovered", "replied"], [3, 3, 2, 1])[0]
        tiktok = i % 3 == 1                       # un créateur sur trois trouvé par la source TikTok
        fol = rng.randint(6000, 95000)
        cur.execute(
            "INSERT INTO creators (instagram_handle, tiktok_handle, tiktok_url, tiktok_followers, source, nom, niche, "
            "followers, engagement_rate, ville, pays, email, status, score, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'FR', %s, %s, %s, %s, %s) RETURNING id",
            [None if tiktok else handle, handle if tiktok or i % 4 == 0 else None,
             f"https://www.tiktok.com/@{handle}" if tiktok or i % 4 == 0 else None, fol if tiktok else None,
             "tiktok" if tiktok else "instagram", prenom, rng.choice(DOMAINES), None if tiktok else fol,
             round(rng.uniform(1.5, 7.5), 1), rng.choice(VILLES),
             f"{handle.replace('.demo', '')}@mail.example" if not tiktok or i % 2 else None, status, rng.randint(40, 90),
             ago(days), ago(max(days - 20, 1))])
        channel = "tiktok_dm" if tiktok else rng.choices(["instagram_dm", "email"], [5, 4])[0]
        creators.append({"id": cur.fetchone()["id"], "days": days, "status": status, "channel": channel, "prenom": prenom})

    # ── Messages envoyés et réponses : chaque prospect contacté reçoit 1 à 3 messages sur son canal (parfois une
    #    relance sur un second canal), certains répondent sur le canal où ils ont été joints ──
    def send(col, p, channel, days, step):
        first = step == 1
        body = (FIRST_MSG if first else FOLLOW_MSG)[channel].format(prenom=p["prenom"])
        cur.execute(f"INSERT INTO messages (type, direction, status, {col}, step, subject, body, to_email, account_id, "
                    "variant, sent_at, created_at) VALUES (%s, 'outbound', 'sent', %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    [channel, p["id"], step,
                     ("Des créateurs vérifiés pour vous" if first else "Re: Des créateurs vérifiés pour vous") if channel == "email" else None,
                     body, "contact@demo.example" if channel == "email" else None, ACCOUNT.get(channel),
                     ("invitation" if first else "message") if channel == "linkedin" else None, ago(days, 2), ago(days, 2)])

    def reply(col, p, channel, days, sentiment):
        if channel == "tiktok_dm":            # réponse lue dans l'appli TikTok : le statut du créateur suffit
            return
        body = REPLIES[sentiment] if channel == "email" else CH_REPLIES[channel][sentiment]
        cur.execute(f"INSERT INTO messages (type, direction, status, {col}, subject, body, sentiment, account_id, sent_at, "
                    "created_at, handled_at) VALUES (%s, 'inbound', 'received', %s, %s, %s, %s, %s, %s, %s, %s)",
                    [channel, p["id"], "Re: Des créateurs vérifiés pour vous" if channel == "email" else None, body, sentiment,
                     ACCOUNT.get(channel), ago(days), ago(days), ago(days - 1)])

    second = {"email": "linkedin", "linkedin": "email", "whatsapp": "email", "instagram_dm": "email",
              "tiktok_dm": "tiktok_dm"}
    for col, rows, replied in (("brand_id", brands, ("replied", "meeting", "signed", "lost")),
                               ("creator_id", creators, ("replied", "registered", "lost"))):
        for p in rows:
            if p["status"] in ("discovered", "qualified"):
                continue
            first = max(p["days"] - rng.randint(1, 6), 3)
            steps = rng.randint(1, 3)
            channel = p["channel"]
            for s in range(steps):
                # dernière relance parfois sur un second canal (séquence multicanale)
                ch = second[channel] if s and s == steps - 1 and rng.random() < 0.3 else channel
                if first - s * 5 > 1:
                    send(col, p, ch, first - s * 5, s + 1)
            if p["status"] in replied and first - 2 > 1:
                sentiment = "negative" if p["status"] == "lost" else rng.choice(["positive", "positive", "neutral"])
                reply(col, p, channel, first - 2, sentiment)

    # ── Contrats signés presque chaque mois, avec montant et commission ──
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()
    signed = [b for b in brands if b["status"] == "signed" and b["montant"]]
    for k, b in enumerate(signed):
        sent_days = max(b["days"] - rng.randint(10, 25), 4)
        signed_days = max(sent_days - rng.randint(1, 6), 1)
        tripartite = k % 3 == 2 and creators
        creator = creators[k % len(creators)] if tripartite else None
        titre = ("Contrat de collaboration commerciale Créateur · " if tripartite else "Contrat de partenariat Marque × Fitted · ") + b["nom"]
        body = f"# {titre}\n\nContrat fictif généré pour la démonstration.\n\nMontant : {_fmt(b['montant'])} € HT."
        variables = {"marque.nom": b["nom"], "montant": _fmt(b["montant"]), "commission": "20"}
        if tripartite:
            variables["campagne.budget"] = _fmt(b["montant"])
        cur.execute(
            "INSERT INTO contracts (kind, brand_id, creator_id, titre, body, variables, parties, sha256, status, "
            "created_at, sent_at, signed_at, expires_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, '[]', %s, 'signed', %s, %s, %s, %s) RETURNING id",
            ["tripartite" if tripartite else "marque", b["id"], creator["id"] if creator else None, titre, body,
             json.dumps(variables), h(body), ago(sent_days + 1), ago(sent_days), ago(signed_days), ago(sent_days) + timedelta(days=30)])
        cid = cur.fetchone()["id"]
        roles = [("fitted", "Alex Martin", "contrats@fitted.example"), ("marque", "Direction " + b["nom"], f"direction@{b['slug']}.example")]
        if tripartite:
            roles.append(("createur", "Créateur démo", "createur@mail.example"))
        for i, (role, nom, mail) in enumerate(roles):
            cur.execute("INSERT INTO contract_signers (contract_id, role, ordre, nom, email, token_hash, status, signed_at, "
                        "nom_saisi, method) VALUES (%s, %s, %s, %s, %s, %s, 'signed', %s, %s, %s)",
                        [cid, role, i, nom, mail, h(f"demo-hist-{cid}-{i}"), ago(signed_days, i), nom,
                         "crm" if role == "fitted" else "email_otp"])
        for t, d in (("created", sent_days + 1), ("sent", sent_days), ("completed", signed_days)):
            cur.execute("INSERT INTO contract_events (contract_id, type, detail, created_at) VALUES (%s, %s, %s, %s)",
                        [cid, t, "Historique de démonstration", ago(d)])
