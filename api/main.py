import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

load_dotenv()

from db import cursor
from routers import brands, creators, jobs, messages, pipeline, sequences, stats, webhooks

app = FastAPI(title="Fitted Prospection API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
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
    if not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(401, "Clé admin invalide")


admin = [Depends(require_admin)]
app.include_router(stats.router,     prefix="/api/stats",     tags=["stats"],     dependencies=admin)
app.include_router(pipeline.router,  prefix="/api/pipeline",  tags=["pipeline"],  dependencies=admin)
app.include_router(brands.router,    prefix="/api/brands",    tags=["brands"],    dependencies=admin)
app.include_router(creators.router,  prefix="/api/creators",  tags=["creators"],  dependencies=admin)
app.include_router(messages.router,  prefix="/api/messages",  tags=["messages"],  dependencies=admin)
app.include_router(sequences.router, prefix="/api/sequences", tags=["sequences"], dependencies=admin)
app.include_router(jobs.router,      prefix="/api/jobs",      tags=["jobs"],      dependencies=admin)
app.include_router(webhooks.router,  prefix="/api/webhooks",  tags=["webhooks"],  dependencies=admin)


@app.get("/health")
def health():
    return {"status": "ok"}
