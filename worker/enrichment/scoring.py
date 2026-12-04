"""Score sur 100, calculé en base par les fonctions brand_score / creator_score (api/schema.sql).

Marque    : joignable (30) · boutique en ligne (20) · publicité Meta (20) · audience Instagram (12) · profil (18)
            + citée par des créateurs (jusqu'à 12) + signaux repérés (jusqu'à 10), plafonné à 100
Créateur  : audience (taille micro 15 · engagement 25 · vues 10 · actif 10 · régularité 5)
            + joignable (15 avec un email, sinon 4 avec un site ou un lien en bio) · partenariats (10) · France (5) · niche (5)
            + signaux repérés (jusqu'à 10), plafonné à 100.
            La partie audience est calculée pour Instagram et pour TikTok, et la meilleure des deux compte :
            un créateur TikTok seul est noté sur ses chiffres TikTok, un créateur présent sur les deux réseaux
            sur son meilleur réseau. TikTok : engagement = médiane (j'aime + commentaires + partages) / vues,
            25 points dès 10 % ; vues moyennes ≥ 50 % des abonnés → 10, ≥ 15 % → 5 (voir creator_score_base).
Quand l'IA a analysé la fiche, son avis compte pour 40 % du score.
"""
import logging

from database import cursor

logger = logging.getLogger(__name__)

QUALIFY_AT = 40   # score à partir duquel un prospect joignable passe « Qualifié »


def score_all() -> dict:
    """Recalcule les scores et qualifie les prospects joignables. Ne rétrograde jamais un statut."""
    with cursor() as cur:
        # Marques déjà citées en collaboration par des créateurs de la base : elles travaillent déjà avec l'influence.
        cur.execute("""
            UPDATE brands b SET cite_par_createurs = x.n FROM (
              SELECT b2.id, COUNT(c.id) AS n FROM brands b2
              LEFT JOIN creators c ON b2.instagram_handle IS NOT NULL AND lower(b2.instagram_handle) = ANY(c.marques_partenaires)
              GROUP BY b2.id) x
            WHERE b.id = x.id AND b.cite_par_createurs IS DISTINCT FROM x.n""")
        cur.execute("UPDATE brands b SET score = brand_score(b), scored_at = NOW() "
                    "WHERE b.score IS DISTINCT FROM brand_score(b) OR b.scored_at IS NULL")
        brands = cur.rowcount
        cur.execute("UPDATE brands SET status = 'qualified' WHERE status = 'discovered' AND score >= %s "
                    "AND (COALESCE(email_decideur, email_contact) IS NOT NULL OR instagram_handle IS NOT NULL)",
                    [QUALIFY_AT])
        cur.execute("UPDATE creators c SET score = creator_score(c), scored_at = NOW() "
                    "WHERE c.score IS DISTINCT FROM creator_score(c) OR c.scored_at IS NULL")
        creators = cur.rowcount
        cur.execute("UPDATE creators SET status = 'qualified' WHERE status = 'discovered' AND score >= %s", [QUALIFY_AT])
    if brands or creators:
        logger.info(f"Scores recalculés : {brands} marques, {creators} créateurs")
    return {"brands": brands, "creators": creators}
