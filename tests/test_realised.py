"""Contrats réalisés (signés) : montants, commission Fitted, filtre par année ; historique de démo sur un an."""
import json
from datetime import datetime, timedelta, timezone

import psycopg2
import pytest
from fastapi.testclient import TestClient

import os
import main
from db import execute

H = {"x-api-key": "test-key"}
D = {"x-demo": "1"}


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


def brand(nom, **kw):
    data = {"nom": nom, "domaine": f"{nom.lower().replace(' ', '')}.example", "status": "signed", **kw}
    cols = list(data)
    return execute(f"INSERT INTO brands ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) RETURNING *", list(data.values()))


def contract(brand_id, status="signed", variables=None, sent=None, signed=None):
    return execute(
        "INSERT INTO contracts (kind, brand_id, titre, body, variables, status, sent_at, signed_at) "
        "VALUES ('marque', %s, 'Contrat test', 'Texte', %s, %s, %s, %s) RETURNING *",
        [brand_id, json.dumps(variables or {}), status, sent, signed])


def test_realised_amounts_commission_and_year(c):
    a = brand("Maison Alpha", montant_estime=3000, commission_pct=25)
    b = brand("Maison Beta", montant_estime=4500, commission_pct=20)
    t = datetime(2025, 3, 10, 12, tzinfo=timezone.utc)
    # Montant et commission du contrat priment sur la fiche (formats français acceptés)
    contract(a["id"], variables={"montant": "12 000", "commission": "15"}, sent=t, signed=t + timedelta(days=3))
    # Sans montant dans le contrat : celui de la fiche marque
    contract(b["id"], sent=t.replace(year=2026), signed=t.replace(year=2026) + timedelta(days=1))
    contract(b["id"], status="sent", variables={"montant": "99 999"}, sent=t)            # pas encore signé : ignoré

    r = c.get("/api/contracts/realises").json()
    assert r["years"] == [2026, 2025]
    assert r["totals"] == {"count": 2, "montant": 16500, "commission": 2700, "avg_days": 2.0, "brands": 2, "creators": 0}
    alpha = next(x for x in r["data"] if x["brand_id"] == str(a["id"]))
    assert (alpha["montant"], alpha["commission_pct"], alpha["commission"], alpha["jours_pour_signer"]) == (12000, 15, 1800, 3.0)
    assert r["data"][0]["brand_nom"] == "Maison Beta"                                   # le plus récent d'abord

    y = c.get("/api/contracts/realises?year=2025").json()
    assert y["totals"]["count"] == 1 and y["totals"]["montant"] == 12000
    assert y["monthly"] == [{"annee": 2025, "mois": 3, "n": 1, "montant": 12000, "commission": 1800}]
    assert c.get("/api/contracts/realises?year=2024").json()["totals"]["count"] == 0
    assert c.get("/api/contracts/realises?year=abc").status_code == 422


def test_demo_history_covers_the_whole_year(c):
    c.post("/api/demo/reset", headers=D)
    r = c.get("/api/contracts/realises", headers=D).json()
    assert r["totals"]["count"] >= 13 and r["totals"]["montant"] > 0 and r["totals"]["commission"] > 0
    assert len({(m["annee"], m["mois"]) for m in r["monthly"]}) >= 11               # des signatures presque chaque mois
    assert all(x["montant"] and x["commission"] for x in r["data"])
    # Des emails envoyés chaque mois de l'année écoulée
    for offset in range(1, 12):                                                   # 1 = le mois dernier
        s = c.get(f"/api/stats?period=month&offset={offset}", headers=D).json()
        assert s["email"]["sent"] > 0, offset
    # La démo reste séparée : les vraies données ne voient rien
    assert c.get("/api/contracts/realises").json()["totals"]["count"] == 0


def test_dashboard_blocks_follow_the_period(c):
    """Entonnoirs, domaines, signé et commission changent avec la période (en démo, l'année couvre plus que la semaine)."""
    c.post("/api/demo/reset", headers=D)
    week = c.get("/api/stats?period=week", headers=D).json()
    year = c.get("/api/stats?period=year&offset=0", headers=D).json()
    last_year = c.get("/api/stats?period=year&offset=3", headers=D).json()
    assert week["brands"]["total"] < year["brands"]["total"]
    assert year["brands"]["meeting"] >= year["brands"]["won"] > 0
    assert week["by_domain"] != year["by_domain"]
    assert week["deals"]["signed_amount"] < year["deals"]["signed_amount"]
    assert week["deals"]["open_amount"] == year["deals"]["open_amount"]                # en cours : la même photo aujourd'hui
    assert last_year["brands"]["total"] == 0 and last_year["deals"]["signed_amount"] == 0 and last_year["by_domain"] == []
    assert "signed_count" in c.get("/api/stats", headers=D).json()["deals"]              # sans période : depuis le début
