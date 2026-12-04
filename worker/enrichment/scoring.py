"""Score 0-5 déterministe : chaque point correspond à un critère vérifiable dans la fiche.

Marque   : site web · email · e-commerce · pub Meta active · compte Instagram
Créateur : engagement ≥ 2 % · a déjà fait des partenariats · email · basé en France · ≥ 5 000 vues en moyenne
"""
import logging

from database import cursor

logger = logging.getLogger(__name__)

BRAND_SCORE = """(
    (domaine IS NOT NULL)::int
  + (COALESCE(email_decideur, email_contact) IS NOT NULL)::int
  + COALESCE(est_ecommerce, FALSE)::int
  + COALESCE(a_pub_meta, FALSE)::int
  + (instagram_handle IS NOT NULL)::int
)"""

CREATOR_SCORE = """(
    (COALESCE(engagement_rate, 0) >= 2)::int
  + (COALESCE(partenariats_count, 0) > 0)::int
  + (email IS NOT NULL)::int
  + COALESCE(pays = 'FR', FALSE)::int
  + (COALESCE(avg_views, 0) >= 5000)::int
)"""


def score_all() -> dict:
    """Recalcule les scores et qualifie les prospects joignables. Ne rétrograde jamais un statut."""
    with cursor() as cur:
        cur.execute(f"UPDATE brands SET score = {BRAND_SCORE}, scored_at = NOW() "
                    f"WHERE score IS DISTINCT FROM {BRAND_SCORE} OR scored_at IS NULL")
        brands = cur.rowcount
        cur.execute("UPDATE brands SET status = 'qualified' WHERE status = 'discovered' AND score >= 3 "
                    "AND (COALESCE(email_decideur, email_contact) IS NOT NULL OR instagram_handle IS NOT NULL)")
        cur.execute(f"UPDATE creators SET score = {CREATOR_SCORE}, scored_at = NOW() "
                    f"WHERE score IS DISTINCT FROM {CREATOR_SCORE} OR scored_at IS NULL")
        creators = cur.rowcount
        cur.execute("UPDATE creators SET status = 'qualified' WHERE status = 'discovered' AND score >= 3")
    if brands or creators:
        logger.info(f"Scores recalculés : {brands} marques, {creators} créateurs")
    return {"brands": brands, "creators": creators}
