import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from db import cursor
from routers import jobs, matching, messages, pipeline, prospects, searches, sequences, settings, stats, tasks

app = FastAPI(title="Fitted CRM API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.on_event("startup")
def apply_schema():
    sql = (Path(__file__).parent / "schema.sql").read_text()
    with cursor() as cur:
        cur.execute(sql)


def require_admin(x_api_key: str = Header(default="")):
    expected = os.environ.get("API_SECRET_KEY", "")
    if not expected:
        raise HTTPException(503, "API_SECRET_KEY non configurée")
    if not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "Clé admin invalide")


admin = [Depends(require_admin)]
for prefix, router in [
    ("stats", stats.router), ("pipeline", pipeline.router),
    ("brands", prospects.make_router("brand")), ("creators", prospects.make_router("creator")),
    ("searches", searches.router), ("sequences", sequences.router), ("messages", messages.router),
    ("tasks", tasks.router), ("matching", matching.router), ("settings", settings.router), ("jobs", jobs.router),
]:
    app.include_router(router, prefix=f"/api/{prefix}", tags=[prefix], dependencies=admin)

app.include_router(settings.public_router)


@app.get("/health")
def health():
    return {"status": "ok"}
