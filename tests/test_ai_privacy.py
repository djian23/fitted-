from enrichment.ai import _card, scrub


def test_bio_is_scrubbed_before_ai():
    card = _card("creator", {"id": 1, "bio": "Mode · Paris · lea.style@gmail.com · 06 12 34 56 78 · www.lea-shop.fr", "email": "x@y.fr"})
    assert "gmail" not in card["bio"] and "06 12" not in card["bio"] and "lea-shop" not in card["bio"]
    assert card["bio"].startswith("Mode · Paris") and "email" not in card
    assert scrub("maman de 2 · 4.5k abonnés") == "maman de 2 · 4.5k abonnés"
