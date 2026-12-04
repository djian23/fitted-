"""Démo de la boîte mail : deux boîtes fictives (domaine .example) et une trentaine d'emails reçus de tous les types,
plus quelques envois. Aucun appel réseau, aucune donnée réelle. Appelé une fois par demo.seed()."""
import json
from datetime import datetime, timedelta, timezone

DOMAIN = "fitted.example"
ACCOUNTS = [("equipe@fitted.example", "Équipe", True, "L'équipe Fitted\nfitted.example"),
            ("hugo@fitted.example", "Hugo", False, "Hugo · Fitted\nfitted.example")]

# (catégorie, expéditeur, nom, objet, texte, il y a (jours, heures), boîtes, lu, archivé, pièces jointes)
MAILS = [
    ("nouveau", "julie@atelier-nord.example", "Julie Fictive", "Partenariat créateurs pour notre marque",
     "Bonjour,\n\nNous sommes une petite marque de prêt-à-porter lyonnaise et nous cherchons des créatrices pour notre "
     "collection d'été. Pouvez-vous nous dire comment vous travaillez et quels sont vos tarifs ?\n\nBelle journée,\nJulie",
     (0, 2), "both", False, False, [("brief-collection-ete.pdf", 284_000)]),
    ("nouveau", "bonjour@maison-ambre.example", "Maison Ambre", "Demande d'information",
     "Bonjour, une amie nous a parlé de Fitted. Nous lançons une gamme de bougies en mars : est-ce que vous avez des "
     "créateurs dans l'univers maison et déco ?\n\nMerci, Clémence", (0, 6), "equipe", False, False, []),
    ("nouveau", "lea.voyage@mail.example", "Léa Voyage", "Je voudrais rejoindre Fitted",
     "Coucou ! Je suis créatrice voyage (18 000 abonnés), je voudrais savoir comment m'inscrire chez vous.",
     (1, 3), "hugo", False, False, [("media-kit.pdf", 1_200_000), ("stats-audience.png", 342_000)]),
    ("nouveau", "contact@cafe-griotte.example", "Café Griotte", "Collaboration pour notre ouverture",
     "Bonjour, nous ouvrons un deuxième café à Bordeaux le mois prochain. Auriez-vous des créateurs food sur place ?",
     (2, 1), "both", True, False, []),
    ("nouveau", "marc@studio-ouest.example", "Marc Fictif", "Question sur votre offre",
     "Bonjour, combien coûte une campagne avec cinq micro-influenceurs ? Merci d'avance.", (4, 5), "equipe", True, False, []),
    ("nouveau", "ines.fit@mail.example", "Inès", "Collab sport ?",
     "Hello, je fais du contenu running et yoga. Vous cherchez des profils sport en ce moment ?", (9, 2), "hugo", True, True, []),
    ("automatique", "sophie@boutique-lin.example", "Sophie", "Réponse automatique : Des créateurs pour Boutique Lin",
     "Bonjour, je suis absente jusqu'au 15 du mois, avec un accès limité à mes emails. Je vous répondrai à mon retour.",
     (0, 9), "equipe", False, False, []),
    ("automatique", "direction@epicerie-sel.example", "Direction", "Absence du bureau",
     "Merci pour votre message. Je suis en congés, de retour lundi.", (3, 4), "equipe", True, False, []),
    ("automatique", "presse@maison-orme.example", "Service presse", "Automatic reply: Fitted",
     "Thank you for your email. I am out of the office until next week.", (6, 2), "hugo", True, False, []),
    ("automatique", "hello@atelier-dune.example", "Atelier Dune", "Réponse automatique",
     "Bonjour ! Nous avons bien reçu votre message et revenons vers vous sous 48 h.", (12, 6), "equipe", True, True, []),
    ("rejet", f"mailer-daemon@mx.{DOMAIN}", "Mail Delivery System", "Undelivered Mail Returned to Sender",
     "Delivery to the following recipient failed permanently:\n\n    contact@maison-fermee.example\n\n"
     "Status: 5.1.1 (address not found)", (1, 8), "equipe", False, False, []),
    ("rejet", f"postmaster@mx.{DOMAIN}", "Postmaster", "Échec de la remise du message",
     "Votre message n'a pas pu être remis à hello@ancienne-marque.example : la boîte n'existe pas.", (5, 3), "hugo", True, False, []),
    ("rejet", f"mailer-daemon@mx.{DOMAIN}", "Mail Delivery System", "Delivery Status Notification (Delay)",
     "Message delivery is delayed. Status 4.2.2 : the recipient's mailbox is full. We will keep trying.",
     (8, 1), "equipe", True, True, []),
    ("notification", "no-reply@banque-pro.example", "Banque Pro", "Votre relevé de compte est disponible",
     "Votre relevé du mois est disponible dans votre espace client.", (0, 4), "equipe", False, False, []),
    ("notification", "newsletter@media-mode.example", "Média Mode", "Les tendances de la semaine",
     "Au programme cette semaine : les marques qui montent, cinq créatrices à suivre et notre dossier sur l'UGC.",
     (1, 1), "both", False, False, []),
    ("notification", "alertes@outil-stats.example", "Outil Stats", "Alerte : pic de visites sur votre site",
     "Votre site a reçu 3 fois plus de visites que d'habitude hier.", (2, 7), "hugo", True, False, []),
    ("notification", "facturation@hebergeur.example", "Hébergeur", "Votre facture est disponible",
     "La facture de votre abonnement mensuel est disponible.", (3, 2), "equipe", True, False, [("facture.pdf", 48_000)]),
    ("notification", "calendar-notification@agenda.example", "Agenda", "Invitation : Point équipe (jeudi 10 h)",
     "Hugo vous invite à « Point équipe », jeudi à 10 h.", (4, 1), "equipe", True, False, [("invite.ics", 1_800)]),
    ("notification", "noreply@reseau-pro.example", "Réseau pro", "Vous avez 4 nouvelles notifications",
     "Quatre personnes ont consulté votre profil cette semaine.", (7, 3), "hugo", True, True, []),
    ("notification", "news@salon-createurs.example", "Salon des créateurs", "Dernières places pour le salon",
     "Il reste quelques stands pour l'édition de printemps. Réservez avant vendredi.", (10, 5), "equipe", True, False, []),
    ("autre", f"hugo@{DOMAIN}", "Hugo", "Lead à regarder",
     "Salut, regarde le message de l'Atelier Nord, ça a l'air sérieux. On en parle demain ?", (0, 1), "equipe", False, False, []),
    ("autre", "inconnu@boite-vide.example", None, "(sans objet)", "", (13, 2), "equipe", True, False, []),
]


def seed(cur, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    ago = lambda d, h=0: now - timedelta(days=d, hours=h)
    ids = {}
    for email, label, default, signature in ACCOUNTS:
        cur.execute("""INSERT INTO mail_accounts (email, label, mode, from_name, signature, daily_limit, is_default,
                                                  connected_at, last_poll_at, backfilled_at)
                       VALUES (%s, %s, 'google', %s, %s, 40, %s, %s, %s, %s) RETURNING id""",
                    [email, label, f"{label} · Fitted" if not default else "Fitted", signature, default, ago(40), ago(0, 0),
                     ago(39)])
        ids[label] = cur.fetchone()["id"]
    equipe, hugo = ids["Équipe"], ids["Hugo"]
    boxes = {"equipe": [equipe], "hugo": [hugo], "both": [equipe, hugo]}

    # Quelques conversations passent par la boîte de Hugo (filtre « Boîte » des deux vues)
    cur.execute("""SELECT DISTINCT brand_id FROM messages WHERE type = 'email' AND brand_id IS NOT NULL
                   ORDER BY brand_id LIMIT 3""")
    for r in cur.fetchall():
        cur.execute("""UPDATE messages SET mail_account_id = %s,
                              from_email = CASE WHEN direction = 'outbound' THEN %s ELSE from_email END,
                              to_email = CASE WHEN direction = 'inbound' THEN %s ELSE to_email END
                       WHERE brand_id = %s AND type = 'email'""", [hugo, f"hugo@{DOMAIN}", f"hugo@{DOMAIN}", r["brand_id"]])
    cur.execute(f"""UPDATE messages SET mail_account_id = %s WHERE type = 'email' AND mail_account_id IS NULL
                    AND (from_email = 'equipe@{DOMAIN}' OR to_email = 'equipe@{DOMAIN}')""", [equipe])

    def row(account, ext, **f):
        cols = {"account_id": account, "external_id": ext, **f}
        cur.execute(f"INSERT INTO mailbox ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT DO NOTHING",
                    [json.dumps(v) if k == "attachments" else v for k, v in cols.items()])

    # Réponses de prospects : les emails reçus déjà présents dans les conversations
    cur.execute("""SELECT m.*, b.nom, b.prenom_decideur, COALESCE(b.email_decideur, b.email_contact, c.email) AS fiche_email
                   FROM messages m LEFT JOIN brands b ON b.id = m.brand_id LEFT JOIN creators c ON c.id = m.creator_id
                   WHERE m.direction = 'inbound' AND m.type = 'email' ORDER BY m.created_at DESC LIMIT 12""")
    for i, m in enumerate(cur.fetchall()):
        sender = m["from_email"] if m["from_email"] and not m["from_email"].endswith(f"@{DOMAIN}") else \
            m["fiche_email"] or f"contact{i}@marque.example"
        ext = m["external_id"] or f"<demo-reponse-{i}@{DOMAIN}>"
        if not m["external_id"]:
            cur.execute("UPDATE messages SET external_id = %s WHERE id = %s", [ext, m["id"]])
        cat = {"auto": "automatique", "bounce": "rejet"}.get(m["sentiment"] or "", "prospect")
        acc = m["mail_account_id"] or equipe
        row(acc, ext, from_email=sender,
            from_name=m["prenom_decideur"] or m["nom"], to_emails=[f"hugo@{DOMAIN}" if acc == hugo else f"equipe@{DOMAIN}"],
            subject=m["subject"], body=m["body"], received_at=m["sent_at"] or m["created_at"], category=cat,
            message_id=m["id"], brand_id=m["brand_id"], creator_id=m["creator_id"],
            read_at=None if i < 3 else ago(0), attachments=[])

    # Tous les autres types
    for n, (cat, sender, name, subject, text, (d, h), where, read, archived, files) in enumerate(MAILS):
        for acc in boxes[where]:
            row(acc, f"<demo-boite-{n}@{sender.split('@')[1]}>", from_email=sender, from_name=name,
                to_emails=[f"equipe@{DOMAIN}" if acc == equipe else f"hugo@{DOMAIN}"], subject=subject, body=text,
                received_at=ago(d, h), category=cat, read_at=ago(d) if read else None,
                archived_at=ago(d) if archived else None,
                attachments=[{"name": f, "size": s, "type": "application/octet-stream"} for f, s in files])

    # Une réponse déjà envoyée à un inconnu, depuis la boîte de Hugo (onglet « Envoyés »)
    ext = f"<demo-boite-5@mail.example>"
    cur.execute("""INSERT INTO messages (type, direction, status, subject, body, external_id, from_email, to_email,
                                         sentiment, sent_at, created_at, handled_at, mail_account_id)
                   VALUES ('email', 'inbound', 'received', 'Collab sport ?', %s, %s, 'ines.fit@mail.example', %s,
                           'neutral', %s, %s, %s, %s) RETURNING id""",
                [MAILS[5][4], ext, f"hugo@{DOMAIN}", ago(9, 2), ago(9, 2), ago(9), hugo])
    target = cur.fetchone()["id"]
    cur.execute("UPDATE mailbox SET message_id = %s WHERE external_id = %s", [target, ext])
    cur.execute("""INSERT INTO messages (type, direction, status, subject, body, to_email, from_email, reply_to, external_id,
                                         sent_at, created_at, mail_account_id)
                   VALUES ('email', 'outbound', 'sent', 'Re: Collab sport ?', %s, 'ines.fit@mail.example', %s, %s, %s, %s, %s, %s)""",
                ["Salut Inès,\n\nOui, on cherche des profils sport en ce moment ! Je t'envoie le lien pour créer ton profil.\n\nHugo",
                 f"hugo@{DOMAIN}", target, f"<demo-envoi-ines@{DOMAIN}>", ago(8, 22), ago(8, 22), hugo])
